package com.furqon.app;

import android.content.Context;
import android.graphics.Canvas;
import android.graphics.LinearGradient;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.RadialGradient;
import android.graphics.Shader;
import android.os.SystemClock;
import android.view.View;

import java.util.Random;

/** Hamma ekranning foni: navy gradient, ko'k yorug'lik oqimlari, yulduzlar va (ixtiyoriy) pastdagi sayyora nuri. */
final class BgView extends View {
    private static final int STARS = 70;
    private final Paint p = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Path path = new Path();
    private final float[] sx = new float[STARS], sy = new float[STARS], sr = new float[STARS], sp = new float[STARS];
    private final boolean horizon;
    private Shader sky, blob1, blob2, planet, rim;

    BgView(Context c, boolean horizon) {
        super(c);
        this.horizon = horizon;
        Random r = new Random(11);
        for (int i = 0; i < STARS; i++) {
            sx[i] = r.nextFloat();
            sy[i] = r.nextFloat() * 0.85f;
            sr[i] = 0.5f + r.nextFloat() * 1.3f;
            sp[i] = r.nextFloat() * 6.28f;
        }
    }

    @Override
    protected void onSizeChanged(int w, int h, int ow, int oh) {
        sky = new LinearGradient(0, 0, 0, h, new int[]{Fx.NAVY0, Fx.NAVY1, 0xFF08164F}, new float[]{0f, 0.6f, 1f}, Shader.TileMode.CLAMP);
        blob1 = new RadialGradient(w * 0.05f, h * 0.22f, w * 0.9f, new int[]{0x552F7BFF, 0x00000000}, null, Shader.TileMode.CLAMP);
        blob2 = new RadialGradient(w * 1.05f, h * 0.6f, w * 0.85f, new int[]{0x443A8BFF, 0x00000000}, null, Shader.TileMode.CLAMP);
        float pr = w * 1.1f;
        planet = new RadialGradient(w / 2f, h + pr * 0.62f, pr, new int[]{0xFF1B4FC9, 0xFF0A2A86, 0xFF040E3A},
            new float[]{0.7f, 0.9f, 1f}, Shader.TileMode.CLAMP);
        rim = new LinearGradient(w * 0.1f, 0, w * 0.9f, 0, new int[]{0x00F2B84B, 0xFFFFD97A, 0x00F2B84B}, null, Shader.TileMode.CLAMP);
    }

    @Override
    protected void onDraw(Canvas c) {
        float w = getWidth(), h = getHeight(), t = SystemClock.uptimeMillis() / 1000f;
        p.setShader(sky);
        c.drawRect(0, 0, w, h, p);
        p.setShader(blob1);
        c.drawRect(0, 0, w, h, p);
        p.setShader(blob2);
        c.drawRect(0, 0, w, h, p);
        p.setShader(null);
        // yorug'lik oqimlari
        p.setStyle(Paint.Style.STROKE);
        for (int i = 0; i < 3; i++) {
            float y0 = h * (0.18f + 0.22f * i), dy = (float) Math.sin(t * 0.25f + i) * h * 0.015f;
            path.reset();
            path.moveTo(-w * 0.1f, y0 + h * 0.12f + dy);
            path.cubicTo(w * 0.3f, y0 - h * 0.1f, w * 0.6f, y0 + h * 0.2f, w * 1.1f, y0 - h * 0.04f + dy);
            p.setStrokeWidth(Fx.dp(getContext(), 1.4f));
            p.setColor(i == 1 ? 0x44F2B84B : 0x445CB8FF);
            c.drawPath(path, p);
        }
        p.setStyle(Paint.Style.FILL);
        for (int i = 0; i < STARS; i++) {
            float tw = 0.5f + 0.5f * (float) Math.sin(t * 1.2f + sp[i]);
            p.setColor(((int) (50 + 150 * tw) << 24) | 0xFFFFFF);
            c.drawCircle(sx[i] * w, sy[i] * h, sr[i], p);
        }
        if (horizon) {
            float pr = w * 1.1f, cy = h + pr * 0.62f;
            p.setShader(planet);
            c.drawCircle(w / 2f, cy, pr, p);
            p.setShader(rim);
            p.setStyle(Paint.Style.STROKE);
            for (int k = 0; k < 4; k++) {
                p.setStrokeWidth(Fx.dp(getContext(), 1.5f + k * 3f));
                p.setAlpha(255 / (k + 1) / (k + 1));
                c.drawCircle(w / 2f, cy, pr + k, p);
            }
            p.setAlpha(255);
            p.setStyle(Paint.Style.FILL);
            p.setShader(null);
            p.setColor(0x99FFD97A);
            for (int i = 0; i < 26; i++) {                       // shahar chiroqlari
                float a = -1.5708f + (i - 13) * 0.05f + (i % 3) * 0.011f;
                float rr = pr - (i * 37 % 60);
                c.drawCircle(w / 2f + (float) Math.cos(a) * rr, cy + (float) Math.sin(a) * rr, 1.2f + (i % 3) * 0.5f, p);
            }
        }
        postInvalidateDelayed(50);
    }
}
