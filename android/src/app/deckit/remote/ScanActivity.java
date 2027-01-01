package app.deckit.remote;

import android.app.Activity;
import android.content.Intent;
import android.graphics.*;
import android.hardware.Camera;
import android.os.Bundle;
import android.view.*;
import android.widget.*;
import java.io.IOException;
import java.util.List;
import java.util.concurrent.*;

/** Kamera untuk memindai QR di laptop. Hanya bisa dibuka oleh aplikasi ini sendiri. */
@SuppressWarnings("deprecation")  // API kamera lama: jauh lebih ringkas dan masih didukung semua HP
public final class ScanActivity extends Activity implements SurfaceHolder.Callback, Camera.PreviewCallback {
    private final QrReader reader = new QrReader();
    private ExecutorService work;
    private volatile boolean busy, done;
    private FrameLayout root;
    private SurfaceView view;
    private TextView hint;
    private Camera camera;
    private Camera.Size size;
    private boolean ready, visible;

    @Override protected void onCreate(Bundle state) {
        super.onCreate(state);
        work = Executors.newSingleThreadExecutor();
        float dp = getResources().getDisplayMetrics().density;
        root = new FrameLayout(this);
        root.setBackgroundColor(Color.BLACK);
        view = new SurfaceView(this);
        view.getHolder().addCallback(this);
        root.addView(view, new FrameLayout.LayoutParams(-1, -1, Gravity.CENTER));
        root.addView(new Frame(), new FrameLayout.LayoutParams(-1, -1));
        hint = new TextView(this);
        hint.setText("Arahkan ke QR di laptop");
        hint.setTextColor(Color.WHITE);
        hint.setTextSize(18);
        hint.setGravity(Gravity.CENTER);
        FrameLayout.LayoutParams low = new FrameLayout.LayoutParams(-1, -2, Gravity.BOTTOM);
        low.bottomMargin = (int) (56 * dp);
        root.addView(hint, low);
        ImageButton close = new ImageButton(this);
        close.setImageResource(android.R.drawable.ic_menu_close_clear_cancel);
        close.setBackgroundColor(Color.TRANSPARENT);
        close.setContentDescription("Tutup");
        close.setOnClickListener(v -> finish());
        FrameLayout.LayoutParams corner = new FrameLayout.LayoutParams((int) (56 * dp), (int) (56 * dp), Gravity.TOP | Gravity.END);
        corner.topMargin = (int) (36 * dp);
        corner.rightMargin = (int) (12 * dp);
        root.addView(close, corner);
        root.addOnLayoutChangeListener((v, l, t, r, b, ol, ot, or, ob) -> { if (r - l != or - ol || b - t != ob - ot) root.post(this::fit); });
        setContentView(root);
    }

    /** Kotak bidik dengan warna DecKit. */
    private final class Frame extends View {
        private final Paint pen = new Paint(Paint.ANTI_ALIAS_FLAG);
        Frame() { super(ScanActivity.this); pen.setStyle(Paint.Style.STROKE); pen.setColor(0xFFEBA99A); pen.setStrokeWidth(5 * getResources().getDisplayMetrics().density); }
        @Override protected void onDraw(Canvas c) {
            float side = Math.min(getWidth(), getHeight()) * 0.64f, x = (getWidth() - side) / 2, y = (getHeight() - side) / 2, round = side * 0.12f;
            c.drawRoundRect(x, y, x + side, y + side, round, round, pen);
        }
    }

    @Override protected void onResume() { super.onResume(); visible = true; open(); }
    @Override protected void onPause() { visible = false; shut(); super.onPause(); }
    @Override protected void onDestroy() { work.shutdownNow(); super.onDestroy(); }
    @Override public void surfaceCreated(SurfaceHolder h) { ready = true; open(); }
    @Override public void surfaceChanged(SurfaceHolder h, int format, int w, int hh) { }
    @Override public void surfaceDestroyed(SurfaceHolder h) { ready = false; shut(); }

    private void open() {
        if (!ready || !visible || camera != null) return;
        try {
            camera = Camera.open();
            if (camera == null) throw new IOException("tidak ada kamera belakang");
            Camera.Parameters p = camera.getParameters();
            size = pick(p.getSupportedPreviewSizes());
            p.setPreviewSize(size.width, size.height);
            p.setPreviewFormat(ImageFormat.NV21);
            List<String> focus = p.getSupportedFocusModes();
            if (focus.contains(Camera.Parameters.FOCUS_MODE_CONTINUOUS_PICTURE)) p.setFocusMode(Camera.Parameters.FOCUS_MODE_CONTINUOUS_PICTURE);
            camera.setParameters(p);
            camera.setPreviewDisplay(view.getHolder());
            camera.setPreviewCallback(this);
            fit();
            camera.startPreview();
        } catch (IOException | RuntimeException e) {
            shut();
            Toast.makeText(this, "Kamera tidak bisa dibuka", Toast.LENGTH_LONG).show();
            finish();
        }
    }

    private static Camera.Size pick(List<Camera.Size> all) {
        Camera.Size best = all.get(0);
        for (Camera.Size s : all) if (gap(s) < gap(best)) best = s;
        return best;
    }
    private static int gap(Camera.Size s) { return Math.abs(s.width - 1280) + Math.abs(s.height - 720); }

    /** Putar sesuai layar, lalu penuhi layar tanpa membuat gambarnya gepeng. */
    private void fit() {
        if (camera == null || root.getWidth() == 0) return;
        Camera.CameraInfo info = new Camera.CameraInfo();
        Camera.getCameraInfo(0, info);
        int turn = (info.orientation - getWindowManager().getDefaultDisplay().getRotation() * 90 + 360) % 360;
        camera.setDisplayOrientation(turn);
        int w = turn % 180 == 0 ? size.width : size.height, h = turn % 180 == 0 ? size.height : size.width;
        float scale = Math.max(root.getWidth() / (float) w, root.getHeight() / (float) h);
        view.setLayoutParams(new FrameLayout.LayoutParams(Math.round(w * scale), Math.round(h * scale), Gravity.CENTER));
    }

    private void shut() {
        if (camera == null) return;
        camera.setPreviewCallback(null);
        camera.release();
        camera = null;
    }

    @Override public void onPreviewFrame(byte[] data, Camera from) {
        if (busy || done || data == null) return;
        busy = true;
        final int w = size.width, h = size.height;
        work.execute(() -> {
            String text = reader.read(data, w, h);
            String[] got = text == null ? null : QrReader.link(text);
            if (got != null) done = true;
            busy = false;
            if (text != null) runOnUiThread(() -> { if (got != null) found(got); else hint.setText("Itu bukan QR DecKit"); });
        });
    }

    private void found(String[] got) {
        root.performHapticFeedback(HapticFeedbackConstants.VIRTUAL_KEY);
        setResult(RESULT_OK, new Intent().putExtra("address", got[0]).putExtra("token", got[1]));
        finish();
    }
}
