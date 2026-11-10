package com.furqon.app;

import android.app.Activity;
import android.content.Intent;
import android.graphics.Color;
import android.net.Uri;
import android.os.Bundle;
import android.webkit.CookieManager;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.FrameLayout;

/**
 * Ilova telefonda o'rnatilmagan bo'lsa, uning veb-versiyasini FURQON ichida ochadi. Faqat https va faqat shu sayt:
 * boshqa manzillar tizim brauzerida ochiladi. Kirish (login) cookie'lari saqlanadi.
 */
public class WebActivity extends Activity {
    private WebView web;
    private String host = "";

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        String url = getIntent().getStringExtra("url");
        String title = getIntent().getStringExtra("title");
        Uri u = url == null ? null : Uri.parse(url);
        if (u == null || !"https".equals(u.getScheme()) || u.getHost() == null) { finish(); return; }
        host = u.getHost();
        if (title != null) setTitle(title);
        web = new WebView(this);
        web.setBackgroundColor(Color.parseColor("#0B1020"));
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setAllowFileAccess(false);
        s.setAllowContentAccess(false);
        s.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        CookieManager.getInstance().setAcceptCookie(true);
        web.setWebViewClient(new WebViewClient() {
            @Override public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest r) {
                Uri t = r.getUrl();
                if ("https".equals(t.getScheme()) && host.equalsIgnoreCase(t.getHost())) return false;
                if ("https".equals(t.getScheme())) {
                    try { startActivity(new Intent(Intent.ACTION_VIEW, t)); } catch (RuntimeException ignored) { }
                }
                return true;
            }
        });
        setContentView(new FrameLayout(this) {{ addView(web, -1, -1); }});
        web.loadUrl(url);
    }

    @Override
    public void onBackPressed() {
        if (web != null && web.canGoBack()) web.goBack(); else super.onBackPressed();
    }

    @Override
    protected void onPause() {
        super.onPause();
        CookieManager.getInstance().flush();
    }

    @Override
    protected void onDestroy() {
        if (web != null) { web.destroy(); web = null; }
        super.onDestroy();
    }
}
