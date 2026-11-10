package com.furqon.app;

import android.app.Activity;
import android.content.Context;
import android.content.Intent;
import android.graphics.Color;
import android.graphics.Typeface;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;

import org.json.JSONArray;
import org.json.JSONObject;

/** Hamma asosiy ekranlarning umumiy asosi: fon, status bar chegarasi, pastki navigatsiya, serverga buyruq yuborish. */
abstract class Screen extends Activity {
    interface Cb { void done(boolean ok, String text); }

    interface Pick { void on(int index); }

    static final String[][] NAV = {
        {"home", "Bosh sahifa"}, {"chat", "Chat"}, {"brain", "Miya"}, {"calendar", "Reja"}, {"gear", "Sozlamalar"}};
    static final Class<?>[] NAV_TO = {HomeActivity.class, ChatActivity.class, BrainActivity.class, PlanActivity.class, SettingsActivity.class};

    protected final Handler ui = new Handler(Looper.getMainLooper());
    protected Prefs prefs;
    protected FrameLayout root;
    protected LinearLayout content;           // nav ustidagi asosiy joy
    protected boolean resumed = false;
    private WakeEngine wake;

    /** NAV indeksi, yoki -1 (nav ko'rsatilmaydi). */
    abstract int navIndex();

    boolean horizon() { return false; }

    boolean needsPairing() { return true; }

    /** Uyg'otish iborasini shu ekranda tinglash kerakmi. */
    boolean listensForWake() { return false; }

    /** Uyg'otish iborasi aytildi. */
    void onWake(String rest) {
        Intent i = rest.isEmpty() ? new Intent(this, ListenActivity.class)
            : new Intent(this, ChatActivity.class).putExtra("text", rest).putExtra("speak", true);
        startActivity(i);
    }

    abstract void build(LinearLayout body);

    protected boolean pairedOk() { return prefs.paired(); }

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        prefs = Prefs.of(this);
        if (needsPairing() && !prefs.paired()) {
            startActivity(new Intent(this, MainActivity.class));
            finish();
            return;
        }
        getWindow().setStatusBarColor(Color.TRANSPARENT);
        getWindow().setNavigationBarColor(Fx.NAVY1);
        getWindow().getDecorView().setSystemUiVisibility(View.SYSTEM_UI_FLAG_LAYOUT_STABLE | View.SYSTEM_UI_FLAG_LAYOUT_FULL_SCREEN);
        root = new FrameLayout(this);
        root.addView(new BgView(this, horizon()), new FrameLayout.LayoutParams(-1, -1));
        LinearLayout col = new LinearLayout(this);
        col.setOrientation(LinearLayout.VERTICAL);
        col.setPadding(0, statusBar(), 0, 0);
        content = new LinearLayout(this);
        content.setOrientation(LinearLayout.VERTICAL);
        col.addView(content, new LinearLayout.LayoutParams(-1, 0, 1f));
        if (navIndex() >= 0) col.addView(navBar(), new LinearLayout.LayoutParams(-1, -2));
        root.addView(col, new FrameLayout.LayoutParams(-1, -1));
        setContentView(root);
        build(content);
        content.setAlpha(0f);
        content.setTranslationY(Fx.dp(this, 10));
        content.animate().alpha(1f).translationY(0f).setDuration(280).start();
        if (listensForWake()) {
            wake = new WakeEngine(this, new WakeEngine.Callback() {
                @Override public void onWake(String rest) { ui.post(() -> Screen.this.onWake(rest)); }

                @Override public void onGaveUp(int error) {
                    ui.post(() -> {
                        getSharedPreferences("furqon_chat", Context.MODE_PRIVATE).edit().putBoolean("wake", false).apply();
                        toast("«Hi FURQON» to'xtadi: ovoz tanish ishlamayapti" + (error > 0 ? " (" + error + ")" : "") + ".");
                    });
                }
            });
        }
    }

    protected int statusBar() {
        int id = getResources().getIdentifier("status_bar_height", "dimen", "android");
        return id > 0 ? getResources().getDimensionPixelSize(id) : Fx.dp(this, 24);
    }

    protected boolean wakePref() {
        return getSharedPreferences("furqon_chat", Context.MODE_PRIVATE).getBoolean("wake", false);
    }

    protected void toast(String s) { Toast.makeText(this, s, Toast.LENGTH_LONG).show(); }

    protected void go(Class<?> c) { startActivity(new Intent(this, c)); }

    // ------------------------------------------------------------ navigatsiya
    private View navBar() {
        LinearLayout bar = new LinearLayout(this);
        bar.setOrientation(LinearLayout.HORIZONTAL);
        bar.setGravity(Gravity.CENTER);
        bar.setBackground(Fx.outline(this, 0xF006123F, 0x55F2B84B, 22, 1));
        bar.setPadding(Fx.dp(this, 6), Fx.dp(this, 8), Fx.dp(this, 6), Fx.dp(this, 8));
        for (int i = 0; i < NAV.length; i++) {
            final int idx = i;
            boolean on = i == navIndex();
            int col = on ? Fx.GOLD : Fx.MUTED;
            LinearLayout it = new LinearLayout(this);
            it.setOrientation(LinearLayout.VERTICAL);
            it.setGravity(Gravity.CENTER);
            it.setPadding(0, Fx.dp(this, 4), 0, Fx.dp(this, 4));
            if (on) it.setBackground(Fx.fill(this, 0x26F2B84B, 14));
            it.addView(new IconView(this, NAV[i][0], col), new LinearLayout.LayoutParams(Fx.dp(this, 28), Fx.dp(this, 28)));
            TextView t = new TextView(this);
            t.setText(NAV[i][1]);
            t.setTextSize(10);
            t.setTextColor(col);
            t.setSingleLine(true);
            if (on) t.setTypeface(Typeface.DEFAULT_BOLD);
            it.addView(t);
            it.setOnClickListener(v -> {
                if (idx == navIndex()) return;
                startActivity(new Intent(this, NAV_TO[idx]).addFlags(Intent.FLAG_ACTIVITY_REORDER_TO_FRONT | Intent.FLAG_ACTIVITY_NO_ANIMATION));
                overridePendingTransition(android.R.anim.fade_in, android.R.anim.fade_out);
            });
            LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(0, -2, 1f);
            lp.setMargins(Fx.dp(this, 2), 0, Fx.dp(this, 2), 0);
            bar.addView(it, lp);
        }
        LinearLayout.LayoutParams outer = new LinearLayout.LayoutParams(-1, -2);
        FrameLayout wrap = new FrameLayout(this);
        FrameLayout.LayoutParams wl = new FrameLayout.LayoutParams(-1, -2);
        wl.setMargins(Fx.dp(this, 10), Fx.dp(this, 4), Fx.dp(this, 10), Fx.dp(this, 8));
        wrap.addView(bar, wl);
        wrap.setLayoutParams(outer);
        return wrap;
    }

    // ------------------------------------------------------------ yordamchi komponentlar
    protected TextView label(String s, int sp, int color, boolean bold) {
        TextView t = new TextView(this);
        t.setText(s);
        t.setTextSize(sp);
        t.setTextColor(color);
        if (bold) t.setTypeface(Typeface.DEFAULT_BOLD);
        return t;
    }

    protected LinearLayout glassCard() {
        LinearLayout l = new LinearLayout(this);
        l.setOrientation(LinearLayout.VERTICAL);
        l.setBackground(Fx.glass(this, 18, Fx.EDGE));
        l.setPadding(Fx.dp(this, 16), Fx.dp(this, 14), Fx.dp(this, 16), Fx.dp(this, 14));
        return l;
    }

    protected LinearLayout.LayoutParams lp(int l, int t, int r, int b) {
        LinearLayout.LayoutParams p = new LinearLayout.LayoutParams(-1, ViewGroup.LayoutParams.WRAP_CONTENT);
        p.setMargins(Fx.dp(this, l), Fx.dp(this, t), Fx.dp(this, r), Fx.dp(this, b));
        return p;
    }

    /** Sarlavha qatori: orqaga (ixtiyoriy) + matn. */
    protected View titleBar(String title, boolean back) {
        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setGravity(Gravity.CENTER_VERTICAL);
        row.setPadding(Fx.dp(this, 16), Fx.dp(this, 10), Fx.dp(this, 16), Fx.dp(this, 6));
        if (back) {
            IconView b = new IconView(this, "back", Fx.TEXT);
            b.setOnClickListener(v -> finish());
            row.addView(b, new LinearLayout.LayoutParams(Fx.dp(this, 36), Fx.dp(this, 36)));
        }
        row.addView(label(title, 20, Fx.TEXT, true));
        return row;
    }

    /** Segmentlar: bir qator pill tugmalar, tanlangani oltin. */
    protected LinearLayout segments(String[] labels, int selected, Pick pick) {
        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setBackground(Fx.glass(this, 22, Fx.EDGE));
        row.setPadding(Fx.dp(this, 4), Fx.dp(this, 4), Fx.dp(this, 4), Fx.dp(this, 4));
        for (int i = 0; i < labels.length; i++) {
            final int idx = i;
            TextView t = new TextView(this);
            t.setText(labels[i]);
            t.setGravity(Gravity.CENTER);
            t.setTextSize(13);
            t.setSingleLine(true);
            boolean on = i == selected;
            t.setTextColor(on ? 0xFF1B1200 : Fx.TEXT);
            if (on) { t.setTypeface(Typeface.DEFAULT_BOLD); t.setBackground(Fx.fill(this, Fx.GOLD, 18)); }
            t.setPadding(Fx.dp(this, 6), Fx.dp(this, 9), Fx.dp(this, 6), Fx.dp(this, 9));
            t.setOnClickListener(v -> pick.on(idx));
            row.addView(t, new LinearLayout.LayoutParams(0, -2, 1f));
        }
        return row;
    }

    /** Gorizontal aylanuvchi chip-tablar (ko'p bo'lim uchun). Tanlangani oltin. */
    protected View chipTabs(String[] labels, int selected, Pick pick) {
        android.widget.HorizontalScrollView hs = new android.widget.HorizontalScrollView(this);
        hs.setHorizontalScrollBarEnabled(false);
        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.HORIZONTAL);
        for (int i = 0; i < labels.length; i++) {
            final int idx = i;
            boolean on = i == selected;
            TextView t = label(labels[i], 13, on ? 0xFF1B1200 : Fx.TEXT, on);
            t.setBackground(on ? Fx.fill(this, Fx.GOLD, 18) : Fx.outline(this, 0x66132466, Fx.EDGE, 18, 1));
            t.setPadding(Fx.dp(this, 14), Fx.dp(this, 8), Fx.dp(this, 14), Fx.dp(this, 8));
            t.setOnClickListener(v -> pick.on(idx));
            LinearLayout.LayoutParams p = new LinearLayout.LayoutParams(-2, -2);
            p.setMargins(0, 0, Fx.dp(this, 8), 0);
            row.addView(t, p);
        }
        hs.addView(row);
        return hs;
    }

    /** Oltin chiziqli katta tugma. */
    protected TextView goldButton(String text, View.OnClickListener l) {
        TextView t = new TextView(this);
        t.setText(text);
        t.setTextSize(15);
        t.setTextColor(Fx.GOLD2);
        t.setTypeface(Typeface.DEFAULT_BOLD);
        t.setGravity(Gravity.CENTER);
        t.setBackground(Fx.outline(this, 0x33132466, Fx.GOLD, 26, 1.5f));
        t.setPadding(Fx.dp(this, 16), Fx.dp(this, 13), Fx.dp(this, 16), Fx.dp(this, 13));
        t.setOnClickListener(l);
        return t;
    }

    protected ScrollView scroller(LinearLayout inner) {
        ScrollView sv = new ScrollView(this);
        sv.setVerticalScrollBarEnabled(false);
        sv.setFillViewport(false);
        sv.addView(inner, new ViewGroup.LayoutParams(-1, ViewGroup.LayoutParams.WRAP_CONTENT));
        return sv;
    }

    /** Kartani ketma-ket «suzib» chiqarish animatsiyasi. */
    protected void reveal(View v, int order) {
        v.setAlpha(0f);
        v.setTranslationY(Fx.dp(this, 14));
        v.animate().alpha(1f).translationY(0f).setStartDelay(60L * order).setDuration(300).start();
    }

    // ------------------------------------------------------------ server
    /** Botga buyruq yoki gap yuboradi (orqa oqimda), javob matni ui oqimida qaytadi. */
    protected void cmd(String text, Cb cb) {
        new Thread(() -> {
            boolean ok = false;
            String out;
            try {
                Api.Result r = Api.post(prefs, "/api/v1/chat", new JSONObject().put("text", text));
                if (r.ok()) {
                    StringBuilder sb = new StringBuilder();
                    JSONArray m = r.json.optJSONArray("messages");
                    for (int i = 0; m != null && i < m.length(); i++) sb.append(sb.length() > 0 ? "\n\n" : "").append(m.optString(i));
                    out = sb.toString();
                    ok = true;
                } else {
                    out = ChatLogic.errorText(r.code, r.serverError());
                }
            } catch (Exception e) {
                out = "Xato: " + e.getClass().getSimpleName();
            }
            final boolean fo = ok;
            final String fs = out;
            ui.post(() -> { if (!isFinishing()) cb.done(fo, fs); });
        }, "cmd").start();
    }

    protected void wakePause() { if (wake != null) wake.stop(); }

    protected void wakeResume() {
        if (wake != null && resumed && wakePref() && WakeEngine.micOk(this)) wake.start();
    }

    // ------------------------------------------------------------ hayot sikli
    @Override
    protected void onResume() {
        super.onResume();
        resumed = true;
        if (wake != null && wakePref() && WakeEngine.micOk(this)) wake.start();
    }

    @Override
    protected void onPause() {
        super.onPause();
        resumed = false;
        if (wake != null) wake.stop();
    }

    @Override
    protected void onDestroy() {
        super.onDestroy();
        ui.removeCallbacksAndMessages(null);
        if (wake != null) wake.destroy();
    }
}
