package com.furqon.app;

import android.content.Intent;
import android.view.View;
import android.widget.LinearLayout;
import android.widget.TextView;

import org.json.JSONArray;
import org.json.JSONObject;

/** Miya / Xotira: neyron grafi, saqlangan faktlar, lug'at, natijalar, xatolar (hammasi serverdagi haqiqiy ma'lumot). */
public class BrainActivity extends Screen {
    private static final String[] TABS = {"Xotira", "Faktlar", "Lug'at", "Natijalar", "Xatolar", "Takrorlash"};
    private static final String[] CMDS = {"/memory", "/facts", "/vocab", "/results", "/mistakes", null};

    private LinearLayout panel;
    private NeuronView neuron;
    private TextView stats;
    private int tab = 0;
    private int gen = 0;

    @Override int navIndex() { return 2; }

    @Override
    protected void onCreate(android.os.Bundle b) {
        tab = b != null ? b.getInt("tab", 0) : getIntent().getIntExtra("tab", 0);
        tab = Math.max(0, Math.min(TABS.length - 1, tab));
        super.onCreate(b);
    }

    @Override
    protected void onSaveInstanceState(android.os.Bundle o) {
        super.onSaveInstanceState(o);
        o.putInt("tab", tab);
    }

    @Override
    void build(LinearLayout body) {
        LinearLayout col = new LinearLayout(this);
        col.setOrientation(LinearLayout.VERTICAL);
        col.setPadding(Fx.dp(this, 16), Fx.dp(this, 4), Fx.dp(this, 16), Fx.dp(this, 12));
        col.addView(label("Miya", 24, Fx.TEXT, true), lp(0, 8, 0, 2));
        col.addView(label("FURQON sizni qanday eslab qolgani", 13, Fx.MUTED, false), lp(0, 0, 0, 10));

        LinearLayout g = glassCard();
        g.setPadding(0, 0, 0, Fx.dp(this, 8));
        neuron = new NeuronView(this);
        neuron.setCenter(0.5f, 0.5f);
        g.addView(neuron, new LinearLayout.LayoutParams(-1, Fx.dp(this, 210)));
        stats = label("Neyronlar yuklanmoqda…", 12, Fx.MUTED, false);
        stats.setPadding(Fx.dp(this, 16), 0, Fx.dp(this, 16), 0);
        g.addView(stats);
        col.addView(g, lp(0, 0, 0, 12));
        reveal(g, 0);

        col.addView(chipTabs(TABS, tab, i -> { tab = i; recreate(); }), lp(0, 0, 0, 10));
        panel = glassCard();
        col.addView(panel, lp(0, 0, 0, 8));
        reveal(panel, 1);
        body.addView(scroller(col), new LinearLayout.LayoutParams(-1, 0, 1f));

        loadGraph();
        loadTab();
    }

    private void loadGraph() {
        new Thread(() -> {
            Api.Result r = Api.get(prefs, "/api/v1/brain");
            ui.post(() -> {
                if (isFinishing()) return;
                if (!r.ok()) { stats.setText("Neyronlar yuklanmadi: " + ChatLogic.errorText(r.code, r.serverError())); return; }
                JSONArray n = r.json.optJSONArray("nodes"), l = r.json.optJSONArray("links");
                int cnt = n == null ? 0 : n.length();
                if (cnt == 0) { stats.setText("Hali neyron yo'q: FURQON siz bilan gaplashgan sari ular paydo bo'ladi."); return; }
                String[] labels = new String[cnt];
                float[] w = new float[cnt];
                for (int i = 0; i < cnt; i++) {
                    JSONObject o = n.optJSONObject(i);
                    labels[i] = o == null ? "" : o.optString("label");
                    w[i] = o == null ? 0.2f : (float) o.optDouble("w", 0.2);
                }
                int[][] e = new int[l == null ? 0 : l.length()][];
                for (int i = 0; i < e.length; i++) {
                    JSONObject o = l.optJSONObject(i);
                    e[i] = new int[]{o == null ? 0 : o.optInt("a"), o == null ? 0 : o.optInt("b")};
                }
                neuron.setGraph(labels, w, e);
                stats.setText(cnt + " ta kuchli neyron · " + e.length + " ta bog'lanish");
            });
        }, "brain").start();
    }

    private void loadTab() {
        panel.removeAllViews();
        if (CMDS[tab] == null) {
            panel.addView(label("Takrorlash", 17, Fx.GOLD, true));
            panel.addView(label("O'rganayotgan so'zlaringizni takrorlash savollari suhbatda beriladi.", 14, Fx.MUTED, false), lp(0, 4, 0, 10));
            panel.addView(goldButton("Takrorlashni boshlash", v ->
                startActivity(new Intent(this, ChatActivity.class).putExtra("text", "/review"))));
            return;
        }
        panel.addView(label(TABS[tab], 17, Fx.GOLD, true), lp(0, 0, 0, 6));
        TextView body = label("Yuklanmoqda…", 14, Fx.MUTED, false);
        panel.addView(body);
        final int my = ++gen;
        cmd(CMDS[tab], (ok, text) -> {
            if (my != gen) return;
            body.setText(text.isEmpty() ? "Hozircha ma'lumot yo'q." : text);
            body.setTextColor(ok ? Fx.TEXT : Fx.WARN);
            body.setTextIsSelectable(true);
            body.setLineSpacing(0f, 1.15f);
            body.setVisibility(View.VISIBLE);
        });
    }
}
