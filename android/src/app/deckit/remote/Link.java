package app.deckit.remote;

import java.io.*;
import java.net.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.security.MessageDigest;
import java.security.SecureRandom;
import java.util.*;
import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;

/**
 * Sambungan ke laptop: mencari alamatnya, memastikan itu laptop yang benar, lalu WebSocket.
 * Tidak memakai kelas Android, jadi bisa diuji di komputer (tests/LinkTest.java).
 */
final class Link {
    interface Events {
        void open();
        void message(String text);
        void closed(int code);
        void reload();                       // tampilan baru sudah diunduh
        void addresses(List<String> all);    // simpan untuk lain kali
        void info(int apkVersion);
        void heard(String address);          // ada laptop DecKit di Wi-Fi ini (belum tentu milik pengguna)
    }

    static final int BAD_TOKEN = 4401, LOST = 4000;
    private static final int MAX_FILE = 8_000_000;
    private static final SecureRandom RANDOM = new SecureRandom();
    private final Events events;
    private final Path web;
    private final Object lock = new Object();
    private String token;
    private final LinkedHashSet<String> addresses = new LinkedHashSet<>();
    private volatile String base;            // alamat yang sudah terbukti benar
    private volatile Socket socket;
    private volatile int run;                // naik setiap kali sambungan lama dibatalkan
    private DatagramSocket ear;

    Link(File folder, String token, Collection<String> known, Events events) {
        this.web = folder.toPath();
        this.token = token;
        this.events = events;
        addresses.addAll(known);
        try { Files.createDirectories(web); } catch (IOException e) { throw new UncheckedIOException(e); }
    }

    // ---------- alamat ----------
    void pair(String newToken, String address) {
        stop();
        synchronized (lock) {
            if (!newToken.equals(token)) addresses.clear();
            token = newToken;
            remember(address);
        }
    }

    private void remember(String address) {
        synchronized (lock) {
            List<String> all = new ArrayList<>(addresses);
            all.remove(address);
            all.add(0, address);
            addresses.clear();
            addresses.addAll(all.subList(0, Math.min(6, all.size())));
        }
        events.addresses(snapshot());
    }

    private List<String> snapshot() { synchronized (lock) { return new ArrayList<>(addresses); } }

    static String hmac(String key, String text) {
        try {
            Mac mac = Mac.getInstance("HmacSHA256");
            mac.init(new SecretKeySpec(key.getBytes(StandardCharsets.UTF_8), "HmacSHA256"));
            return hex(mac.doFinal(text.getBytes(StandardCharsets.UTF_8)));
        } catch (java.security.GeneralSecurityException e) { throw new IllegalStateException(e); }
    }

    static String hex(byte[] data) {
        StringBuilder out = new StringBuilder();
        for (byte b : data) out.append(String.format("%02x", b));
        return out.toString();
    }

    private static boolean same(String a, String b) {
        return MessageDigest.isEqual(a.getBytes(StandardCharsets.UTF_8), b.getBytes(StandardCharsets.UTF_8));
    }

    static boolean validAddress(String a) { return a != null && a.matches("[0-9]{1,3}(\\.[0-9]{1,3}){3}:[0-9]{2,5}"); }

    /** Laptop menyiarkan alamatnya di Wi-Fi. HP hanya mendengarkan, tidak memindai jaringan. */
    synchronized void listen(int port) {
        if (ear != null) return;
        try {
            final DatagramSocket s = new DatagramSocket(null);
            s.setReuseAddress(true);
            s.bind(new InetSocketAddress(port));
            ear = s;
            Thread t = new Thread(() -> {
                DatagramPacket p = new DatagramPacket(new byte[256], 256);
                while (!s.isClosed()) {
                    try {
                        p.setLength(256);
                        s.receive(p);
                        beacon(new String(p.getData(), 0, p.getLength(), StandardCharsets.UTF_8), p.getAddress().getHostAddress());
                    } catch (IOException | RuntimeException e) { if (!s.isClosed()) pause(1000); }
                }
            }, "deckit-ear");
            t.setDaemon(true);
            t.start();
        } catch (IOException e) { /* port terpakai: alamat yang tersimpan tetap dicoba */ }
    }

    synchronized void deafen() { if (ear != null) { ear.close(); ear = null; } }

    void beacon(String text, String ip) {
        String[] part = text.trim().split(" ");
        if (part.length != 3 || !part[0].equals("deckit1") || !part[1].matches("[0-9]{2,5}")) return;
        String address = ip + ":" + part[1], key;
        if (!validAddress(address)) return;
        events.heard(address);
        synchronized (lock) {
            key = token;
            if (key == null || !same(part[2], hmac(key, "deckit-beacon:" + address)) || addresses.contains(address)) return;
            remember(address);
            lock.notifyAll();
        }
    }

    // ---------- HTTP ----------
    private static byte[] get(String address, String path, int timeout) throws IOException {
        HttpURLConnection c = (HttpURLConnection) new URL("http://" + address + path).openConnection(Proxy.NO_PROXY);
        c.setConnectTimeout(timeout);
        c.setReadTimeout(8000);
        c.setInstanceFollowRedirects(false);
        c.setUseCaches(false);
        try {
            if (c.getResponseCode() != 200) throw new IOException("HTTP " + c.getResponseCode());
            try (InputStream in = c.getInputStream()) { return read(in, MAX_FILE); }
        } finally { c.disconnect(); }
    }

    /** Minta sambungan untuk aplikasi yang baru dipasang: {token, nama laptop}, atau null kalau tidak diundang. */
    static String[] claim(String address) {
        try {
            HttpURLConnection c = (HttpURLConnection) new URL("http://" + address + "/api/claim").openConnection(Proxy.NO_PROXY);
            c.setRequestMethod("POST");
            c.setRequestProperty("X-DecKit", "app");
            c.setConnectTimeout(2000);
            c.setReadTimeout(3000);
            c.setInstanceFollowRedirects(false);
            c.setDoOutput(true);
            c.setFixedLengthStreamingMode(0);
            try {
                c.getOutputStream().close();
                if (c.getResponseCode() != 200) return null;
                String[] got;
                try (InputStream in = c.getInputStream()) { got = new String(read(in, 1000), StandardCharsets.UTF_8).split("\n"); }
                return got.length == 2 && validToken(got[0]) ? got : null;
            } finally { c.disconnect(); }
        } catch (IOException e) { return null; }
    }

    static boolean validToken(String t) { return t != null && t.matches("[A-Za-z0-9_-]{16,128}"); }

    static byte[] read(InputStream in, int max) throws IOException {
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        byte[] part = new byte[16384];
        for (int n; (n = in.read(part)) > 0; ) {
            out.write(part, 0, n);
            if (out.size() > max) throw new IOException("terlalu besar");
        }
        return out.toByteArray();
    }

    private static String sha(byte[] data) {
        try { return hex(MessageDigest.getInstance("SHA-256").digest(data)); }
        catch (java.security.GeneralSecurityException e) { throw new IllegalStateException(e); }
    }

    /** Kode sambungan baru dikirim setelah laptop membuktikan bahwa ia juga memegangnya, dari alamat ini juga. */
    private List<String> prove(String address, String key) throws IOException {
        byte[] seed = new byte[16];
        RANDOM.nextBytes(seed);
        String nonce = hex(seed), ip = address.substring(0, address.indexOf(':'));
        String[] lines = new String(get(address, "/api/app?n=" + nonce, 2000), StandardCharsets.UTF_8).split("\n");
        if (!same(lines[0], hmac(key, "deckit-app:" + nonce + ":" + ip))) throw new IOException("bukan laptop ini");
        return Arrays.asList(lines);
    }

    // ---------- tampilan ----------
    private Map<String, String> index() {
        Map<String, String> out = new HashMap<>();
        try {
            for (String line : Files.readAllLines(web.resolve("index.txt"), StandardCharsets.UTF_8)) {
                String[] p = line.split(" ", 2);
                if (p.length == 2) out.put(p[1], p[0]);
            }
        } catch (IOException e) { /* belum pernah tersambung: pakai bawaan aplikasi */ }
        return out;
    }

    private static boolean safePath(String p) { return p.matches("(/[A-Za-z0-9_-][A-Za-z0-9._-]*)+"); }

    /** Samakan tampilan dengan versi di laptop. Berkas lama tetap utuh sampai semua yang baru lengkap. */
    private boolean sync(String address, List<String> wanted) throws IOException {
        StringBuilder text = new StringBuilder();
        Set<String> keep = new HashSet<>();
        for (String line : wanted) {
            String[] p = line.split(" ", 2);
            if (p.length != 2 || !p[0].matches("[0-9a-f]{64}") || !safePath(p[1])) throw new IOException("daftar rusak");
            text.append(line).append('\n');
            keep.add(p[0]);
        }
        Path list = web.resolve("index.txt");
        byte[] now = text.toString().getBytes(StandardCharsets.UTF_8);
        if (wanted.isEmpty() || Files.exists(list) && Arrays.equals(Files.readAllBytes(list), now)) return false;
        for (String line : wanted) {
            String[] p = line.split(" ", 2);
            if (Files.exists(web.resolve(p[0]))) continue;
            byte[] data = get(address, p[1], 3000);
            if (!sha(data).equals(p[0])) throw new IOException("berkas berubah saat diunduh");
            write(web.resolve(p[0]), data);
        }
        write(list, now);
        try (DirectoryStream<Path> old = Files.newDirectoryStream(web, f -> f.getFileName().toString().matches("[0-9a-f]{64}"))) {
            for (Path f : old) if (!keep.contains(f.getFileName().toString())) Files.deleteIfExists(f);
        }
        return true;
    }

    private static void write(Path target, byte[] data) throws IOException {
        Files.createDirectories(target.getParent());
        Path part = Files.createTempFile(target.getParent(), "part", null);
        Files.write(part, data);
        Files.move(part, target, StandardCopyOption.REPLACE_EXISTING);
    }

    /** Berkas tampilan yang tersimpan, atau null kalau harus memakai bawaan aplikasi. */
    byte[] page(String path) {
        String sum = index().get(path);
        if (sum == null) return null;
        try { return Files.readAllBytes(web.resolve(sum)); } catch (IOException e) { return null; }
    }

    /** Ikon pribadi hanya ada di laptop. Disimpan supaya tetap tampil saat laptop mati. */
    byte[] icon(String path) {
        if (!safePath(path)) return null;
        Path saved = web.resolve("icons").resolve(path.substring(1).replace('/', '_'));
        String address = base;
        if (address != null) {
            try {
                byte[] data = get(address, path, 1500);
                write(saved, data);
                return data;
            } catch (IOException e) { /* pakai simpanan */ }
        }
        try { return Files.readAllBytes(saved); } catch (IOException e) { return null; }
    }

    byte[] apk() throws IOException {
        String address = base;
        if (address == null) throw new IOException("Laptop belum tersambung");
        return get(address, "/download/DecKit.apk", 3000);
    }

    // ---------- WebSocket ----------
    void start() {
        final int mine;
        synchronized (lock) { mine = ++run; closeSocket(); }
        Thread t = new Thread(() -> work(mine), "deckit-link");
        t.setDaemon(true);
        t.start();
    }

    void stop() { synchronized (lock) { run++; base = null; closeSocket(); lock.notifyAll(); } }

    private void closeSocket() { Socket s = socket; socket = null; if (s != null) try { s.close(); } catch (IOException e) { /* sudah tertutup */ } }

    private static void pause(long ms) { try { Thread.sleep(ms); } catch (InterruptedException e) { Thread.currentThread().interrupt(); } }

    private void work(int mine) {
        while (run == mine) {
            for (String address : snapshot()) {
                if (run != mine) return;
                String key = token;
                if (key == null) return;
                try {
                    List<String> about = prove(address, key);
                    if (run != mine) return;
                    base = address;
                    if (!snapshot().get(0).equals(address)) remember(address);
                    events.info(Integer.parseInt(about.get(1)));
                    if (sync(address, about.subList(2, about.size()))) { events.reload(); return; }
                    int code = talk(address, key, mine);
                    if (run == mine) { base = null; events.closed(code); }
                    return;
                } catch (IOException | RuntimeException e) { /* coba alamat berikutnya */ }
            }
            synchronized (lock) { if (run == mine) try { lock.wait(2000); } catch (InterruptedException e) { return; } }
        }
    }

    private int talk(String address, String key, int mine) throws IOException {
        int colon = address.indexOf(':');
        Socket s = new Socket();
        try {
            s.connect(new InetSocketAddress(address.substring(0, colon), Integer.parseInt(address.substring(colon + 1))), 3000);
            s.setTcpNoDelay(true);
            s.setSoTimeout(15000);
            byte[] seed = new byte[16];
            RANDOM.nextBytes(seed);
            OutputStream out = s.getOutputStream();
            out.write(("GET /ws HTTP/1.1\r\nHost: " + address + "\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Version: 13\r\nSec-WebSocket-Key: "
                    + Base64.getEncoder().encodeToString(seed) + "\r\n\r\n").getBytes(StandardCharsets.US_ASCII));
            DataInputStream in = new DataInputStream(new BufferedInputStream(s.getInputStream(), 65536));
            StringBuilder head = new StringBuilder();
            while (head.indexOf("\r\n\r\n") < 0) {
                head.append((char) in.readUnsignedByte());
                if (head.length() > 8192) throw new IOException("jawaban aneh");
            }
            if (!head.toString().startsWith("HTTP/1.1 101")) throw new IOException("ditolak");
            synchronized (lock) { if (run != mine) return LOST; socket = s; }
            frame(s, 1, ("{\"t\":\"auth\",\"token\":\"" + key + "\"}").getBytes(StandardCharsets.UTF_8));
            events.open();
            ByteArrayOutputStream whole = new ByteArrayOutputStream();
            while (run == mine) {
                int first = in.readUnsignedByte(), second = in.readUnsignedByte(), op = first & 15;
                long size = second & 127;
                if (size == 126) size = in.readUnsignedShort(); else if (size == 127) size = in.readLong();
                if ((second & 128) != 0 || size < 0 || size + whole.size() > MAX_FILE) throw new IOException("bingkai rusak");
                byte[] data = new byte[(int) size];
                in.readFully(data);
                if (op == 8) return data.length >= 2 ? (data[0] & 255) << 8 | data[1] & 255 : LOST;
                if (op == 9) frame(s, 10, data);
                if (op > 2) continue;
                whole.write(data);
                if ((first & 128) != 0) { events.message(new String(whole.toByteArray(), StandardCharsets.UTF_8)); whole.reset(); }
            }
        } catch (IOException e) {
            if (socket != s) throw e;        // belum sempat tersambung
        } finally {
            synchronized (lock) { if (socket == s) socket = null; }
            s.close();
        }
        return LOST;
    }

    /** Panggil dari satu utas saja, supaya urutan pesan tetap. */
    void send(String text) {
        Socket s = socket;
        if (s != null) try { frame(s, 1, text.getBytes(StandardCharsets.UTF_8)); } catch (IOException e) { closeQuietly(s); }
    }

    private static void closeQuietly(Socket s) { try { s.close(); } catch (IOException e) { /* sudah tertutup */ } }

    private static void frame(Socket s, int op, byte[] data) throws IOException {
        ByteArrayOutputStream out = new ByteArrayOutputStream(data.length + 14);
        DataOutputStream d = new DataOutputStream(out);
        d.writeByte(128 | op);
        if (data.length < 126) d.writeByte(128 | data.length);
        else if (data.length < 65536) { d.writeByte(128 | 126); d.writeShort(data.length); }
        else { d.writeByte(128 | 127); d.writeLong(data.length); }
        byte[] mask = new byte[4];
        RANDOM.nextBytes(mask);
        d.write(mask);
        for (int i = 0; i < data.length; i++) d.writeByte(data[i] ^ mask[i & 3]);
        synchronized (s) { s.getOutputStream().write(out.toByteArray()); }
    }
}
