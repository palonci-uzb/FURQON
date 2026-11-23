package com.furqon.app;

import android.Manifest;
import android.app.AlertDialog;
import android.content.Context;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.net.Uri;
import android.view.Gravity;
import android.view.View;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.TextView;

/** Sozlamalar. API kalitlar ilovada saqlanmaydi: ular serverda (Render) turadi. */
public class SettingsActivity extends Screen {
    private static final int REQ_MIC = 93;
    private SharedPreferences sp;
    private LinearLayout box, providersBox, permsBox;
    private ToggleView wakeToggle;

    @Override int navIndex() { return 4; }

    /** Oltin yoqish/o'chirish tugmasi. */
    private static final class ToggleView extends View {
        private boolean on;
        private final android.graphics.Paint p = new android.graphics.Paint(android.graphics.Paint.ANTI_ALIAS_FLAG);

        ToggleView(Context c, boolean on) { super(c); this.on = on; }

        void set(boolean v) { on = v; invalidate(); }

        @Override protected void onMeasure(int w, int h) { setMeasuredDimension(Fx.dp(getContext(), 50), Fx.dp(getContext(), 30)); }

        @Override protected void onDraw(android.graphics.Canvas c) {
            float w = getWidth(), h = getHeight();
            p.setColor(on ? Fx.GOLD : 0x55FFFFFF);
            c.drawRoundRect(0, 0, w, h, h / 2, h / 2, p);
            p.setColor(on ? 0xFFFFF3CC : 0xFFD7DEF0);
            c.drawCircle(on ? w - h / 2f : h / 2f, h / 2f, h / 2f - Fx.dp(getContext(), 3), p);
        }
    }

    @Override
    void build(LinearLayout body) {
        sp = getSharedPreferences("furqon_chat", Context.MODE_PRIVATE);
        body.addView(label("Sozlamalar", 24, Fx.TEXT, true), lp(18, 12, 18, 6));
        box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setPadding(Fx.dp(this, 16), 0, Fx.dp(this, 16), Fx.dp(this, 14));
        body.addView(scroller(box), new LinearLayout.LayoutParams(-1, 0, 1f));
        render();
    }

    @Override
    protected void onResume() {
        super.onResume();
        if (box != null) render();
    }

    private void render() {
        box.removeAllViews();
        int n = 0;

        LinearLayout head = glassCard();
        head.setOrientation(LinearLayout.HORIZONTAL);
        head.setGravity(Gravity.CENTER_VERTICAL);
        head.setBackground(Fx.glass(this, 20, Fx.EDGE_GOLD));
        head.addView(new LogoView(this), new LinearLayout.LayoutParams(Fx.dp(this, 56), Fx.dp(this, 56)));
        LinearLayout nm = new LinearLayout(this);
        nm.setOrientation(LinearLayout.VERTICAL);
        nm.setPadding(Fx.dp(this, 12), 0, 0, 0);
        nm.addView(label("FURQON", 18, Fx.GOLD, true));
        nm.addView(label("Clarity beyond the noise", 12, Fx.MUTED, false));
        nm.addView(label("Versiya " + version(), 11, Fx.MUTED, false));
        head.addView(nm, new LinearLayout.LayoutParams(0, -2, 1f));
        box.addView(head, lp(0, 4, 0, 12));
        reveal(head, n++);

        box.addView(section("AI"), lp(2, 4, 0, 6));
        LinearLayout ai = glassCard();
        ai.setPadding(Fx.dp(this, 4), Fx.dp(this, 4), Fx.dp(this, 4), Fx.dp(this, 4));
        ai.addView(row("globe", "AI provayderi", "Cloud AI (server)", null, v -> toggleProviders()));
        providersBox = new LinearLayout(this);
        providersBox.setOrientation(LinearLayout.VERTICAL);
        providersBox.setPadding(Fx.dp(this, 14), 0, Fx.dp(this, 14), Fx.dp(this, 8));
        providersBox.setVisibility(View.GONE);
        ai.addView(providersBox);
        ai.addView(row("brain", "Model", "Sifat yoki tezlik", null, v -> pickModel()));
        ai.addView(info("API kalitlar serverda (Render) saqlanadi. Ilovada ko'rsatilmaydi va kiritilmaydi: shu xavfsizroq. Qo'shish: Render > Environment."));
        box.addView(ai, lp(0, 0, 0, 12));
        reveal(ai, n++);

        box.addView(section("Ovoz"), lp(2, 4, 0, 6));
        LinearLayout voice = glassCard();
        voice.setPadding(Fx.dp(this, 4), Fx.dp(this, 4), Fx.dp(this, 4), Fx.dp(this, 4));
        voice.addView(row("globe", "Til", "O'zbek (uz-UZ)", null, v -> toast("Til hozircha faqat o'zbekcha: telefoningizning ovoz tanishi shu tilda ishlaydi.")));
        ToggleView speak = new ToggleView(this, sp.getBoolean("speak", false));
        voice.addView(row("sound", "Javobni ovozda o'qish", "TTS: telefon ovozi", speak, v -> {
            boolean now = !sp.getBoolean("speak", false);
            sp.edit().putBoolean("speak", now).apply();
            speak.set(now);
        }));
        wakeToggle = new ToggleView(this, wakePref());
        voice.addView(row("ear", "Hi / Hey FURQON", "Ekran ochiq paytda tinglaydi", wakeToggle, v -> toggleWake()));
        voice.addView(info("«Hi FURQON» telefonning ovoz tanishi bilan ishlaydi: internet kerak, ilova yopiq yoki ekran o'chiq bo'lsa tinglamaydi. Doimiy fon tinglash hozircha yo'q."));
        box.addView(voice, lp(0, 0, 0, 12));
        reveal(voice, n++);

        box.addView(section("Maxfiylik va ulanish"), lp(2, 4, 0, 6));
        LinearLayout pr = glassCard();
        pr.setPadding(Fx.dp(this, 4), Fx.dp(this, 4), Fx.dp(this, 4), Fx.dp(this, 4));
        boolean notif = Perms.notifications(this);
        pr.addView(row("bell", "Bildirishnomalar", notif ? "Ruxsat berilgan" : "Ruxsat kerak", null, v -> {
            if (notif) toast("Bildirishnomalar yoqilgan"); else Perms.request(this, Perms.NOTIFICATIONS);
        }));
        pr.addView(row("shield", "Ishonch oynasi", Prefs.of(this).trustActive() ? "Ochiq — yopish uchun bosing" : "AI shu muddat so'ramasdan ishlaydi",
            null, v -> trustDialog()));
        pr.addView(row("shield", "Maxfiylik va ruxsatlar", "Ruxsatlar ro'yxati", null, v -> togglePerms()));
        permsBox = new LinearLayout(this);
        permsBox.setOrientation(LinearLayout.VERTICAL);
        permsBox.setPadding(Fx.dp(this, 14), 0, Fx.dp(this, 14), Fx.dp(this, 8));
        permsBox.setVisibility(View.GONE);
        pr.addView(permsBox);
        pr.addView(row("apps", "Server va qurilma", host(), null, v -> go(MainActivity.class)));
        pr.addView(row("info", "Ilova haqida", "FURQON " + version(), null, v -> toast("FURQON " + version() + ": shaxsiy AI yordamchi. Cloud AI orqali ishlaydi.")));
        box.addView(pr, lp(0, 0, 0, 12));
        reveal(pr, n++);
    }

    private TextView section(String s) { return label(s, 12, Fx.GOLD, true); }

    private TextView info(String s) {
        TextView t = label(s, 11, Fx.MUTED, false);
        t.setPadding(Fx.dp(this, 14), Fx.dp(this, 2), Fx.dp(this, 14), Fx.dp(this, 8));
        return t;
    }

    private View row(String icon, String title, String value, View trailing, View.OnClickListener l) {
        LinearLayout r = new LinearLayout(this);
        r.setOrientation(LinearLayout.HORIZONTAL);
        r.setGravity(Gravity.CENTER_VERTICAL);
        r.setPadding(Fx.dp(this, 12), Fx.dp(this, 12), Fx.dp(this, 12), Fx.dp(this, 12));
        r.addView(new IconView(this, icon, Fx.GOLD), new LinearLayout.LayoutParams(Fx.dp(this, 30), Fx.dp(this, 30)));
        LinearLayout mid = new LinearLayout(this);
        mid.setOrientation(LinearLayout.VERTICAL);
        mid.setPadding(Fx.dp(this, 12), 0, Fx.dp(this, 8), 0);
        mid.addView(label(title, 15, Fx.TEXT, false));
        mid.addView(label(value, 12, Fx.MUTED, false));
        r.addView(mid, new LinearLayout.LayoutParams(0, -2, 1f));
        if (trailing != null) r.addView(trailing);
        else {
            IconView chev = new IconView(this, "back", Fx.MUTED);
            chev.setRotation(180f);
            r.addView(chev, new LinearLayout.LayoutParams(Fx.dp(this, 22), Fx.dp(this, 22)));
        }
        r.setOnClickListener(l);
        return r;
    }

    private String version() {
        try {
            return getPackageManager().getPackageInfo(getPackageName(), 0).versionName;
        } catch (PackageManager.NameNotFoundException e) {
            return "?";
        }
    }

    private String host() {
        String u = Uri.parse(prefs.serverUrl()).getHost();
        return u == null ? "Ulanmagan" : u;
    }

    // ------------------------------------------------------------ amallar
    private void toggleProviders() {
        if (providersBox.getVisibility() == View.VISIBLE) { providersBox.setVisibility(View.GONE); return; }
        providersBox.removeAllViews();
        TextView t = label("Yuklanmoqda…", 12, Fx.MUTED, false);
        providersBox.addView(t);
        providersBox.setVisibility(View.VISIBLE);
        cmd("/providers", (ok, text) -> { t.setText(text); t.setTextColor(ok ? Fx.TEXT : Fx.WARN); t.setTextIsSelectable(true); });
    }

    private void pickModel() {
        String[] items = {"Aqlli (smart): sifatliroq javob", "Tez (fast): tezroq javob"};
        new AlertDialog.Builder(this, android.R.style.Theme_DeviceDefault_Dialog_Alert).setTitle("Model darajasi")
            .setItems(items, (d, which) -> cmd(which == 0 ? "/model smart" : "/model fast", (ok, text) -> toast(text)))
            .show();
    }

    private void toggleWake() {
        boolean now = !wakePref();
        if (now && checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(new String[]{Manifest.permission.RECORD_AUDIO}, REQ_MIC);
            return;
        }
        sp.edit().putBoolean("wake", now).apply();
        wakeToggle.set(now);
        if (now) toast("«Hi FURQON» yoqildi: bosh sahifa yoki suhbat ochiq turganda tinglaydi.");
    }

    @Override
    public void onRequestPermissionsResult(int code, String[] perms, int[] res) {
        super.onRequestPermissionsResult(code, perms, res);
        if (code == REQ_MIC && res.length > 0 && res[0] == PackageManager.PERMISSION_GRANTED) toggleWake();
        else if (code == REQ_MIC) toast("«Hi FURQON» uchun mikrofon ruxsati kerak.");
    }

    private void togglePerms() {
        if (permsBox.getVisibility() == View.VISIBLE) { permsBox.setVisibility(View.GONE); return; }
        permsBox.removeAllViews();
        for (Perms.Item it : Perms.items(this)) {
            LinearLayout r = new LinearLayout(this);
            r.setOrientation(LinearLayout.VERTICAL);
            r.setPadding(0, Fx.dp(this, 6), 0, Fx.dp(this, 6));
            r.addView(label((it.ok ? "✓ " : "○ ") + it.title, 14, it.ok ? Fx.OK : Fx.TEXT, true));
            r.addView(label(it.why, 11, Fx.MUTED, false));
            if (!it.ok) {
                final String key = it.key;
                r.setOnClickListener(v -> Perms.request(this, key));
            }
            permsBox.addView(r);
        }
        permsBox.setVisibility(View.VISIBLE);
    }

    private void trustDialog() {
        final Prefs p = Prefs.of(this);
        if (p.trustActive()) {
            TrustService.close(this);
            toast("Ishonch oynasi yopildi");
            return;
        }
        if (!FurqonAccessibilityService.connected) {
            toast("Avval Sozlamalar > Maxsus imkoniyatlar > FURQON'ni yoqing");
            try { startActivity(new android.content.Intent(android.provider.Settings.ACTION_ACCESSIBILITY_SETTINGS)); } catch (RuntimeException ignored) { }
            return;
        }
        final int[] mins = {5, 10, 60};
        new AlertDialog.Builder(this)
            .setTitle("Ishonch oynasi")
            .setMessage("Tanlangan muddat davomida FURQON AI shu qurilmada ekranni o'qiydi, bosadi va yozadi, hech narsa so'ramaydi. "
                + "Bildirishnomada qolgan vaqt ko'rinib turadi. Parol maydonlari o'qilmaydi. Ekran qulflangan bo'lsa ishlamaydi.")
            .setItems(new String[] {"5 daqiqa", "10 daqiqa", "1 soat"}, (d, which) -> {
                final int m = mins[which];
                new Thread(() -> {
                    boolean ok = TrustService.open(getApplicationContext(), m);
                    runOnUiThread(() -> toast(ok ? "Ishonch oynasi ochildi: " + m + " daqiqa" : "Serverga ulanib bo'lmadi"));
                }, "furqon-trust-open").start();
            })
            .setNegativeButton("Bekor", null)
            .show();
    }
}
