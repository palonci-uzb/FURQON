package com.furqon.app;

import android.graphics.drawable.Drawable;
import android.view.Gravity;
import android.view.View;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.TextView;

import org.json.JSONArray;
import org.json.JSONObject;

import java.util.Locale;

/** Ilovalar: ulangan va kuzatiladigan ilovalar (haqiqiy ikonkalari), bugungi vaqti, ochish. Ro'yxatni botdagi /apps boshqaradi. */
public class AppsActivity extends Screen {
    private LinearLayout list, usageCard;

    @Override int navIndex() { return -1; }

    @Override
    void build(LinearLayout body) {
        body.addView(titleBar("Ilovalar", true), new LinearLayout.LayoutParams(-1, -2));
        LinearLayout col = new LinearLayout(this);
        col.setOrientation(LinearLayout.VERTICAL);
        col.setPadding(Fx.dp(this, 16), Fx.dp(this, 4), Fx.dp(this, 16), Fx.dp(this, 16));
        col.addView(label("Ulangan va kuzatilayotgan ilovalar", 13, Fx.MUTED, false), lp(0, 0, 0, 10));
        usageCard = glassCard();
        col.addView(usageCard, lp(0, 0, 0, 10));
        list = new LinearLayout(this);
        list.setOrientation(LinearLayout.VERTICAL);
        col.addView(list, lp(0, 0, 0, 0));
        LinearLayout hint = glassCard();
        hint.addView(label("Ilova qo'shish", 14, Fx.GOLD, true));
        hint.addView(label("Telegram botda: /apps add <nom> <paket yoki https-havola>\nMasalan: /apps add Telegram org.telegram.messenger", 13, Fx.MUTED, false), lp(0, 4, 0, 0));
        col.addView(hint, lp(0, 12, 0, 0));
        body.addView(scroller(col), new LinearLayout.LayoutParams(-1, 0, 1f));
    }

    @Override
    protected void onResume() {
        super.onResume();
        usage();
        load();
    }

    private void usage() {
        usageCard.removeAllViews();
        if (UsageTracker.granted(this)) {
            usageCard.addView(label("Kuzatuv yoqilgan", 14, Fx.OK, true));
            usageCard.addView(label("Faqat ro'yxatdagi ilovalarning bugungi vaqti va ochilishlar soni yuboriladi. Ichidagi mazmun o'qilmaydi.", 12, Fx.MUTED, false), lp(0, 4, 0, 0));
        } else {
            usageCard.addView(label("Kuzatuv o'chiq", 14, Fx.WARN, true));
            usageCard.addView(label("Ilovalarga qancha vaqt sarflashingizni ko'rish uchun «Foydalanish statistikasi» ruxsati kerak. Ichidagi mazmun o'qilmaydi.", 12, Fx.MUTED, false), lp(0, 4, 0, 8));
            usageCard.addView(goldButton("Ruxsat berish", v -> Perms.request(this, Perms.USAGE)));
        }
    }

    private void load() {
        new Thread(() -> {
            Api.Result reg = Api.get(prefs, "/api/v1/registry");
            Api.Result conn = Api.get(prefs, "/api/v1/apps");
            if (reg.ok()) AppRegistry.fetch(this);
            ui.post(() -> {
                if (isFinishing()) return;
                list.removeAllViews();
                if (!reg.ok()) { list.addView(label(ChatLogic.errorText(reg.code, reg.serverError()), 14, Fx.WARN, false)); return; }
                JSONArray a = reg.json.optJSONArray("apps");
                if (a == null || a.length() == 0) { list.addView(label("Ro'yxat bo'sh.", 14, Fx.MUTED, false)); return; }
                JSONArray c = conn.ok() ? conn.json.optJSONArray("apps") : null;
                for (int i = 0; i < a.length(); i++) {
                    View row = row(a.optJSONObject(i), c);
                    if (row != null) { list.addView(row); reveal(row, i); }
                }
            });
        }, "apps").start();
    }

    private static String minutes(int sec) {
        int m = Math.round(sec / 60f);
        return m < 60 ? m + " daq" : (m / 60) + " soat" + (m % 60 > 0 ? " " + (m % 60) + " daq" : "");
    }

    private View row(JSONObject o, JSONArray conn) {
        if (o == null) return null;
        AppRegistry.Entry e = new AppRegistry.Entry();
        e.label = o.optString("label");
        e.pkg = o.optString("package");
        e.url = o.optString("url");
        e.watch = o.optInt("watch", 1) == 1;
        e.launch = o.optInt("launch", 1) == 1;
        String line = "";
        boolean linked = false;
        for (int k = 0; conn != null && k < conn.length(); k++) {
            JSONObject c = conn.optJSONObject(k);
            if (c != null && c.optString("label").equalsIgnoreCase(e.label) && c.optBoolean("connected")) { line = c.optString("line"); linked = true; }
        }
        boolean inst = AppRegistry.installed(this, e);
        int today = o.optInt("today_sec");
        String sub = today > 0 ? "bugun " + minutes(today) + " · " + o.optInt("today_opens") + " marta"
            : !line.isEmpty() ? line : inst ? "o'rnatilgan" : (e.url.isEmpty() ? "o'rnatilmagan" : "veb orqali ochiladi");
        boolean ok = linked || inst || !e.url.isEmpty();

        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setGravity(Gravity.CENTER_VERTICAL);
        row.setBackground(Fx.glass(this, 18, Fx.EDGE));
        row.setPadding(Fx.dp(this, 14), Fx.dp(this, 12), Fx.dp(this, 14), Fx.dp(this, 12));
        Drawable d = AppRegistry.icon(this, e);
        if (d != null) {
            ImageView iv = new ImageView(this);
            iv.setImageDrawable(d);
            row.addView(iv, new LinearLayout.LayoutParams(Fx.dp(this, 48), Fx.dp(this, 48)));
        } else {
            TextView ph = label(e.label.isEmpty() ? "?" : e.label.substring(0, 1).toUpperCase(Locale.ROOT), 22, Fx.GOLD, true);
            ph.setGravity(Gravity.CENTER);
            ph.setBackground(Fx.outline(this, 0x33F2B84B, Fx.GOLD, 12, 1));
            row.addView(ph, new LinearLayout.LayoutParams(Fx.dp(this, 48), Fx.dp(this, 48)));
        }
        LinearLayout mid = new LinearLayout(this);
        mid.setOrientation(LinearLayout.VERTICAL);
        mid.setPadding(Fx.dp(this, 12), 0, Fx.dp(this, 8), 0);
        mid.addView(label(e.label, 16, Fx.TEXT, true));
        mid.addView(label(sub, 12, Fx.MUTED, false));
        mid.addView(label(e.watch ? (ok ? "● kuzatuv yoqilgan" : "○ kuzatuv") : "○ kuzatilmaydi", 11, ok && e.watch ? Fx.OK : Fx.MUTED, true));
        row.addView(mid, new LinearLayout.LayoutParams(0, -2, 1f));
        TextView open = label("Ochish", 13, 0xFF1B1200, true);
        open.setBackground(Fx.fill(this, Fx.GOLD, 16));
        open.setPadding(Fx.dp(this, 14), Fx.dp(this, 8), Fx.dp(this, 14), Fx.dp(this, 8));
        row.addView(open);
        row.setOnClickListener(v -> { String m = AppRegistry.open(this, e); if (!m.isEmpty()) toast(m); });
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(-1, -2);
        lp.setMargins(0, 0, 0, Fx.dp(this, 8));
        row.setLayoutParams(lp);
        return row;
    }
}
