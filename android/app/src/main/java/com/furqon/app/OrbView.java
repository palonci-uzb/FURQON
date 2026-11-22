package com.furqon.app;

import android.content.Context;
import android.graphics.Canvas;
import android.graphics.LinearGradient;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.RadialGradient;
import android.graphics.RectF;
import android.graphics.Shader;
import android.graphics.SweepGradient;
import android.os.SystemClock;
import android.view.View;

/**
 * Markaziy nurli globus: oltin orbitalar, ichida ovoz to'lqini. Holat: kutish (nafas), tinglash/gapirish (ovozga javob),
 * o'ylash (tez aylanish). API: setState, setAmplitude.
 */
final class OrbView extends View {
    static final int IDLE = 0, LISTENING = 1, THINKING = 2, SPEAKING = 3;

    private final Paint p = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final RectF oval = new RectF();
    private final Path clip = new Path();
    private int state = IDLE;
    private float amp = 0f, ampTarget = 0f, phase = 0f;
    private long last = SystemClock.uptimeMillis();

    OrbView(Context c) {
        super(c);
    }

    void setState(int s) { state = s; }

    /** 0..1 (mikrofon yoki TTS «nafasi»). */
    void setAmplitude(float a) { ampTarget = a < 0f ? 0f : (a > 1f ? 1f : a); }

    @Override
    protected void onDraw(Canvas c) {
        long now = SystemClock.uptimeMillis();
        float dt = Math.min(0.1f, (now - last) / 1000f);
        last = now;
        float speed = state == THINKING ? 2.2f : (state == IDLE ? 0.45f : 1.0f);
        phase += dt * speed;
        amp += (ampTarget - amp) * Math.min(1f, dt * 10f);
        if (state == IDLE || state == THINKING) ampTarget = 0f;

        float w = getWidth(), h = getHeight();
        float cx = w / 2f, cy = h / 2f, base = Math.min(w, h) * 0.5f;
        float breathe = 1f + 0.02f * (float) Math.sin(phase * 2f) + amp * 0.08f;
        float r = base * 0.5f * breathe;

        // tashqi nur
        p.setShader(new RadialGradient(cx, cy, base, new int[]{0x66F2B84B, 0x332F7BFF, 0x00000000}, new float[]{0.4f, 0.7f, 1f}, Shader.TileMode.CLAMP));
        c.drawCircle(cx, cy, base, p);
        // globus
        p.setShader(new RadialGradient(cx - r * 0.3f, cy - r * 0.35f, r * 1.3f, new int[]{0xFF3C8DFF, 0xFF0F2C86, 0xFF040C30},
            new float[]{0f, 0.55f, 1f}, Shader.TileMode.CLAMP));
        c.drawCircle(cx, cy, r, p);
        // shahar chiroqlari (globus ichida, pastki o'ng tomonda)
        clip.reset();
        clip.addCircle(cx, cy, r, Path.Direction.CW);
        c.save();
        c.clipPath(clip);
        p.setShader(null);
        for (int i = 0; i < 40; i++) {
            float a = (i * 2.399f + 0.7f), d = ((i * 53) % 100) / 100f;
            float x = cx + (float) Math.cos(a) * r * (0.2f + 0.75f * d), y = cy + r * 0.15f + (float) Math.abs(Math.sin(a)) * r * 0.75f * d;
            p.setColor(((int) (60 + 120 * ((i * 7) % 10) / 10f) << 24) | 0xFFD97A);
            c.drawCircle(x, y, 1.2f + (i % 3) * 0.6f, p);
        }
        c.restore();
        // oltin chekka
        p.setShader(new SweepGradient(cx, cy, new int[]{0x00F2B84B, 0xFFFFE29A, 0xFFF2B84B, 0x00F2B84B}, new float[]{0f, 0.3f, 0.55f, 1f}));
        p.setStyle(Paint.Style.STROKE);
        p.setStrokeWidth(Math.max(2f, r * 0.045f));
        c.save();
        c.rotate(phase * 40f, cx, cy);
        oval.set(cx - r, cy - r, cx + r, cy + r);
        c.drawOval(oval, p);
        c.restore();
        // orbitalar
        p.setShader(null);
        p.setStrokeWidth(Math.max(1.2f, r * 0.016f));
        for (int i = 0; i < 4; i++) {
            p.setColor(i == 1 ? 0xAA5CB8FF : 0xCCF2B84B);
            c.save();
            c.rotate(-24f + i * 38f + phase * (6f + 3f * i), cx, cy);
            float k = 0.32f + 0.05f * i + amp * 0.12f;
            oval.set(cx - r * 1.55f, cy - r * k, cx + r * 1.55f, cy + r * k);
            c.drawOval(oval, p);
            c.restore();
        }
        // ichki ovoz to'lqini
        p.setStyle(Paint.Style.FILL);
        int n = 23;
        float bw = r * 0.07f, gap = r * 1.5f / n;
        for (int i = 0; i < n; i++) {
            float u = i / (float) (n - 1);
            float env = (float) Math.exp(-Math.pow((u - 0.5f) * 3.4f, 2));
            float wob = 0.6f + 0.4f * (float) Math.sin(phase * 5f + i * 0.8f);
            float hh = Math.max(bw, r * (0.1f + amp * 1.3f) * env * wob);
            p.setShader(new LinearGradient(0, cy - hh, 0, cy + hh, 0xFFFFE29A, 0xFFF2B84B, Shader.TileMode.CLAMP));
            float x = cx - r * 0.75f + i * gap;
            oval.set(x - bw / 2f, cy - hh, x + bw / 2f, cy + hh);
            c.drawRoundRect(oval, bw / 2f, bw / 2f, p);
        }
        p.setShader(null);
        postInvalidateOnAnimation();
    }
}
