package local.edith.hud;

import android.Manifest;
import android.app.Activity;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.graphics.Insets;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.RippleDrawable;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.view.Gravity;
import android.view.View;
import android.view.WindowInsets;
import android.view.WindowInsetsController;
import android.view.WindowManager;
import android.webkit.*;
import android.widget.*;
import android.window.OnBackInvokedDispatcher;
import java.util.ArrayList;
import com.google.zxing.integration.android.IntentIntegrator;
import com.google.zxing.integration.android.IntentResult;
import java.security.MessageDigest;

/** A local display for EDITH. Inference and workspace tools stay on the laptop. */
public class MainActivity extends Activity {
    private static final String DISPLAY_URL = "http://127.0.0.1:8765/";
    private static final int MEDIA_PERMISSION = 7;
    private static final int OPEN_DOCUMENT = 8;
    private static final int BACKGROUND = 0xff131314;
    private static final String STOP_LIVE =
            "if(typeof window.edithStopLive==='function'){window.edithStopLive();}"
            + "else{if(typeof stopCamera==='function'){stopCamera();}"
            + "if(typeof stopMic==='function'){stopMic();}"
            + "if(window.speechSynthesis){window.speechSynthesis.cancel();}}";
    private WebView web;
    private PermissionRequest pending;
    private ValueCallback<Uri[]> fileChoice;
    private ScrollView offline;
    private ProgressBar loading;
    private boolean pageFailed;
    private String retryUrl = DISPLAY_URL;
    private String pairedOrigin = "http://127.0.0.1:8765";
    private String certificatePin = "";

    private void scanPairing() {
        new IntentIntegrator(this).setDesiredBarcodeFormats(IntentIntegrator.QR_CODE)
            .setPrompt("Scan EDITH's pairing QR").setBeepEnabled(false)
            .setOrientationLocked(false).initiateScan();
    }
    private boolean acceptPairing(Uri uri) {
        try {
            if (!"edith".equals(uri.getScheme()) || !"pair".equals(uri.getHost())) return false;
            String endpoint = uri.getQueryParameter("endpoint"), code = uri.getQueryParameter("code");
            String fingerprint = uri.getQueryParameter("fingerprint");
            if (endpoint == null || code == null || !code.matches("[A-Za-z0-9_-]{32,100}")) return false;
            Uri target = Uri.parse(endpoint);
            boolean usb = "http://127.0.0.1:8765".equals(endpoint);
            String host = target.getHost();
            boolean lan = host != null && (host.startsWith("192.168.") || host.startsWith("10.")
                || host.matches("172\\.(1[6-9]|2[0-9]|3[01])\\..*"));
            if (!usb && !("https".equals(target.getScheme()) && target.getPort() == 8766
                && lan && host.matches("[0-9.]+") && fingerprint != null
                && fingerprint.matches("[a-f0-9]{64}"))) return false;
            if (target.getUserInfo() != null || target.getQuery() != null || target.getFragment() != null
                || (target.getPath() != null && !target.getPath().isEmpty())) return false;
            pairedOrigin = endpoint; certificatePin = usb ? "" : fingerprint;
            getPreferences(MODE_PRIVATE).edit().putString("origin", pairedOrigin)
                .putString("pin", certificatePin).apply();
            retryUrl = pairedOrigin + "/#pair=" + Uri.encode(code);
            web.loadUrl(retryUrl); return true;
        } catch (RuntimeException error) { return false; }
    }

    private int dp(int value) {
        return Math.round(value * getResources().getDisplayMetrics().density);
    }
    private boolean local(Uri uri) {
        Uri target = Uri.parse(pairedOrigin);
        return target.getScheme().equals(uri.getScheme()) && target.getHost().equals(uri.getHost())
                && uri.getPort() == target.getPort() && uri.getUserInfo() == null;
    }
    private void openDisplay(Intent intent) {
        if (intent.getData() != null && acceptPairing(intent.getData())) { intent.setData(null); return; }
        String code = intent.getStringExtra("pair_code");
        intent.removeExtra("pair_code");
        // Only accept opaque nonces produced by the local pairing launcher.
        if (code != null && !code.matches("[A-Za-z0-9_-]{32,100}")) code = null;
        if (code != null) { pairedOrigin = "http://127.0.0.1:8765"; certificatePin = ""; }
        retryUrl = pairedOrigin + "/" + (code == null ? "" : "#pair=" + Uri.encode(code));
        stopLive();
        denyPending();
        cancelFileChoice();
        web.loadUrl(retryUrl);
    }
    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        pairedOrigin = getPreferences(MODE_PRIVATE).getString("origin", pairedOrigin);
        certificatePin = getPreferences(MODE_PRIVATE).getString("pin", "");
        getWindow().setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE);
        getWindow().setStatusBarColor(BACKGROUND);
        getWindow().setNavigationBarColor(BACKGROUND);
        FrameLayout surface = new FrameLayout(this);
        surface.setBackgroundColor(BACKGROUND);
        // Keep system navigation available and the composer clear of keyboard/cutouts.
        if (Build.VERSION.SDK_INT >= 30) {
            getWindow().setDecorFitsSystemWindows(false);
            surface.setOnApplyWindowInsetsListener((view, insets) -> {
                Insets safe = insets.getInsets(WindowInsets.Type.systemBars()
                        | WindowInsets.Type.displayCutout() | WindowInsets.Type.ime());
                view.setPadding(safe.left, safe.top, safe.right, safe.bottom);
                return WindowInsets.CONSUMED;
            });
        }
        web = new WebView(this);
        web.setBackgroundColor(BACKGROUND);
        WebSettings settings = web.getSettings();
        settings.setJavaScriptEnabled(true);
        settings.setDomStorageEnabled(false);
        settings.setAllowFileAccess(false);
        settings.setAllowContentAccess(false);
        settings.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        settings.setMediaPlaybackRequiresUserGesture(true);
        web.setWebViewClient(new WebViewClient() {
            @Override public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                if ("edith://scan".equals(request.getUrl().toString())) { scanPairing(); return true; }
                return !local(request.getUrl());
            }
            @Override public void onReceivedSslError(WebView view, SslErrorHandler handler,
                    android.net.http.SslError error) {
                try {
                    byte[] encoded = android.net.http.SslCertificate.saveState(error.getCertificate())
                        .getByteArray("x509-certificate");
                    java.security.cert.X509Certificate cert = (java.security.cert.X509Certificate)
                        java.security.cert.CertificateFactory.getInstance("X.509")
                        .generateCertificate(new java.io.ByteArrayInputStream(encoded));
                    cert.checkValidity();
                    StringBuilder digest = new StringBuilder();
                    for (byte b : MessageDigest.getInstance("SHA-256").digest(cert.getEncoded()))
                        digest.append(String.format("%02x", b & 0xff));
                    if (local(Uri.parse(error.getUrl())) && !certificatePin.isEmpty()
                            && certificatePin.equals(digest.toString())) { handler.proceed(); return; }
                } catch (Exception ignored) { }
                handler.cancel(); showOffline();
            }
            @Override public void onPageStarted(WebView view, String url, android.graphics.Bitmap icon) {
                denyPending();
                cancelFileChoice();
                pageFailed = false;
                offline.setVisibility(View.GONE);
                loading.setVisibility(View.VISIBLE);
            }
            @Override public void onPageFinished(WebView view, String url) {
                loading.setVisibility(View.GONE);
                if (!pageFailed) {
                    offline.setVisibility(View.GONE);
                    // The page consumes the one-use nonce; do not replay it on later retries.
                    retryUrl = pairedOrigin + "/";
                }
            }
            @Override public void onReceivedError(WebView view, WebResourceRequest request,
                    WebResourceError error) {
                if (request.isForMainFrame()) showOffline();
            }
            @Override public void onReceivedHttpError(WebView view, WebResourceRequest request,
                    WebResourceResponse response) {
                if (request.isForMainFrame() && response.getStatusCode() >= 400) showOffline();
            }
        });
        web.setWebChromeClient(new WebChromeClient() {
            @Override public boolean onShowFileChooser(WebView view,
                    ValueCallback<Uri[]> callback, FileChooserParams parameters) {
                if (view.getUrl() == null || !local(Uri.parse(view.getUrl()))
                        || parameters.getMode() != FileChooserParams.MODE_OPEN || fileChoice != null) {
                    callback.onReceiveValue(null);
                    return true;
                }
                Intent choose = new Intent(Intent.ACTION_OPEN_DOCUMENT);
                choose.addCategory(Intent.CATEGORY_OPENABLE);
                choose.setType("*/*");
                choose.putExtra(Intent.EXTRA_MIME_TYPES, new String[]{"image/png", "image/jpeg",
                        "image/webp", "text/*", "application/json", "application/octet-stream"});
                choose.putExtra(Intent.EXTRA_ALLOW_MULTIPLE, false);
                choose.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
                fileChoice = callback;
                try { startActivityForResult(choose, OPEN_DOCUMENT); }
                catch (android.content.ActivityNotFoundException error) {
                    cancelFileChoice();
                    Toast.makeText(MainActivity.this, R.string.picker_unavailable, Toast.LENGTH_LONG).show();
                }
                return true;
            }
            @Override public void onPermissionRequest(PermissionRequest request) {
                runOnUiThread(() -> {
                    if (!local(request.getOrigin()) || pending != null || isFinishing()) {
                        request.deny(); return;
                    }
                    ArrayList<String> permissions = new ArrayList<>();
                    for (String resource : request.getResources()) {
                        String permission;
                        if (PermissionRequest.RESOURCE_VIDEO_CAPTURE.equals(resource)) {
                            permission = Manifest.permission.CAMERA;
                        } else if (PermissionRequest.RESOURCE_AUDIO_CAPTURE.equals(resource)) {
                            permission = Manifest.permission.RECORD_AUDIO;
                        } else { request.deny(); return; }
                        if (checkSelfPermission(permission) != PackageManager.PERMISSION_GRANTED
                                && !permissions.contains(permission)) permissions.add(permission);
                    }
                    if (permissions.isEmpty()) request.grant(request.getResources());
                    else {
                        pending = request;
                        requestPermissions(permissions.toArray(new String[0]), MEDIA_PERMISSION);
                    }
                });
            }
            @Override public void onPermissionRequestCanceled(PermissionRequest request) {
                if (pending == request) pending = null;
            }
        });
        surface.addView(web, new FrameLayout.LayoutParams(-1, -1));
        offline = offlinePanel();
        surface.addView(offline, new FrameLayout.LayoutParams(-1, -1));
        loading = new ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal);
        loading.setIndeterminate(true);
        loading.setIndeterminateTintList(android.content.res.ColorStateList.valueOf(0xffa8c7fa));
        surface.addView(loading, new FrameLayout.LayoutParams(-1, dp(3), Gravity.TOP));
        setContentView(surface);
        if (Build.VERSION.SDK_INT >= 30) {
            // PhoneWindow's decor view may not exist before setContentView (Android 16).
            surface.post(() -> {
                WindowInsetsController controller = surface.getWindowInsetsController();
                if (controller != null) controller.setSystemBarsAppearance(0,
                        WindowInsetsController.APPEARANCE_LIGHT_STATUS_BARS
                        | WindowInsetsController.APPEARANCE_LIGHT_NAVIGATION_BARS);
            });
        }
        if (Build.VERSION.SDK_INT >= 33) {
            getOnBackInvokedDispatcher().registerOnBackInvokedCallback(
                    OnBackInvokedDispatcher.PRIORITY_DEFAULT, this::handleBack);
        }
        openDisplay(getIntent());
    }
    private TextView label(String text, int size, int color) {
        TextView label = new TextView(this);
        label.setText(text);
        label.setTextSize(size);
        label.setTextColor(color);
        label.setTypeface(Typeface.create("sans-serif", Typeface.NORMAL));
        label.setLineSpacing(dp(4), 1);
        return label;
    }
    private ScrollView offlinePanel() {
        ScrollView scroll = new ScrollView(this);
        scroll.setBackgroundColor(BACKGROUND);
        scroll.setFillViewport(true);
        scroll.setVisibility(View.GONE);
        LinearLayout column = new LinearLayout(this);
        column.setOrientation(LinearLayout.VERTICAL);
        column.setGravity(Gravity.CENTER_VERTICAL);
        column.setPadding(dp(28), dp(32), dp(28), dp(32));
        TextView brand = label("EDITH", 16, 0xffc4c7c5);
        brand.setLetterSpacing(.16f);
        column.addView(brand);
        TextView title = label(getString(R.string.offline_title), 34, 0xffe3e3e3);
        title.setPadding(0, dp(32), 0, dp(16));
        if (Build.VERSION.SDK_INT >= 28) title.setAccessibilityHeading(true);
        column.addView(title);
        column.addView(label(getString(R.string.offline_description),
                17, 0xffc4c7c5));
        LinearLayout steps = new LinearLayout(this);
        steps.setOrientation(LinearLayout.VERTICAL);
        steps.setPadding(dp(20), dp(20), dp(20), dp(20));
        GradientDrawable card = new GradientDrawable();
        card.setColor(0xff1e1f20);
        card.setCornerRadius(dp(24));
        steps.setBackground(card);
        LinearLayout.LayoutParams cardLayout = new LinearLayout.LayoutParams(-1, -2);
        cardLayout.setMargins(0, dp(28), 0, dp(24));
        steps.addView(label(getString(R.string.offline_step_start), 16, 0xffe3e3e3));
        TextView start = label("LAUNCH-EDITH-HUD.ps1", 12, 0xffa8c7fa);
        start.setPadding(dp(24), dp(6), 0, dp(20));
        steps.addView(start);
        steps.addView(label(getString(R.string.offline_step_usb), 16, 0xffe3e3e3));
        TextView usb = label(getString(R.string.offline_usb_hint), 14, 0xffc4c7c5);
        usb.setPadding(dp(24), dp(6), 0, dp(20));
        steps.addView(usb);
        steps.addView(label(getString(R.string.offline_step_pair), 16, 0xffe3e3e3));
        TextView pair = label("CONNECT-EDITH-ANDROID.ps1", 12, 0xffa8c7fa);
        pair.setPadding(dp(24), dp(6), 0, 0);
        steps.addView(pair);
        column.addView(steps, cardLayout);
        Button retry = new Button(this);
        retry.setText(R.string.offline_retry);
        retry.setAllCaps(false);
        retry.setTextSize(16);
        retry.setTextColor(0xff062e6f);
        GradientDrawable button = new GradientDrawable();
        button.setColor(0xffa8c7fa);
        button.setCornerRadius(dp(28));
        retry.setBackground(new RippleDrawable(
                android.content.res.ColorStateList.valueOf(0x226666ff), button, null));
        retry.setOnClickListener(view -> web.loadUrl(retryUrl));
        column.addView(retry, new LinearLayout.LayoutParams(-1, dp(56)));
        Button scan = new Button(this);
        scan.setText("Scan pairing QR"); scan.setOnClickListener(v -> scanPairing());
        column.addView(scan, new LinearLayout.LayoutParams(-1, dp(56)));
        TextView note = label(getString(R.string.offline_note),
                13, 0xff9aa0a6);
        note.setPadding(0, dp(20), 0, 0);
        column.addView(note);
        scroll.addView(column, new ScrollView.LayoutParams(-1, -2));
        return scroll;
    }
    private void showOffline() {
        pageFailed = true;
        stopLive();
        loading.setVisibility(View.GONE);
        offline.setVisibility(View.VISIBLE);
        offline.announceForAccessibility(getString(R.string.offline_announcement));
    }
    private void stopLive() {
        if (web != null) web.evaluateJavascript(STOP_LIVE, null);
    }
    private void denyPending() {
        if (pending != null) { pending.deny(); pending = null; }
    }
    private void cancelFileChoice() {
        if (fileChoice != null) { fileChoice.onReceiveValue(null); fileChoice = null; }
    }
    @Override protected void onActivityResult(int request, int result, Intent data) {
        super.onActivityResult(request, result, data);
        IntentResult scanned = IntentIntegrator.parseActivityResult(request, result, data);
        if (scanned != null) {
            if (scanned.getContents() != null && !acceptPairing(Uri.parse(scanned.getContents())))
                Toast.makeText(this, "Invalid EDITH pairing QR", Toast.LENGTH_LONG).show();
            return;
        }
        if (request != OPEN_DOCUMENT || fileChoice == null) return;
        ValueCallback<Uri[]> callback = fileChoice;
        fileChoice = null;
        Uri selected = result == RESULT_OK && data != null ? data.getData() : null;
        // Accept only the document explicitly selected through Android's picker. No persisted grant.
        if (selected != null && "content".equals(selected.getScheme())
                && web.getUrl() != null && local(Uri.parse(web.getUrl()))) {
            callback.onReceiveValue(new Uri[]{selected});
        } else callback.onReceiveValue(null);
    }
    private void handleBack() {
        if (offline.getVisibility() == View.VISIBLE) { finish(); return; }
        web.evaluateJavascript("(()=>{if(typeof window.edithHandleBack==='function'"
                + "&&window.edithHandleBack())return true;"
                + "const dialog=document.querySelector('dialog[open]');"
                + "if(dialog){dialog.close();return true;}return false;})()", handled -> {
            if (!"true".equals(handled)) finish();
        });
    }
    @SuppressWarnings("deprecation")
    @Override public void onBackPressed() { handleBack(); }
    @Override protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        setIntent(intent);
        if (intent.hasExtra("pair_code")) openDisplay(intent);
    }
    @Override public void onRequestPermissionsResult(int code, String[] permissions, int[] results) {
        super.onRequestPermissionsResult(code, permissions, results);
        if (code != MEDIA_PERMISSION || pending == null) return;
        boolean granted = results.length > 0;
        for (int result : results) granted &= result == PackageManager.PERMISSION_GRANTED;
        if (granted) pending.grant(pending.getResources()); else pending.deny();
        pending = null;
    }
    @Override protected void onPause() {
        stopLive();
        if (web != null) web.onPause();
        super.onPause();
    }
    @Override protected void onResume() {
        super.onResume(); if (web != null) web.onResume();
    }
    @Override protected void onDestroy() {
        denyPending();
        cancelFileChoice();
        if (web != null) { stopLive(); web.stopLoading(); web.destroy(); }
        super.onDestroy();
    }
}
