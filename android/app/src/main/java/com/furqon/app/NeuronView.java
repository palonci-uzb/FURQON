package com.furqon.app;

import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.os.SystemClock;
import android.view.View;

import java.util.ArrayList;
import java.util.List;
import java.util.Locale;

/**
 * Asosiy ekrandagi «miya»: serverdagi haqiqiy neyronlar (eng kuchli 40 ta) shar atrofida suzib turadi.
 * Javob kelganda ishlatilgan neyronlar yonadi (oltin = savoldagi tushuncha, ko'k = unga bog'liq xotira).
 */
final class NeuronView extends View {
    private static final long GLOW_MS = 7000;

    private static final class Node {
        String label; float w, ax, ay, ph; long glowAt = 0; boolean related;
    }

    private final List<Node> nodes = new ArrayList<>();
    private final List<int[]> links = new ArrayList<>();
    private final Paint line = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint dot = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint txt = new Paint(Paint.ANTI_ALIAS_FLAG);
    private float cxFrac = 0.5f, cyFrac = 0.4f;

    NeuronView(Context c) {
        super(c);
        txt.setTextAlign(Paint.Align.CENTER);
        txt.setTextSize(getResources().getDisplayMetrics().scaledDensity * 11f);
        line.setStrokeWidth(getResources().getDisplayMetrics().density);
    }

    /** Orb markazi (ekran ulushi): neyronlar shu nuqta atrofida halqa bo'lib joylashadi. */
    void setCenter(float fx, float fy) { cxFrac = fx; cyFrac = fy; invalidate(); }

    void setGraph(String[] labels, float[] weights, int[][] edges) {
        nodes.clear();
        links.clear();
        for (int i = 0; i < labels.length; i++) {
            Node n = new Node();
            n.label = labels[i];
            n.w = weights[i];
            int h = Math.abs(labels[i].toLowerCase(Locale.ROOT).hashCode());
            double ang = (h % 3600) / 3600.0 * Math.PI * 2;
            float ring = 0.62f + ((h / 3600) % 100) / 100f * 0.38f;
            n.ax = (float) Math.cos(ang) * ring;
            n.ay = (float) Math.sin(ang) * ring;
            n.ph = (h % 628) / 100f;
            nodes.add(n);
        }
        for (int[] e : edges) if (e[0] < nodes.size() && e[1] < nodes.size()) links.add(e);
        invalidate();
    }

    /** active = savoldagi tushunchalar, related = ularga bog'liq neyronlar. */
    void activate(List<String> active, List<String> related) {
        long now = SystemClock.uptimeMillis();
        for (Node n : nodes) {
            if (active.contains(n.label)) { n.glowAt = now; n.related = false; }
            else if (related.contains(n.label)) { n.glowAt = now; n.related = true; }
        }
        invalidate();
    }

    boolean hasNodes() { return !nodes.isEmpty(); }

    private float px(Node n, float w, float t) {
        return w * cxFrac + n.ax * w * 0.46f + (float) Math.sin(t * 0.4f + n.ph) * w * 0.012f;
    }

    private float py(Node n, float h, float t) {
        return h * cyFrac + n.ay * h * 0.34f + (float) Math.cos(t * 0.35f + n.ph) * h * 0.012f;
    }

    @Override
    protected void onDraw(Canvas c) {
        if (nodes.isEmpty()) return;
        float w = getWidth(), h = getHeight(), t = SystemClock.uptimeMillis() / 1000f;
        long now = SystemClock.uptimeMillis();
        boolean animating = false;
        for (int[] e : links) {
            Node a = nodes.get(e[0]), b = nodes.get(e[1]);
            boolean lit = now - a.glowAt < GLOW_MS && now - b.glowAt < GLOW_MS;
            line.setColor(lit ? 0xAAF2B84B : 0x2275B7FF);
            c.drawLine(px(a, w, t), py(a, h, t), px(b, w, t), py(b, h, t), line);
        }
        for (Node n : nodes) {
            float x = px(n, w, t), y = py(n, h, t);
            float age = now - n.glowAt;
            float g = n.glowAt > 0 && age < GLOW_MS ? 1f - age / GLOW_MS : 0f;
            float r = (2.5f + n.w * 3.5f) * getResources().getDisplayMetrics().density;
            if (g > 0) {
                animating = true;
                int col = n.related ? 0x6FB7FF : 0xF2B84B;
                dot.setColor(((int) (70 * g) << 24) | col);
                c.drawCircle(x, y, r * (3f + 1.2f * (float) Math.sin(t * 5)), dot);
                dot.setColor(((int) (255 * Math.max(g, 0.35f)) << 24) | col);
                txt.setColor(((int) (255 * Math.max(g, 0.4f)) << 24) | 0xFFFFFF);
                c.drawText(n.label, x, y - r * 2.2f, txt);
            } else {
                dot.setColor(((int) (70 + 120 * n.w) << 24) | 0x9CC8FF);
            }
            c.drawCircle(x, y, r, dot);
        }
        postInvalidateOnAnimation();
    }
}
