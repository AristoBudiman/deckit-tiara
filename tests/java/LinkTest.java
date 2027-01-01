package app.deckit.remote;

import java.io.File;
import java.nio.charset.StandardCharsets;
import java.util.*;
import java.util.concurrent.*;

/** Dijalankan oleh tests/test_android.py. Membaca perintah dari stdin, menulis kejadian ke stdout. */
public class LinkTest {
    static void say(String s) { synchronized (System.out) { System.out.println(s); System.out.flush(); } }
    public static void main(String[] a) throws Exception {
        List<String> known = a[2].isEmpty() ? new ArrayList<>() : Arrays.asList(a[2].split(","));
        Link link = new Link(new File(a[0]), a[1].isEmpty() ? null : a[1], known, new Link.Events() {
            public void open() { say("open"); }
            public void message(String t) { say("message " + t); }
            public void closed(int c) { say("closed " + c); }
            public void reload() { say("reload"); }
            public void addresses(List<String> l) { say("addresses " + String.join(",", l)); }
            public void info(int v) { say("info " + v); }
            public void heard(String h) { say("heard " + h); }
        });
        Scanner in = new Scanner(System.in, "UTF-8");
        while (in.hasNextLine()) {
            String[] p = in.nextLine().split(" ", 3);
            switch (p[0]) {
                case "start": link.start(); break;
                case "stop": link.stop(); say("stopped"); break;
                case "send": link.send(p[1] + (p.length > 2 ? " " + p[2] : "")); break;
                case "beacon": link.beacon(p[2], p[1]); say("beaconed"); break;
                case "listen": link.listen(Integer.parseInt(p[1])); say("listening"); break;
                case "pair": link.pair(p[1], p[2]); say("paired"); break;
                case "claim": { String[] c = Link.claim(p[1]); say("claim " + (c == null ? "null" : c[0])); break; }
                case "qr": {
                    String[] f = p[2].split(" ", 2); int w = Integer.parseInt(p[1]);
                    byte[] d = java.nio.file.Files.readAllBytes(new File(f[1]).toPath());
                    String t = new QrReader().read(d, w, Integer.parseInt(f[0]));
                    String[] l = t == null ? null : QrReader.link(t);
                    say("qr " + (l != null ? l[0] + " " + l[1] : t == null ? "null" : "lain")); break;
                }
                case "page": { byte[] d = link.page(p[1]); say("page " + (d == null ? "null" : d.length)); break; }
                case "icon": { byte[] d = link.icon(p[1]); say("icon " + (d == null ? "null" : d.length)); break; }
                case "apk": try { say("apk " + new String(link.apk(), StandardCharsets.UTF_8)); } catch (java.io.IOException e) { say("apk null"); } break;
                default: return;
            }
        }
    }
}
