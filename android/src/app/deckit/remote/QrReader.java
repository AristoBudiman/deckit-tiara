package app.deckit.remote;

import com.google.zxing.*;
import com.google.zxing.common.HybridBinarizer;
import com.google.zxing.qrcode.QRCodeReader;
import java.util.*;
import java.util.regex.*;

/** Membaca QR "Sambungkan HP" dari gambar kamera. Gambarnya tidak disimpan dan tidak dikirim. */
final class QrReader {
    private static final Pattern LINK = Pattern.compile("http://([0-9.]+:[0-9]+)/#t=([A-Za-z0-9_-]+)");
    private final QRCodeReader reader = new QRCodeReader();
    private final Map<DecodeHintType, Object> hints = Collections.<DecodeHintType, Object>singletonMap(DecodeHintType.TRY_HARDER, true);

    /** Isi QR, atau null kalau tidak ada. Hanya memakai bagian terang-gelap (w*h byte pertama) dari gambar NV21. */
    String read(byte[] nv21, int w, int h) {
        try {
            LuminanceSource image = new PlanarYUVLuminanceSource(nv21, w, h, 0, 0, w, h, false);
            return reader.decode(new BinaryBitmap(new HybridBinarizer(image)), hints).getText();
        } catch (ReaderException e) { return null; } finally { reader.reset(); }
    }

    /** {alamat, token} dari isi QR DecKit, atau null kalau itu QR lain. */
    static String[] link(String text) {
        Matcher m = LINK.matcher(text);
        return m.matches() && Link.validAddress(m.group(1)) && Link.validToken(m.group(2)) ? new String[]{m.group(1), m.group(2)} : null;
    }
}
