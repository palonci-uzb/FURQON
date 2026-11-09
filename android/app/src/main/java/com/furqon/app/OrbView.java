package com.furqon.app;

import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.graphics.RadialGradient;
import android.graphics.RectF;
import android.graphics.Shader;
import android.graphics.SweepGradient;
import android.graphics.Typeface;
import android.os.SystemClock;
import android.view.View;

/** Markaziy nurli shar «نور»: holatga qarab nafas oladi (kutish), ovozga javob beradi (tinglash/gapirish), tez aylanadi (o'ylash). */
final class OrbView extends View {
    static final int IDLE = 0, LISTENING = 1, THINKING = 2, SPEAKING = 3;

    private final Paint p = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint text = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final RectF oval = new RectF();
    private int state = IDLE;
    private float amp = 0f, ampTarget = 0f, phase = 0f;
    private long last = SystemClock.uptimeMillis();

    OrbView(Context c) {
        super(c);
        text.setTypeface(Typeface.DEFAULT_BOLD);
        text.setTextAlign(Paint.Align.CENTER);
    }

    void setState(int s) { state = s; }

    /** 0..1 (mikrofon yoki TTS «nafasi»). */
    void setAmplitude(float a) { ampTarget = a < 0f ? 0f : (a > 1f ? 1f : a); }

    @Override
    protected void onDraw(Canvas c) {
        long now = SystemClock.uptimeMillis();
        float dt = Math.min(0.1f, (now - last) / 1000f);
        last = now;
        float speed = state == THINKING ? 2.4f : (state == IDLE ? 0.5f : 1.1f);
        phase += dt * speed;
        amp += (ampTarget - amp) * Math.min(1f, dt * 10f);
        if (state == IDLE || state == THINKING) ampTarget = 0f;

        float w = getWidth(), h = getHeight();
        float cx = w / 2f, cy = h / 2f, base = Math.min(w, h) * 0.5f;
        float breathe = 1f + 0.025f * (float) Math.sin(phase * 2f) + amp * 0.14f;
        float r = base * 0.58f * breathe;

        // tashqi nur
        p.setShader(new RadialGradient(cx, cy, base * 1.05f, new int[]{0x55F2B84B, 0x2238A0FF, 0x00000000},
            new float[]{0.35f, 0.65f, 1f}, Shader.TileMode.CLAMP));
        c.drawCircle(cx, cy, base * 1.05f, p);
        // yadro
        p.setShader(new RadialGradient(cx, cy - r * 0.2f, r, new int[]{0xFF4FA8FF, 0xFF16307A, 0xFF060B26},
            new float[]{0f, 0.55f, 1f}, Shader.TileMode.CLAMP));
        c.drawCircle(cx, cy, r, p);
        // aylanuvchi energiya halqasi
        p.setShader(new SweepGradient(cx, cy, new int[]{0x00F2B84B, 0xFFF2B84B, 0xFF6FB7FF, 0x00F2B84B},
            new float[]{0f, 0.35f, 0.7f, 1f}));
        p.setStyle(Paint.Style.STROKE);
        p.setStrokeWidth(Math.max(2f, r * 0.05f));
        c.save();
        c.rotate(phase * 60f, cx, cy);
        oval.set(cx - r, cy - r, cx + r, cy + r);
        c.drawOval(oval, p);
        c.restore();
        // orbitalar (oltin ellipslar)
        p.setShader(null);
        p.setColor(0xCCF2B84B);
        p.setStrokeWidth(Math.max(1.5f, r * 0.018f));
        for (int i = 0; i < 5; i++) {
            p.setColor(i % 2 == 0 ? 0xCCF2B84B : 0x996FB7FF);
            c.save();
            c.rotate(i * 36f + phase * (10f + 5f * i), cx, cy);
            oval.set(cx - r * 1.3f, cy - r * 0.42f * (1f + amp * 0.3f), cx + r * 1.3f, cy + r * 0.42f * (1f + amp * 0.3f));
            c.drawOval(oval, p);
            c.restore();
        }
        p.setStyle(Paint.Style.FILL);
        // «نور»
        text.setTextSize(r * 0.95f);
        text.setColor(0xFFF6D88A);
        text.setShadowLayer(r * 0.25f, 0, 0, 0xCCF2B84B);
        c.drawText("نور", cx, cy + r * 0.3f, text);
        postInvalidateOnAnimation();
    }
}
