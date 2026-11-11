package com.furqon.app;

import android.app.Activity;
import android.content.Intent;
import android.os.Bundle;

/**
 * Kirish nuqtasi (launcher). Ekran chizmaydi, faqat yo'naltiradi:
 *  - telefon serverga ulangan bo'lsa -> FurqonWebActivity (asosiy FURQON interfeysi)
 *  - ulanmagan yoki "native" belgisi bo'lsa -> MainActivity (ulash, ruxsatlar, sinov markazi)
 */
public class HomeActivity extends Activity {

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        route(getIntent());
        finish();
    }

    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        setIntent(intent);
        route(intent);
        finish();
    }

    private void route(Intent in) {
        boolean nativeUi = in != null && in.getBooleanExtra("native", false);
        boolean wake = in != null && in.getBooleanExtra("wake", false);
        Class<?> target = (!nativeUi && Prefs.of(this).paired())
            ? FurqonWebActivity.class
            : MainActivity.class;
        Intent i = new Intent(this, target);
        if (wake) i.putExtra("wake", true);
        startActivity(i);
    }
}
