package com.furqon.app;

import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.os.SystemClock;
import android.view.View;

/** «Javob yozilyapti» animatsiyasi: uchta nuqta ketma-ket yonadi. */
final class TypingView extends View {
    private final Paint p = new Paint(Paint.ANTI_ALIAS_FLAG);

    TypingView(Context c) {
        super(c);
    }

    @Override
    protected void onMeasure(int w, int h) {
        setMeasuredDimension(Fx.dp(getContext(), 44), Fx.dp(getContext(), 20));
    }

    @Override
    protected void onDraw(Canvas c) {
        float t = SystemClock.uptimeMillis() / 400f, r = Fx.dp(getContext(), 3.5f);
        for (int i = 0; i < 3; i++) {
            float k = 0.35f + 0.65f * Math.max(0f, (float) Math.sin(t - i * 0.9f));
            p.setColor(((int) (255 * k) << 24) | 0xF2B84B);
            c.drawCircle(getWidth() * (0.2f + 0.3f * i), getHeight() / 2f - k * r * 0.6f, r, p);
        }
        postInvalidateOnAnimation();
    }
}
