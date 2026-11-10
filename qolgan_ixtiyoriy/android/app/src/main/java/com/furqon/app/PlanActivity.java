package com.furqon.app;

import android.content.Intent;
import android.view.Gravity;
import android.view.View;
import android.widget.LinearLayout;
import android.widget.TextView;

import org.json.JSONObject;

import java.util.Calendar;

/** Reja va maqsadlar: bugun/hafta/oy, vazifalar, odatlar, maqsadlar. Ma'lumot serverdagi haqiqiy buyruqlardan olinadi. */
public class PlanActivity extends Screen {
    private static final String[] RANGE = {"Bugun", "Hafta", "Oy"};
    private static final String[] RANGE_CMD = {"/kun", "/week", "/plan"};
    private static final String[] MORE = {"Vazifalar", "Odatlar", "Maqsadlar"};
    private static final String[] MORE_CMD = {"/tasks", "/habit", "/goal"};
    private static final String[] QUOTES = {"Katta maqsadlar kichik qadamlar bilan boshlanadi.", "Mukammallik emas, davomiylik g'alaba keltiradi.",
        "Bugungi mashq ertangi ishonchdir.", "Intizom: xohlamaganingda ham qilish.", "Har kuni 1% yaxshiroq bo'l.", "Eng yaxshi vaqt: hozir.",
        "Kichik odatlar katta natija beradi."};

    private int range = 0, more = 0, gen1 = 0, gen2 = 0;
    private LinearLayout progress, main, extra;

    @Override int navIndex() { return 3; }

    @Override
    void build(LinearLayout body) {
        LinearLayout col = new LinearLayout(this);
        col.setOrientation(LinearLayout.VERTICAL);
        col.setPadding(Fx.dp(this, 16), Fx.dp(this, 4), Fx.dp(this, 16), Fx.dp(this, 12));
        LinearLayout head = new LinearLayout(this);
        head.setGravity(Gravity.CENTER_VERTICAL);
        head.addView(new IconView(this, "calendar", Fx.GOLD), new LinearLayout.LayoutParams(Fx.dp(this, 34), Fx.dp(this, 34)));
        TextView t = label("Reja va maqsadlar", 22, Fx.TEXT, true);
        t.setPadding(Fx.dp(this, 10), 0, 0, 0);
        head.addView(t);
        col.addView(head, lp(0, 8, 0, 12));

        col.addView(segments(RANGE, range, i -> { range = i; recreate(); }), lp(0, 0, 0, 12));
        progress = glassCard();
        col.addView(progress, lp(0, 0, 0, 12));
        reveal(progress, 0);
        main = glassCard();
        col.addView(main, lp(0, 0, 0, 12));
        reveal(main, 1);

        col.addView(goldButton("Yangi vazifa qo'shish  +", v ->
            startActivity(new Intent(this, ChatActivity.class).putExtra("prefill", "/task "))), lp(0, 0, 0, 14));

        col.addView(chipTabs(MORE, more, i -> { more = i; recreate(); }), lp(0, 0, 0, 10));
        extra = glassCard();
        col.addView(extra, lp(0, 0, 0, 14));

        TextView q = label("“" + QUOTES[Calendar.getInstance().get(Calendar.DAY_OF_YEAR) % QUOTES.length] + "”", 14, Fx.GOLD2, false);
        q.setGravity(Gravity.CENTER);
        q.setAlpha(0.9f);
        col.addView(q, lp(16, 4, 16, 8));
        body.addView(scroller(col), new LinearLayout.LayoutParams(-1, 0, 1f));

        loadProgress();
        loadMain();
        loadExtra();
    }

    @Override
    protected void onCreate(android.os.Bundle b) {
        if (b != null) { range = b.getInt("range", 0); more = b.getInt("more", 0); }
        super.onCreate(b);
    }

    @Override
    protected void onSaveInstanceState(android.os.Bundle o) {
        super.onSaveInstanceState(o);
        o.putInt("range", range);
        o.putInt("more", more);
    }

    private void loadProgress() {
        progress.removeAllViews();
        progress.addView(label("Bugungi progress", 12, Fx.GOLD, true));
        TextView txt = label("…", 14, Fx.MUTED, false);
        progress.addView(txt, lp(0, 4, 0, 8));
        LinearLayout bar = new LinearLayout(this);
        bar.setBackground(Fx.fill(this, 0x33FFFFFF, 6));
        View fill = new View(this);
        fill.setBackground(Fx.fill(this, Fx.GOLD, 6));
        View rest = new View(this);
        bar.addView(fill, new LinearLayout.LayoutParams(0, Fx.dp(this, 8), 0.001f));
        bar.addView(rest, new LinearLayout.LayoutParams(0, Fx.dp(this, 8), 1f));
        progress.addView(bar, lp(0, 0, 0, 0));
        new Thread(() -> {
            Api.Result r = Api.get(prefs, "/api/v1/home");
            ui.post(() -> {
                if (isFinishing()) return;
                JSONObject plan = r.ok() ? r.json.optJSONObject("plan") : null;
                if (plan == null || plan.optInt("total") == 0) {
                    txt.setText(r.ok() ? "Bugun uchun reja hali kiritilmagan. Daftar rasmini yoki rejangizni suhbatda yuboring." : "Server bilan aloqa yo'q");
                    return;
                }
                int done = plan.optInt("done"), total = plan.optInt("total");
                txt.setText(done + " / " + total + " bajarildi");
                txt.setTextColor(Fx.TEXT);
                ((LinearLayout.LayoutParams) fill.getLayoutParams()).weight = Math.max(0.001f, done / (float) total);
                ((LinearLayout.LayoutParams) rest.getLayoutParams()).weight = Math.max(0.001f, 1f - done / (float) total);
                bar.requestLayout();
            });
        }, "plan-home").start();
    }

    private void fill(LinearLayout card, String title, String command, boolean first) {
        card.removeAllViews();
        card.addView(label(title, 17, Fx.GOLD, true), lp(0, 0, 0, 6));
        TextView body = label("Yuklanmoqda…", 14, Fx.MUTED, false);
        card.addView(body);
        final int my = first ? ++gen1 : ++gen2;
        cmd(command, (ok, text) -> {
            if (my != (first ? gen1 : gen2)) return;
            body.setText(text.isEmpty() ? "Hozircha ma'lumot yo'q." : text);
            body.setTextColor(ok ? Fx.TEXT : Fx.WARN);
            body.setTextIsSelectable(true);
            body.setLineSpacing(0f, 1.15f);
        });
    }

    private void loadMain() { fill(main, RANGE[range], RANGE_CMD[range], true); }

    private void loadExtra() {
        fill(extra, MORE[more], MORE_CMD[more], false);
    }
}
