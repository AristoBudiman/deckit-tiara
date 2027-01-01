package app.deckit.remote;

import android.app.*;
import android.content.*;
import android.content.pm.PackageInstaller;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.net.Uri;
import android.net.wifi.WifiManager;
import android.os.*;
import android.view.*;
import android.webkit.*;
import java.io.*;
import java.util.*;
import java.util.concurrent.*;
import org.json.JSONObject;

/** Layar tunggal: tampilan DecKit yang tersimpan di HP, tersambung ke laptop lewat Link. */
public final class MainActivity extends Activity implements Link.Events {
    private static final String HOME = "http://deckit.invalid/";  // akhiran .invalid tidak mungkin dimiliki situs mana pun
    private static final String CSP = "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'";
    private static final String INSTALLED = "app.deckit.remote.INSTALLED";
    private static final int PORT = 5577, SCAN = 7;
    private final ExecutorService out = Executors.newSingleThreadExecutor();
    private SharedPreferences saved;
    private WebView page;
    private Link link;
    private WifiManager.MulticastLock wifi;
    private String heard = "";
    private int newest;
    private AlertDialog asking;
    private volatile boolean updating, waiting;
    private final BroadcastReceiver results = new BroadcastReceiver() {
        @Override public void onReceive(Context c, Intent i) { installed(i); }
    };

    @Override protected void onCreate(Bundle state) {
        super.onCreate(state);
        saved = getSharedPreferences("deckit", MODE_PRIVATE);
        String known = saved.getString("addresses", "");
        link = new Link(new File(getFilesDir(), "web"), saved.getString("token", null),
                known.isEmpty() ? Collections.<String>emptyList() : Arrays.asList(known.split(",")), this);
        wifi = ((WifiManager) getApplicationContext().getSystemService(WIFI_SERVICE)).createMulticastLock("deckit");
        wifi.setReferenceCounted(false);

        page = new WebView(this);
        page.setBackgroundColor(Color.TRANSPARENT);
        page.setOverScrollMode(View.OVER_SCROLL_NEVER);
        WebSettings set = page.getSettings();
        set.setJavaScriptEnabled(true);
        set.setDomStorageEnabled(true);
        set.setAllowFileAccess(false);
        set.setAllowContentAccess(false);
        set.setMediaPlaybackRequiresUserGesture(false);
        set.setTextZoom(100);
        page.addJavascriptInterface(new Bridge(), "DecKitApp");
        page.setWebViewClient(new WebViewClient() {
            @Override public WebResourceResponse shouldInterceptRequest(WebView v, WebResourceRequest r) { return serve(r.getUrl()); }
            @Override public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest r) {
                if (r.getUrl().toString().startsWith(HOME)) return false;
                browse(r.getUrl());  // halaman luar selalu dibuka di browser, tidak pernah di dalam aplikasi
                return true;
            }
            @Override public boolean onRenderProcessGone(WebView v, RenderProcessGoneDetail d) { recreate(); return true; }
        });
        setContentView(page);
        // Tidak dibuka untuk aplikasi lain: hanya kabar dari pemasang Android lewat PendingIntent milik sendiri.
        if (Build.VERSION.SDK_INT >= 33) registerReceiver(results, new IntentFilter(INSTALLED), RECEIVER_NOT_EXPORTED);
        else registerReceiver(results, new IntentFilter(INSTALLED), getPackageName() + ".OWN", null);
        page.loadUrl(HOME);
        incoming(getIntent());
    }

    private void browse(Uri url) {
        if (!"http".equals(url.getScheme()) && !"https".equals(url.getScheme())) return;
        try { startActivity(new Intent(Intent.ACTION_VIEW, url)); } catch (ActivityNotFoundException e) { /* tidak ada browser */ }
    }

    // ---------- berkas tampilan ----------
    private WebResourceResponse serve(Uri url) {
        String path = url.getPath();
        if (path == null || !url.toString().startsWith(HOME)) return answer(404, "text/plain", new byte[0]);
        if (path.equals("/")) path = "/index.html";
        byte[] data = link.page(path);
        if (data == null) try (InputStream in = getAssets().open("web" + path)) { data = Link.read(in, 8_000_000); } catch (IOException e) { /* bukan bawaan */ }
        if (data == null && path.startsWith("/icons/")) data = link.icon(path);
        return data == null ? answer(404, "text/plain", new byte[0]) : answer(200, type(path), data);
    }

    private static String type(String path) {
        String end = path.substring(path.lastIndexOf('.') + 1);
        switch (end) {
            case "html": return "text/html";
            case "js": return "text/javascript";
            case "css": return "text/css";
            case "svg": return "image/svg+xml";
            case "png": return "image/png";
            case "woff2": return "font/woff2";
            default: return "application/octet-stream";
        }
    }

    private static WebResourceResponse answer(int code, String type, byte[] data) {
        Map<String, String> head = new HashMap<>();
        head.put("Content-Security-Policy", CSP);
        head.put("Cache-Control", "no-store");
        return new WebResourceResponse(type, "utf-8", code, code == 200 ? "OK" : "Not Found", head, new ByteArrayInputStream(data));
    }

    // ---------- dipanggil oleh halaman ----------
    private final class Bridge {
        @JavascriptInterface public boolean paired() { return saved.getString("token", null) != null; }
        @JavascriptInterface public void open() { link.start(); }
        @JavascriptInterface public void close() { link.stop(); }
        @JavascriptInterface public void send(String text) { out.execute(() -> link.send(text)); }
        @JavascriptInterface public void awake(boolean on) {
            runOnUiThread(() -> { if (on) getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON); else getWindow().clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON); });
        }
        @JavascriptInterface public void copy(String text) {
            runOnUiThread(() -> ((ClipboardManager) getSystemService(CLIPBOARD_SERVICE)).setPrimaryClip(ClipData.newPlainText("DecKit", text)));
        }
        @JavascriptInterface public String nearby() { return heard; }
        @JavascriptInterface public void join() { runOnUiThread(() -> { if (!heard.isEmpty()) browse(Uri.parse("http://" + heard + "/#app")); }); }
        @JavascriptInterface public void scan() { runOnUiThread(MainActivity.this::scan); }
        @JavascriptInterface public int version() { return mine(); }
        @JavascriptInterface public void update() { runOnUiThread(MainActivity.this::allowThenInstall); }
    }

    private void tell(String event, Object value) {
        String text = "window.deckitApp&&deckitApp(" + JSONObject.quote(event) + "," + (value instanceof String ? JSONObject.quote((String) value) : value) + ")";
        // Baris pemisah khusus di JavaScript lama; JSONObject.quote tidak mengubahnya.
        String safe = text.replace("\u2028", "\\u2028").replace("\u2029", "\\u2029");
        runOnUiThread(() -> { if (!isDestroyed()) page.evaluateJavascript(safe, null); });
    }

    // ---------- kabar dari laptop ----------
    @Override public void open() { tell("open", 0); }
    @Override public void message(String text) { tell("message", text); }
    @Override public void closed(int code) {
        if (code == Link.BAD_TOKEN) saved.edit().remove("token").apply();
        tell("close", code);
    }
    @Override public void reload() { runOnUiThread(() -> { if (!isDestroyed()) page.reload(); }); }
    @Override public void addresses(List<String> all) { saved.edit().putString("addresses", String.join(",", all)).apply(); }
    @Override public void info(int version) {
        newest = version;
        if (version > mine()) tell("update", version);
        if (waiting) {  // baru kembali dari halaman izin Android
            waiting = false;
            if (getPackageManager().canRequestPackageInstalls()) out.execute(this::install);
        }
    }
    @Override public void heard(String address) {
        if (!address.equals(heard)) { heard = address; tell("nearby", address); }
        if (saved.getString("token", null) != null) return;
        String[] got = Link.claim(address);  // berhasil hanya kalau browser di HP ini baru saja mengundangnya
        if (got != null) runOnUiThread(() -> { if (!isFinishing() && !isDestroyed()) ask("Sambungkan ke " + got[1] + "?", got[0], address); });
    }

    private int mine() {
        try { return (int) getPackageManager().getPackageInfo(getPackageName(), 0).getLongVersionCode(); }
        catch (android.content.pm.PackageManager.NameNotFoundException e) { return 0; }
    }

    // ---------- menyambungkan lewat tombol di browser ----------
    private void incoming(Intent intent) {
        Uri url = intent.getData();
        setIntent(new Intent());
        if (url == null || !"deckit".equals(url.getScheme()) || url.isOpaque()) return;
        String address = url.getQueryParameter("a"), token = url.getQueryParameter("t"), now = saved.getString("token", null);
        if (!Link.validAddress(address) || !Link.validToken(token)) return;
        if (token.equals(now)) { accept(token, address); return; }
        ask(now == null ? "Sambungkan ke laptop ini?" : "Ganti ke laptop ini?", token, address);
    }

    private void ask(String title, String token, String address) {
        if (asking != null) asking.dismiss();
        asking = new AlertDialog.Builder(this).setTitle(title)
                .setPositiveButton("Sambungkan", (d, w) -> accept(token, address)).setNegativeButton("Batal", null).show();
    }

    private void accept(String token, String address) {
        saved.edit().putString("token", token).apply();
        link.pair(token, address);
        page.reload();
    }

    // ---------- memindai QR ----------
    private void scan() {
        if (checkSelfPermission(android.Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED)
            startActivityForResult(new Intent(this, ScanActivity.class), SCAN);
        else requestPermissions(new String[]{android.Manifest.permission.CAMERA}, SCAN);
    }

    @Override public void onRequestPermissionsResult(int code, String[] names, int[] results) {
        super.onRequestPermissionsResult(code, names, results);
        if (code != SCAN || results.length == 0) return;
        if (results[0] == PackageManager.PERMISSION_GRANTED) scan();
        else android.widget.Toast.makeText(this, "Izinkan kamera untuk memindai QR", android.widget.Toast.LENGTH_LONG).show();
    }

    @Override protected void onActivityResult(int code, int result, Intent data) {
        super.onActivityResult(code, result, data);
        if (code != SCAN || result != RESULT_OK || data == null) return;
        if (asking != null) asking.dismiss();
        accept(data.getStringExtra("token"), data.getStringExtra("address"));
    }

    // ---------- pembaruan aplikasi ----------
    private void allowThenInstall() {
        if (getPackageManager().canRequestPackageInstalls()) { out.execute(this::install); return; }
        waiting = true;
        try { startActivity(new Intent(android.provider.Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES, Uri.parse("package:" + getPackageName()))); }
        catch (ActivityNotFoundException e) { waiting = false; tell("updateFailed", 0); }
    }

    private void install() {
        if (updating || newest <= mine()) return;
        updating = true;
        try {
            byte[] apk = link.apk();
            PackageInstaller installer = getPackageManager().getPackageInstaller();
            PackageInstaller.SessionParams params = new PackageInstaller.SessionParams(PackageInstaller.SessionParams.MODE_FULL_INSTALL);
            params.setAppPackageName(getPackageName());  // Android menolak kalau tanda tangannya bukan milik DecKit
            try (PackageInstaller.Session session = installer.openSession(installer.createSession(params))) {
                try (OutputStream to = session.openWrite("deckit", 0, apk.length)) { to.write(apk); session.fsync(to); }
                int flags = PendingIntent.FLAG_UPDATE_CURRENT | (Build.VERSION.SDK_INT >= 31 ? PendingIntent.FLAG_MUTABLE : 0);
                Intent back = new Intent(INSTALLED).setPackage(getPackageName());
                session.commit(PendingIntent.getBroadcast(this, 1, back, flags).getIntentSender());
            }
        } catch (IOException | RuntimeException e) { tell("updateFailed", 0); }
        updating = false;
    }

    private void installed(Intent intent) {
        int status = intent.getIntExtra(PackageInstaller.EXTRA_STATUS, PackageInstaller.STATUS_FAILURE);
        if (status == PackageInstaller.STATUS_PENDING_USER_ACTION) {
            Intent ask = intent.getParcelableExtra(Intent.EXTRA_INTENT);
            if (ask != null) startActivity(ask);
        } else if (status != PackageInstaller.STATUS_SUCCESS && status != PackageInstaller.STATUS_FAILURE_ABORTED) tell("updateFailed", 0);
    }

    // ---------- daur hidup ----------
    @Override protected void onNewIntent(Intent intent) { super.onNewIntent(intent); incoming(intent); }
    @Override protected void onStart() { super.onStart(); wifi.acquire(); link.listen(PORT); page.onResume(); tell("resume", 0); }
    @Override protected void onStop() {
        tell("pause", 0);
        page.onPause();
        link.stop();
        link.deafen();
        wifi.release();
        super.onStop();
    }
    @Override protected void onDestroy() { unregisterReceiver(results); link.stop(); out.shutdown(); page.destroy(); super.onDestroy(); }
    @Override public void onWindowFocusChanged(boolean on) {
        super.onWindowFocusChanged(on);
        if (!on) return;
        if (Build.VERSION.SDK_INT >= 30) {
            WindowInsetsController bars = getWindow().getInsetsController();
            bars.setSystemBarsBehavior(WindowInsetsController.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE);
            bars.hide(WindowInsets.Type.systemBars());
        } else getWindow().getDecorView().setSystemUiVisibility(View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY | View.SYSTEM_UI_FLAG_FULLSCREEN
                | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION | View.SYSTEM_UI_FLAG_LAYOUT_STABLE | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN | View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION);
    }
    @Override public void onBackPressed() {
        page.evaluateJavascript("!!(window.deckitApp&&deckitApp('back'))", r -> { if (!"true".equals(r)) moveTaskToBack(true); });
    }
}
