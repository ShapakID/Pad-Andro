package id.my.shapak.padandro;

import android.Manifest;
import android.app.Activity;
import android.content.SharedPreferences;
import android.content.pm.ActivityInfo;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.hardware.Camera;
import android.os.Bundle;
import android.view.Gravity;
import android.view.SurfaceHolder;
import android.view.SurfaceView;
import android.view.View;
import android.view.WindowManager;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.TextView;
import android.widget.Toast;

import com.google.zxing.BinaryBitmap;
import com.google.zxing.MultiFormatReader;
import com.google.zxing.PlanarYUVLuminanceSource;
import com.google.zxing.Result;
import com.google.zxing.common.HybridBinarizer;

import java.util.List;

/**
 * Pad Andro: bungkus Android buat Phone Stick.
 * Layar awal (scan QR / tempel alamat) -> halaman stik dari laptop
 * ditampilkan full-screen landscape di WebView.
 */
@SuppressWarnings("deprecation") // Camera lama: sederhana dan cukup buat scan QR
public class MainActivity extends Activity {

    private static final int REQ_CAMERA = 1;
    private static final int UNGU = Color.parseColor("#7C3AED");
    private static final int MERAH = Color.parseColor("#EF4444");
    private static final int KUNING = Color.parseColor("#FACC15");
    private static final int LATAR = Color.parseColor("#17102B");

    private SharedPreferences prefs;
    private WebView webView;
    private Camera camera;
    private boolean scanning;
    private long lastDecodeTry;
    private boolean inWeb;
    private boolean inScan;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        prefs = getSharedPreferences("padandro", MODE_PRIVATE);
        if (android.os.Build.VERSION.SDK_INT >= 33) {
            getOnBackInvokedDispatcher().registerOnBackInvokedCallback(
                    android.window.OnBackInvokedDispatcher.PRIORITY_DEFAULT, this::handleBack);
        }
        showHome(null);
    }

    // ---------- layar awal ----------

    private void showHome(String pesan) {
        inWeb = false;
        inScan = false;
        stopCamera();
        setRequestedOrientation(ActivityInfo.SCREEN_ORIENTATION_PORTRAIT);
        getWindow().clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        if (webView != null) {
            webView.destroy();
            webView = null;
        }

        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setGravity(Gravity.CENTER_HORIZONTAL);
        root.setBackgroundColor(LATAR);
        int pad = dp(24);
        root.setPadding(pad, pad, pad, pad);

        TextView judul = new TextView(this);
        judul.setText("Pad Andro 🦊");
        judul.setTextColor(KUNING);
        judul.setTextSize(32);
        judul.setGravity(Gravity.CENTER);
        root.addView(judul);

        // Versi dibaca dari versionName manifest, satu sumber kebenaran,
        // biar Shapak tahu app-nya beneran sudah ter-update atau belum.
        TextView versi = new TextView(this);
        versi.setText("v" + versiApp());
        versi.setTextColor(Color.parseColor("#B8A9D9"));
        versi.setTextSize(13);
        versi.setGravity(Gravity.CENTER);
        versi.setPadding(0, dp(4), 0, 0);
        root.addView(versi);

        TextView sub = new TextView(this);
        sub.setText("HP jadi stik laptop. Nyalakan MULAI-STIK.bat di laptop, "
                + "lalu scan QR yang muncul. HP dan laptop harus satu WiFi.");
        sub.setTextColor(Color.WHITE);
        sub.setTextSize(15);
        sub.setGravity(Gravity.CENTER);
        sub.setPadding(0, dp(12), 0, dp(24));
        root.addView(sub);

        if (pesan != null) {
            TextView err = new TextView(this);
            err.setText(pesan);
            err.setTextColor(MERAH);
            err.setTextSize(15);
            err.setGravity(Gravity.CENTER);
            err.setPadding(0, 0, 0, dp(16));
            root.addView(err);
        }

        Button scan = tombol("📷  Scan QR dari laptop", UNGU, Color.WHITE);
        scan.setOnClickListener(v -> mulaiScan());
        root.addView(scan);

        String terakhir = prefs.getString("alamat_terakhir", null);
        if (terakhir != null) {
            Button ulang = tombol("Sambung ulang alamat terakhir", Color.parseColor("#2A1B4A"), KUNING);
            ulang.setOnClickListener(v -> sambung(terakhir));
            root.addView(ulang);
            TextView catatan = new TextView(this);
            catatan.setText("Catatan: token berubah tiap penerima di laptop "
                    + "dijalankan ulang, jadi sambung ulang bisa gagal. "
                    + "Kalau gagal, scan QR yang baru.");
            catatan.setTextColor(Color.parseColor("#B8A9D9"));
            catatan.setTextSize(12);
            catatan.setGravity(Gravity.CENTER);
            catatan.setPadding(0, dp(6), 0, 0);
            root.addView(catatan);
        }

        TextView atau = new TextView(this);
        atau.setText("— atau tempel alamatnya manual —");
        atau.setTextColor(Color.parseColor("#B8A9D9"));
        atau.setGravity(Gravity.CENTER);
        atau.setPadding(0, dp(24), 0, dp(8));
        root.addView(atau);

        EditText input = new EditText(this);
        input.setHint("http://192.168.1.10:8765/?token=...");
        input.setHintTextColor(Color.parseColor("#8B7BB8"));
        input.setTextColor(Color.WHITE);
        input.setSingleLine(true);
        root.addView(input);

        Button sambungBtn = tombol("Sambung", MERAH, Color.WHITE);
        sambungBtn.setOnClickListener(v -> {
            UrlCheck.Result r = UrlCheck.normalize(input.getText().toString());
            if (r.url == null) {
                Toast.makeText(this, r.error, Toast.LENGTH_LONG).show();
            } else {
                sambung(r.url);
            }
        });
        root.addView(sambungBtn);

        setContentView(root);
    }

    private String versiApp() {
        try {
            String v = getPackageManager()
                    .getPackageInfo(getPackageName(), 0).versionName;
            return v != null ? v : "?";
        } catch (PackageManager.NameNotFoundException e) {
            return "?";
        }
    }

    private Button tombol(String teks, int latar, int warnaTeks) {
        Button b = new Button(this);
        b.setText(teks);
        b.setTextColor(warnaTeks);
        b.setTextSize(17);
        b.setBackgroundColor(latar);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        lp.topMargin = dp(10);
        b.setLayoutParams(lp);
        b.setPadding(dp(16), dp(14), dp(16), dp(14));
        return b;
    }

    // ---------- scan QR ----------

    private void mulaiScan() {
        if (checkSelfPermission(Manifest.permission.CAMERA) != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(new String[]{Manifest.permission.CAMERA}, REQ_CAMERA);
            return;
        }
        showScan();
    }

    @Override
    public void onRequestPermissionsResult(int requestCode, String[] permissions, int[] results) {
        super.onRequestPermissionsResult(requestCode, permissions, results);
        if (requestCode == REQ_CAMERA) {
            if (results.length > 0 && results[0] == PackageManager.PERMISSION_GRANTED) {
                showScan();
            } else {
                showHome("Izin kamera ditolak, jadi scan QR tidak bisa. "
                        + "Tempel alamatnya manual saja di bawah, tetap jalan.");
            }
        }
    }

    private void showScan() {
        inScan = true;
        setRequestedOrientation(ActivityInfo.SCREEN_ORIENTATION_PORTRAIT);
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(Color.BLACK);

        TextView petunjuk = new TextView(this);
        petunjuk.setText("Arahkan kamera ke QR di terminal laptop");
        petunjuk.setTextColor(KUNING);
        petunjuk.setTextSize(16);
        petunjuk.setGravity(Gravity.CENTER);
        petunjuk.setPadding(dp(16), dp(16), dp(16), dp(16));
        root.addView(petunjuk);

        SurfaceView preview = new SurfaceView(this);
        preview.setLayoutParams(new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, 0, 1f));
        root.addView(preview);

        Button batal = tombol("Batal", Color.parseColor("#2A1B4A"), Color.WHITE);
        batal.setOnClickListener(v -> showHome(null));
        root.addView(batal);

        setContentView(root);

        preview.getHolder().addCallback(new SurfaceHolder.Callback() {
            @Override
            public void surfaceCreated(SurfaceHolder holder) {
                startCamera(holder);
            }

            @Override
            public void surfaceChanged(SurfaceHolder holder, int format, int w, int h) {}

            @Override
            public void surfaceDestroyed(SurfaceHolder holder) {
                stopCamera();
            }
        });
    }

    private void startCamera(SurfaceHolder holder) {
        try {
            camera = Camera.open();
            Camera.Parameters params = camera.getParameters();
            List<String> fokus = params.getSupportedFocusModes();
            if (fokus.contains(Camera.Parameters.FOCUS_MODE_CONTINUOUS_PICTURE)) {
                params.setFocusMode(Camera.Parameters.FOCUS_MODE_CONTINUOUS_PICTURE);
            }
            camera.setParameters(params);
            camera.setDisplayOrientation(90);
            camera.setPreviewDisplay(holder);
            scanning = true;
            camera.setPreviewCallback((data, cam) -> {
                long now = System.currentTimeMillis();
                if (!scanning || now - lastDecodeTry < 150) return;
                lastDecodeTry = now;
                Camera.Size size = cam.getParameters().getPreviewSize();
                new Thread(() -> decodeQr(data, size.width, size.height)).start();
            });
            camera.startPreview();
        } catch (Exception e) {
            showHome("Kamera tidak bisa dibuka (" + e.getMessage()
                    + "). Tempel alamatnya manual saja.");
        }
    }

    private void decodeQr(byte[] data, int width, int height) {
        try {
            PlanarYUVLuminanceSource source = new PlanarYUVLuminanceSource(
                    data, width, height, 0, 0, width, height, false);
            BinaryBitmap bitmap = new BinaryBitmap(new HybridBinarizer(source));
            Result result = new MultiFormatReader().decode(bitmap);
            String teks = result.getText();
            runOnUiThread(() -> {
                if (!inScan) return;
                UrlCheck.Result r = UrlCheck.normalize(teks);
                if (r.url == null) {
                    showHome("QR terbaca tapi isinya bukan alamat stik: " + r.error);
                } else {
                    sambung(r.url);
                }
            });
        } catch (Exception ignored) {
            // frame ini belum ada QR-nya, coba frame berikutnya
        }
    }

    private void stopCamera() {
        scanning = false;
        if (camera != null) {
            try {
                camera.setPreviewCallback(null);
                camera.stopPreview();
                camera.release();
            } catch (Exception ignored) {}
            camera = null;
        }
    }

    // ---------- halaman stik ----------

    private void sambung(String url) {
        stopCamera();
        inScan = false;
        inWeb = true;
        prefs.edit().putString("alamat_terakhir", url).apply();
        setRequestedOrientation(ActivityInfo.SCREEN_ORIENTATION_SENSOR_LANDSCAPE);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        hideSystemBars();

        webView = new WebView(this);
        WebSettings s = webView.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setMediaPlaybackRequiresUserGesture(false);
        // Stik harus responsif sekali sentuh: matikan zoom (deteksi
        // double-tap bikin sentuhan ditahan) dan long-press/seleksi teks.
        s.setSupportZoom(false);
        s.setBuiltInZoomControls(false);
        s.setDisplayZoomControls(false);
        webView.setLongClickable(false);
        webView.setHapticFeedbackEnabled(false);
        webView.setOverScrollMode(View.OVER_SCROLL_NEVER);
        // Sentuhan stik tidak boleh dicegat parent untuk gesture apa pun;
        // tap secepat apa pun harus langsung sampai ke halaman.
        webView.setOnTouchListener((v, e) -> {
            if (v.getParent() != null) {
                v.getParent().requestDisallowInterceptTouchEvent(true);
            }
            return false; // tetap diteruskan ke WebView/halaman
        });
        webView.setWebViewClient(new WebViewClient() {
            @Override
            public void onReceivedError(WebView view, WebResourceRequest req, WebResourceError err) {
                if (req.isForMainFrame()) {
                    showHome("Tidak bisa menyambung ke laptop. Cek: penerima "
                            + "MULAI-STIK.bat masih jalan? HP satu WiFi dengan laptop? "
                            + "Token berubah tiap penerima dijalankan ulang, "
                            + "scan QR yang paling baru.");
                }
            }

            @Override
            public void onReceivedHttpError(WebView view, WebResourceRequest req,
                                            WebResourceResponse resp) {
                if (req.isForMainFrame() && resp.getStatusCode() == 403) {
                    showHome("Laptop menolak alamat ini (token salah/kedaluwarsa). "
                            + "Scan QR yang sedang tampil di terminal laptop sekarang.");
                }
            }
        });
        setContentView(webView);
        webView.loadUrl(url);
        Toast.makeText(this, "Menyambung... tombol Back buat kembali ke awal",
                Toast.LENGTH_SHORT).show();
    }

    private void hideSystemBars() {
        getWindow().getDecorView().setSystemUiVisibility(
                View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY
                        | View.SYSTEM_UI_FLAG_FULLSCREEN
                        | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION
                        | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN
                        | View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION
                        | View.SYSTEM_UI_FLAG_LAYOUT_STABLE);
    }

    private void handleBack() {
        if (inWeb || inScan) {
            showHome(null);
        } else {
            finish();
        }
    }

    @Override
    public void onBackPressed() {
        handleBack();
    }

    @Override
    protected void onPause() {
        super.onPause();
        stopCamera();
        if (webView != null) webView.onPause();
    }

    @Override
    protected void onResume() {
        super.onResume();
        if (webView != null) webView.onResume();
        if (inScan && camera == null) showScan();
    }

    @Override
    protected void onDestroy() {
        stopCamera();
        if (webView != null) webView.destroy();
        super.onDestroy();
    }

    private int dp(int v) {
        return (int) (v * getResources().getDisplayMetrics().density + 0.5f);
    }
}
