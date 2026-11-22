package com.furqon.app;

import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.graphics.RectF;
import android.os.SystemClock;
import android.view.View;

/** Ovoz to'lqini: chapda ko'k, o'ngda oltin. Amplituda berilsa unga qarab, bo'lmasa sekin «nafas» bilan harakatlanadi. */
final class WaveView extends View {
    private static final int BARS = 43;
    private final Paint p = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final RectF r = new RectF();
    private float amp = 0f, target = 0f, minLevel = 0.06f;

    WaveView(Context c) {
        super(c);
    }

    /** 0..1 */
    void setAmplitude(float a) { target = Math.max(0f, Math.min(1f, a)); }

    void setMinLevel(float m) { minLevel = m; }

    private static int mix(int a, int b, float t) {
        int ar = (a >> 16) & 255, ag = (a >> 8) & 255, ab = a & 255, br = (b >> 16) & 255, bg = (b >> 8) & 255, bb = b & 255;
        return 0xFF000000 | ((int) (ar + (br - ar) * t) << 16) | ((int) (ag + (bg - ag) * t) << 8) | (int) (ab + (bb - ab) * t);
    }

    @Override
    protected void onDraw(Canvas c) {
        float w = getWidth(), h = getHeight(), t = SystemClock.uptimeMillis() / 1000f;
        amp += (target - amp) * 0.18f;
        float slot = w / BARS, bw = slot * 0.5f;
        for (int i = 0; i < BARS; i++) {
            float u = i / (float) (BARS - 1);
            float env = (float) Math.exp(-Math.pow((u - 0.5f) * 3.2f, 2));
            float wob = 0.55f + 0.45f * (float) Math.sin(t * 6f + i * 0.9f) * (float) Math.cos(t * 3.1f + i * 0.37f);
            float v = Math.max(minLevel, (minLevel + amp) * env * wob);
            float bh = Math.max(bw, v * h);
            p.setColor(mix(Fx.BLUE, Fx.GOLD, u));
            r.set(i * slot + (slot - bw) / 2f, (h - bh) / 2f, i * slot + (slot + bw) / 2f, (h + bh) / 2f);
            c.drawRoundRect(r, bw / 2f, bw / 2f, p);
        }
        postInvalidateOnAnimation();
    }
}
