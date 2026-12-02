package com.furqon.app;

import android.Manifest;
import android.app.Activity;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.view.View;
import android.view.Window;
import android.webkit.JavascriptInterface;
import android.webkit.PermissionRequest;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.widget.Toast;
import android.webkit.WebViewClient;

/**
 * Yangi FURQON interfeysi (server /app sahifasi) — haqiqiy Android ilova ichida.
 * Faqat o'z serveri (https) ichida ishlaydi; kalit/token faqat qurilmada saqlanadi.
 */
public class FurqonWebActivity extends Activity {
    private static final int REQ_MIC = 71;
    private static final int REQ_FILE = 72;
    private android.widget.TextView splash;

    private void hideSplash() {
        if (splash == null) return;
        final android.view.View sp = splash;
        splash = null;
        web.setVisibility(View.VISIBLE);
        sp.animate().alpha(0f).setDuration(220).withEndAction(new Runnable() { @Override public void run() { sp.setVisibility(View.GONE); } }).start();
    }
    private android.webkit.ValueCallback<Uri[]> fileCb;
    private WebView web;
    private PermissionRequest pendingPerm;
    private String[] pendingRes;
    private String host = "";

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        Prefs prefs = Prefs.of(this);
        if (!prefs.paired()) { goNative(); return; }
        Window w = getWindow();
        w.setStatusBarColor(Color.parseColor("#050A1C"));
        w.setNavigationBarColor(Color.parseColor("#050A1C"));
        if (Build.VERSION.SDK_INT >= 23) {
            w.getDecorView().setSystemUiVisibility(0);
        }
        String base = prefs.serverUrl().trim();
        while (base.endsWith("/")) base = base.substring(0, base.length() - 1);
        Uri u = Uri.parse(base);
        host = u.getHost() == null ? "" : u.getHost();
        if (!"https".equals(u.getScheme()) && !isLocal(host)) { goNative(); return; }

        web = new WebView(this);
        web.setBackgroundColor(Color.parseColor("#050A1C"));
        web.setLayerType(View.LAYER_TYPE_HARDWARE, null);
        // Sahifa to'liq tayyor bo'lguncha logotipli qorong'i qoplama: "xira, shakli buzuq" birinchi ko'rinish yo'q
        final android.widget.FrameLayout root = new android.widget.FrameLayout(this);
        root.setBackgroundColor(Color.parseColor("#050A1C"));
        root.addView(web, new android.widget.FrameLayout.LayoutParams(-1, -1));
        splash = new android.widget.TextView(this);
        splash.setText("FURQON");
        splash.setTextColor(Color.parseColor("#E8B84A"));
        splash.setTextSize(28);
        splash.setLetterSpacing(0.25f);
        splash.setGravity(android.view.Gravity.CENTER);
        splash.setBackgroundColor(Color.parseColor("#050A1C"));
        root.addView(splash, new android.widget.FrameLayout.LayoutParams(-1, -1));
        web.setVisibility(View.INVISIBLE);
        setContentView(root);
        splash.postDelayed(new Runnable() { @Override public void run() { hideSplash(); } }, 7000);
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setMediaPlaybackRequiresUserGesture(false);
        s.setAllowFileAccess(false);
        s.setAllowContentAccess(false);
        web.addJavascriptInterface(new Bridge(), "FurqonAndroid");
        // Hujjat (pptx/docx/xlsx/pdf) havolasi: Yuklashlar papkasiga tushiradi
        web.setDownloadListener(new android.webkit.DownloadListener() {
            @Override public void onDownloadStart(String url, String ua, String cd, String mime, long len) {
                try {
                    android.app.DownloadManager.Request rq = new android.app.DownloadManager.Request(Uri.parse(url));
                    rq.setNotificationVisibility(android.app.DownloadManager.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED);
                    rq.setDestinationInExternalPublicDir(android.os.Environment.DIRECTORY_DOWNLOADS, android.webkit.URLUtil.guessFileName(url, cd, mime));
                    ((android.app.DownloadManager) getSystemService(DOWNLOAD_SERVICE)).enqueue(rq);
                    Toast.makeText(FurqonWebActivity.this, "Yuklanmoqda… (Yuklashlar papkasi)", Toast.LENGTH_LONG).show();
                } catch (RuntimeException e) {
                    Toast.makeText(FurqonWebActivity.this, "Yuklab bo'lmadi", Toast.LENGTH_LONG).show();
                }
            }
        });
        web.setWebViewClient(new WebViewClient() {
            @Override public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest r) {
                Uri t = r.getUrl();
                if (host.equalsIgnoreCase(t.getHost())) return false;
                try { startActivity(new Intent(Intent.ACTION_VIEW, t)); } catch (Exception ignored) { }
                return true;
            }
            @Override public void onReceivedError(WebView v, WebResourceRequest r, android.webkit.WebResourceError e) {
                if (r.isForMainFrame()) v.loadData(offlineHtml(), "text/html; charset=utf-8", "utf-8");
            }
        });
        web.setWebChromeClient(new WebChromeClient() {
            /** <input type=file>: rasm tanlash (galereya/kamera). Busiz WebView'da rasm yuborib bo'lmaydi. */
            @Override public boolean onShowFileChooser(WebView v, android.webkit.ValueCallback<Uri[]> cb, FileChooserParams params) {
                if (fileCb != null) fileCb.onReceiveValue(null);
                fileCb = cb;
                try {
                    Intent pick = new Intent(Intent.ACTION_GET_CONTENT);
                    pick.addCategory(Intent.CATEGORY_OPENABLE);
                    pick.setType("image/*");
                    startActivityForResult(Intent.createChooser(pick, "Rasm tanlang"), REQ_FILE);
                } catch (Exception e) {
                    fileCb = null;
                    cb.onReceiveValue(null);
                    return false;
                }
                return true;
            }

            @Override public void onPermissionRequest(final PermissionRequest req) {
                runOnUiThread(new Runnable() { @Override public void run() {
                    if (!host.equalsIgnoreCase(Uri.parse(req.getOrigin().toString()).getHost())) { req.deny(); return; }
                    java.util.ArrayList<String> web = new java.util.ArrayList<String>();
                    java.util.ArrayList<String> need = new java.util.ArrayList<String>();
                    for (String r : req.getResources()) {
                        if (PermissionRequest.RESOURCE_AUDIO_CAPTURE.equals(r)) {
                            web.add(r);
                            if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) need.add(Manifest.permission.RECORD_AUDIO);
                        } else if (PermissionRequest.RESOURCE_VIDEO_CAPTURE.equals(r)) {
                            web.add(r);
                            if (checkSelfPermission(Manifest.permission.CAMERA) != PackageManager.PERMISSION_GRANTED) need.add(Manifest.permission.CAMERA);
                        }
                    }
                    if (web.isEmpty()) { req.deny(); return; }
                    pendingRes = web.toArray(new String[0]);
                    if (need.isEmpty()) {
                        req.grant(pendingRes);
                    } else {
                        pendingPerm = req;
                        requestPermissions(need.toArray(new String[0]), REQ_MIC);
                    }
                }});
            }
        });
        // token URL fragment orqali beriladi (serverga yuborilmaydi), sahifa uni o'qib, tozalaydi
        web.loadUrl(base + "/app#t=" + prefs.token());
    }

    private static boolean isLocal(String h) {
        return "localhost".equals(h) || "10.0.2.2".equals(h) || h.startsWith("192.168.");
    }

    private String offlineHtml() {
        return "<html><body style='background:#050a1c;color:#e8eefc;font-family:sans-serif;text-align:center;padding-top:30vh'>"
             + "<h2 style='color:#e9c46a'>FURQON</h2><p>Serverga ulanib bo'lmadi.</p>"
             + "<button style='padding:12px 22px;border-radius:12px;border:0;background:#e9c46a;font-size:16px' "
             + "onclick='FurqonAndroid.reload()'>Qayta urinish</button></body></html>";
    }

    private void goNative() {
        Intent i = new Intent(this, HomeActivity.class);
        i.putExtra("native", true);
        startActivity(i);
        finish();
    }

    @Override
    protected void onActivityResult(int req, int res, Intent data) {
        super.onActivityResult(req, res, data);
        if (req != REQ_FILE || fileCb == null) return;
        Uri[] out = null;
        if (res == RESULT_OK && data != null && data.getData() != null) out = new Uri[] {data.getData()};
        fileCb.onReceiveValue(out);
        fileCb = null;
    }

    @Override
    public void onRequestPermissionsResult(int code, String[] perms, int[] res) {
        super.onRequestPermissionsResult(code, perms, res);
        if (code == REQ_MIC && pendingPerm != null) {
            boolean all = res.length > 0;
            for (int r : res) if (r != PackageManager.PERMISSION_GRANTED) all = false;
            if (all) pendingPerm.grant(pendingRes); else pendingPerm.deny();
            pendingPerm = null;
        }
    }

    @Override
    public void onBackPressed() {
        if (web != null && web.canGoBack()) web.goBack(); else super.onBackPressed();
    }

    @Override
    protected void onDestroy() {
        if (web != null) { web.removeJavascriptInterface("FurqonAndroid"); web.destroy(); }
        super.onDestroy();
    }

    /** Sahifadan chaqiriladi (faqat o'z sahifamiz yuklanadi). */
    private class Bridge {
        @JavascriptInterface public void openSettings() {
            runOnUiThread(new Runnable() { @Override public void run() {
                Intent i = new Intent(FurqonWebActivity.this, SettingsActivity.class);
                startActivity(i);
            }});
        }
        /** Ishonch oynasini ochadi. "ok" | "a11y" (Maxsus imkoniyatlar yoqilmagan) | "err". */
        @JavascriptInterface public String trustOpen(final int minutes) {
            if (minutes != 5 && minutes != 10 && minutes != 60) return "err";
            if (!FurqonAccessibilityService.connected) {
                runOnUiThread(new Runnable() { @Override public void run() {
                    try { startActivity(new Intent(android.provider.Settings.ACTION_ACCESSIBILITY_SETTINGS)); } catch (RuntimeException ignored) { }
                }});
                return "a11y";
            }
            new Thread(new Runnable() { @Override public void run() { TrustService.open(getApplicationContext(), minutes); } }, "furqon-trust-open").start();
            return "ok";
        }
        /** Mikrofonni tayyorlaydi (rejim NORMAL, ovozsizlik o'chiriladi) va holatni matn qilib qaytaradi (tashxis uchun). */
        /** Sahifa to'liq chizilib bo'lgach chaqiriladi. */
        @JavascriptInterface public void ready() {
            runOnUiThread(new Runnable() { @Override public void run() { hideSplash(); } });
        }
        @JavascriptInterface public String micPrep() {
            try {
                android.media.AudioManager am = (android.media.AudioManager) getSystemService(android.content.Context.AUDIO_SERVICE);
                int mode = am.getMode();
                boolean muted = am.isMicrophoneMute();
                if (mode != android.media.AudioManager.MODE_IN_CALL && mode != android.media.AudioManager.MODE_NORMAL) am.setMode(android.media.AudioManager.MODE_NORMAL);
                if (muted) am.setMicrophoneMute(false);
                int active = android.os.Build.VERSION.SDK_INT >= 24 ? am.getActiveRecordingConfigurations().size() : -1;
                return "rejim=" + mode + ", mikrofon-ovozsiz=" + muted + ", faol-yozuvlar=" + active
                    + ", ruxsat=" + (checkSelfPermission(android.Manifest.permission.RECORD_AUDIO) == android.content.pm.PackageManager.PERMISSION_GRANTED);
            } catch (RuntimeException e) {
                return "tashxis xatosi: " + e.getClass().getSimpleName();
            }
        }
        @JavascriptInterface public void trustClose() { TrustService.close(getApplicationContext()); }
        @JavascriptInterface public int trustLeft() {
            long l = Prefs.of(getApplicationContext()).trustUntil() - System.currentTimeMillis();
            return l > 0 ? (int) (l / 1000) : 0;
        }
        @JavascriptInterface public void reload() {
            runOnUiThread(new Runnable() { @Override public void run() { recreate(); }});
        }
        @JavascriptInterface public void unpair() {
            Prefs.of(FurqonWebActivity.this).clearPairing();
        }
    }
}
