package com.furqon.app;

import android.content.Intent;
import android.graphics.Typeface;
import android.os.Bundle;
import android.view.Gravity;
import android.view.View;
import android.widget.LinearLayout;
import android.widget.TextView;

import org.json.JSONObject;

import java.util.Calendar;

/** Bosh sahifa: belgi, globus-orb, salom, «Hi FURQON deb ayting…» va tezkor bo'limlar. */
public class HomeActivity extends Screen {
    private TextView badge, planLine, wakeLine;
    private final Runnable refresh = new Runnable() {
        @Override public void run() {
            load();
            ui.postDelayed(this, 60_000);
        }
    };

    /** Ulangan bo'lsa — yangi FURQON interfeysi (veb) ochiladi; "native" belgisi bilan eski ekran. */
    @Override
    protected void onCreate(Bundle b) {
        if (!getIntent().getBooleanExtra("native", false) && Prefs.of(this).paired()) {
            startActivity(new Intent(this, FurqonWebActivity.class));
            finish();
            return;
        }
        super.onCreate(b);
    }

    @Override int navIndex() { return 0; }

    @Override boolean horizon() { return true; }

    @Override boolean listensForWake() { return true; }

    @Override
    void build(LinearLayout body) {
        LinearLayout col = new LinearLayout(this);
        col.setOrientation(LinearLayout.VERTICAL);
        col.setGravity(Gravity.CENTER_HORIZONTAL);
        col.setPadding(Fx.dp(this, 18), Fx.dp(this, 6), Fx.dp(this, 18), Fx.dp(this, 12));

        // yuqori qator: holat + sozlama
        LinearLayout top = new LinearLayout(this);
        top.setOrientation(LinearLayout.HORIZONTAL);
        top.setGravity(Gravity.CENTER_VERTICAL);
        badge = label("● …", 12, Fx.MUTED, true);
        badge.setBackground(Fx.glass(this, 16, Fx.EDGE));
        badge.setPadding(Fx.dp(this, 12), Fx.dp(this, 6), Fx.dp(this, 12), Fx.dp(this, 6));
        top.addView(badge, new LinearLayout.LayoutParams(0, -2, 1f));
        IconView gear = new IconView(this, "gear", Fx.TEXT);
        gear.setOnClickListener(v -> go(SettingsActivity.class));
        top.addView(gear, new LinearLayout.LayoutParams(Fx.dp(this, 38), Fx.dp(this, 38)));
        col.addView(top, lp(0, 0, 0, 0));

        col.addView(new LogoView(this), new LinearLayout.LayoutParams(Fx.dp(this, 84), Fx.dp(this, 84)));
        TextView word = label("FURQON", 30, Fx.GOLD, true);
        word.setLetterSpacing(0.28f);
        word.setGravity(Gravity.CENTER);
        col.addView(word, lp(0, 0, 0, 0));
        TextView tag = label("Clarity beyond the noise", 13, Fx.GOLD2, false);
        tag.setGravity(Gravity.CENTER);
        tag.setAlpha(0.85f);
        col.addView(tag, lp(0, 2, 0, 0));

        OrbView orb = new OrbView(this);
        orb.setOnClickListener(v -> go(ListenActivity.class));
        col.addView(orb, new LinearLayout.LayoutParams(Fx.dp(this, 250), Fx.dp(this, 230)));

        TextView hello = label(ChatLogic.greeting(Calendar.getInstance().get(Calendar.HOUR_OF_DAY)) + "!", 22, Fx.TEXT, true);
        hello.setGravity(Gravity.CENTER);
        col.addView(hello, lp(0, 0, 0, 0));
        TextView sub = label("Men FURQON. Sizga qanday yordam bera olaman?", 15, Fx.MUTED, false);
        sub.setGravity(Gravity.CENTER);
        col.addView(sub, lp(0, 4, 0, 0));
        planLine = label("", 13, Fx.GOLD, false);
        planLine.setGravity(Gravity.CENTER);
        planLine.setVisibility(View.GONE);
        col.addView(planLine, lp(0, 6, 0, 0));

        // «Hi FURQON deb ayting…»
        LinearLayout pill = new LinearLayout(this);
        pill.setOrientation(LinearLayout.HORIZONTAL);
        pill.setGravity(Gravity.CENTER_VERTICAL);
        pill.setBackground(Fx.outline(this, 0x4D0F1F5C, Fx.GOLD, 34, 1.5f));
        pill.setPadding(Fx.dp(this, 22), Fx.dp(this, 12), Fx.dp(this, 22), Fx.dp(this, 12));
        pill.addView(new IconView(this, "mic", Fx.GOLD), new LinearLayout.LayoutParams(Fx.dp(this, 34), Fx.dp(this, 34)));
        LinearLayout txt = new LinearLayout(this);
        txt.setOrientation(LinearLayout.VERTICAL);
        txt.setPadding(Fx.dp(this, 14), 0, 0, 0);
        txt.addView(label("Hi FURQON", 17, Fx.TEXT, true));
        txt.addView(label("deb ayting…", 13, Fx.MUTED, false));
        pill.addView(txt);
        pill.setOnClickListener(v -> go(ListenActivity.class));
        LinearLayout.LayoutParams pl = lp(8, 12, 8, 0);
        col.addView(pill, pl);
        wakeLine = label("", 11, Fx.MUTED, false);
        wakeLine.setGravity(Gravity.CENTER);
        col.addView(wakeLine, lp(0, 4, 0, 10));

        // 3x2 tugmalar
        String[][] tiles = {{"chat", "Chat"}, {"calendar", "Reja"}, {"book", "Lug'at"}, {"brain", "Xotira"}, {"apps", "Ilovalar"}, {"phone", "Telefon"}};
        for (int r = 0; r < 2; r++) {
            LinearLayout row = new LinearLayout(this);
            row.setOrientation(LinearLayout.HORIZONTAL);
            for (int c = 0; c < 3; c++) {
                final int idx = r * 3 + c;
                LinearLayout t = new LinearLayout(this);
                t.setOrientation(LinearLayout.VERTICAL);
                t.setGravity(Gravity.CENTER);
                t.setBackground(Fx.glass(this, 18, Fx.EDGE));
                t.setPadding(0, Fx.dp(this, 14), 0, Fx.dp(this, 12));
                t.addView(new IconView(this, tiles[idx][0], idx % 2 == 0 ? Fx.CYAN : Fx.GOLD), new LinearLayout.LayoutParams(Fx.dp(this, 40), Fx.dp(this, 40)));
                TextView tl = label(tiles[idx][1], 13, Fx.TEXT, false);
                tl.setGravity(Gravity.CENTER);
                t.addView(tl);
                t.setOnClickListener(v -> openTile(idx));
                LinearLayout.LayoutParams tp = new LinearLayout.LayoutParams(0, -2, 1f);
                tp.setMargins(Fx.dp(this, 5), Fx.dp(this, 5), Fx.dp(this, 5), Fx.dp(this, 5));
                row.addView(t, tp);
                reveal(t, idx);
            }
            col.addView(row, lp(0, 0, 0, 0));
        }
        body.addView(scroller(col), new LinearLayout.LayoutParams(-1, 0, 1f));
    }

    private void openTile(int i) {
        switch (i) {
            case 0: go(ChatActivity.class); break;
            case 1: go(PlanActivity.class); break;
            case 2: startActivity(new Intent(this, BrainActivity.class).putExtra("tab", 2)); break;
            case 3: go(BrainActivity.class); break;
            case 4: go(AppsActivity.class); break;
            default: go(MainActivity.class);       // telefonni boshqarish va ulash
        }
    }

    private void load() {
        new Thread(() -> {
            Api.Result home = Api.get(prefs, "/api/v1/home");
            ui.post(() -> {
                if (isFinishing()) return;
                boolean ready = home.ok() && home.json.optBoolean("ai_ready");
                badge.setText(home.ok() ? (ready ? "● AI: Online" : "● AI kaliti yo'q") : "● Server bilan aloqa yo'q");
                badge.setTextColor(home.ok() && ready ? Fx.OK : Fx.WARN);
                String s = "";
                JSONObject plan = home.ok() ? home.json.optJSONObject("plan") : null;
                if (plan != null && plan.optInt("total") > 0) {
                    s = "Bugungi reja: " + plan.optInt("done") + "/" + plan.optInt("total");
                    JSONObject nx = plan.optJSONObject("next");
                    if (nx != null) s += "  ·  " + (nx.optBoolean("running") ? "hozir: " : "keyingi: ") + nx.optString("name") + " " + nx.optString("time");
                }
                planLine.setText(s);
                planLine.setVisibility(s.isEmpty() ? View.GONE : View.VISIBLE);
                wakeLine.setText(wakePref() ? "«Hi FURQON» deb chaqiring: ekran ochiq paytda tinglayapman" : "");
            });
        }, "home").start();
    }

    @Override
    protected void onResume() {
        super.onResume();
        ui.post(refresh);
    }

    @Override
    protected void onPause() {
        super.onPause();
        ui.removeCallbacks(refresh);
    }
}
