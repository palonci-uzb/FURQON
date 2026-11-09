package com.furqon.app;

import android.content.Context;
import android.graphics.Canvas;
import android.graphics.LinearGradient;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.RadialGradient;
import android.graphics.RectF;
import android.graphics.Shader;
import android.os.SystemClock;
import android.view.View;

import java.util.Random;

/** Tungi sahna: yulduzlar, oy, tog' qatlamlari, yoritilgan masjid va ko'ldagi aksi (hammasi kod bilan chizilgan). */
final class SkyView extends View {
    private static final int N_STARS = 110;
    private final Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final float[] sx = new float[N_STARS], sy = new float[N_STARS], sr = new float[N_STARS], sp = new float[N_STARS];
    private final Path far = new Path(), near = new Path(), mosque = new Path();
    private final RectF oval = new RectF();
    private Shader sky, glow, lake;
    private float horizon;

    SkyView(Context c) {
        super(c);
        Random rnd = new Random(7);
        for (int i = 0; i < N_STARS; i++) {
            sx[i] = rnd.nextFloat();
            sy[i] = rnd.nextFloat() * 0.62f;
            sr[i] = 0.5f + rnd.nextFloat() * 1.5f;
            sp[i] = rnd.nextFloat() * 6.28f;
        }
    }

    @Override
    protected void onSizeChanged(int w, int h, int ow, int oh) {
        horizon = h * 0.8f;
        sky = new LinearGradient(0, 0, 0, horizon, new int[]{0xFF02040C, 0xFF07103A, 0xFF171A52, 0xFF40265A},
            new float[]{0f, 0.45f, 0.8f, 1f}, Shader.TileMode.CLAMP);
        glow = new RadialGradient(w * 0.5f, horizon, w * 0.8f, new int[]{0x77F2B84B, 0x22F2B84B, 0x00F2B84B},
            new float[]{0f, 0.45f, 1f}, Shader.TileMode.CLAMP);
        lake = new LinearGradient(0, horizon, 0, h, new int[]{0xFF14183F, 0xFF080B22}, null, Shader.TileMode.CLAMP);
        ridge(far, w, h, 0.0f, 0.12f, 1.3f);
        ridge(near, w, h, 0.9f, 0.075f, 2.1f);
        buildMosque(w, h);
    }

    private void ridge(Path p, int w, int h, float seed, float amp, float freq) {
        p.reset();
        p.moveTo(0, horizon);
        for (int x = 0; x <= w; x += Math.max(8, w / 60)) {
            float u = x / (float) w;
            float y = horizon - h * amp * (0.45f + 0.3f * (float) Math.sin(u * 6.28f * freq + seed * 3) + 0.25f * (float) Math.sin(u * 17f + seed));
            p.lineTo(x, y);
        }
        p.lineTo(w, horizon);
        p.close();
    }

    private void buildMosque(int w, int h) {
        mosque.reset();
        float cx = w * 0.5f, b = horizon, u = Math.min(w, h) * 0.05f;   // asosiy o'lchov
        // asosiy bino
        mosque.addRect(cx - 5 * u, b - 3 * u, cx + 5 * u, b, Path.Direction.CW);
        // markaziy gumbaz
        oval.set(cx - 3.2f * u, b - 7 * u, cx + 3.2f * u, b - 0.8f * u);
        mosque.addArc(oval, 180, 180);
        mosque.addRect(cx - 3.2f * u, b - 3.8f * u, cx + 3.2f * u, b - 3 * u, Path.Direction.CW);
        // yon gumbazlar
        for (int s = -1; s <= 1; s += 2) {
            oval.set(cx + s * 4.6f * u - 1.4f * u, b - 4.9f * u, cx + s * 4.6f * u + 1.4f * u, b - 2.1f * u);
            mosque.addArc(oval, 180, 180);
            // minoralar
            float mx = cx + s * 7.2f * u;
            mosque.addRect(mx - 0.45f * u, b - 9 * u, mx + 0.45f * u, b, Path.Direction.CW);
            mosque.moveTo(mx - 0.7f * u, b - 9 * u);
            mosque.lineTo(mx, b - 11.2f * u);
            mosque.lineTo(mx + 0.7f * u, b - 9 * u);
            mosque.close();
        }
        // gumbaz uchi
        mosque.moveTo(cx - 0.12f * u, b - 7 * u);
        mosque.lineTo(cx, b - 8.6f * u);
        mosque.lineTo(cx + 0.12f * u, b - 7 * u);
        mosque.close();
    }

    @Override
    protected void onDraw(Canvas c) {
        float w = getWidth(), h = getHeight(), t = SystemClock.uptimeMillis() / 1000f;
        paint.setShader(sky);
        c.drawRect(0, 0, w, horizon, paint);
        paint.setShader(null);
        for (int i = 0; i < N_STARS; i++) {
            float tw = 0.5f + 0.5f * (float) Math.sin(t * 1.3f + sp[i]);
            paint.setColor(((int) (70 + 150 * tw) << 24) | 0xFFFFFF);
            c.drawCircle(sx[i] * w, sy[i] * h, sr[i], paint);
        }
        // oy
        float mx = w * 0.82f, my = h * 0.14f, mr = Math.min(w, h) * 0.05f;
        paint.setShader(new RadialGradient(mx, my, mr * 4f, new int[]{0x66FFF1C0, 0x00FFF1C0}, null, Shader.TileMode.CLAMP));
        c.drawCircle(mx, my, mr * 4f, paint);
        paint.setShader(null);
        paint.setColor(0xFFFFF1C9);
        c.drawCircle(mx, my, mr, paint);
        paint.setColor(0xFF0A1238);
        c.drawCircle(mx + mr * 0.5f, my - mr * 0.15f, mr * 0.88f, paint);
        // ufq nuri
        paint.setShader(glow);
        c.drawRect(0, horizon - h * 0.3f, w, horizon, paint);
        paint.setShader(null);
        // tog'lar
        paint.setColor(0xFF161B45);
        c.drawPath(far, paint);
        paint.setColor(0xFF0D1130);
        c.drawPath(near, paint);
        // ko'l
        paint.setShader(lake);
        c.drawRect(0, horizon, w, h, paint);
        paint.setShader(null);
        // masjid + aks
        paint.setColor(0xFF070A1E);
        c.drawPath(mosque, paint);
        c.save();
        c.scale(1f, -0.8f, 0, horizon);
        paint.setColor(0x33223C8C);
        c.drawPath(mosque, paint);
        c.restore();
        // yoritilgan derazalar
        float u = Math.min(w, h) * 0.05f, cx = w * 0.5f;
        paint.setColor(0xFFF2B84B);
        for (int k = -3; k <= 3; k++) if (k != 0) c.drawRect(cx + k * 1.3f * u - 0.25f * u, horizon - 2.4f * u, cx + k * 1.3f * u + 0.25f * u, horizon - 1.4f * u, paint);
        c.drawRect(cx - 0.3f * u, horizon - 5.4f * u, cx + 0.3f * u, horizon - 4.4f * u, paint);
        for (int s = -1; s <= 1; s += 2) {
            c.drawRect(cx + s * 7.2f * u - 0.18f * u, horizon - 7.6f * u, cx + s * 7.2f * u + 0.18f * u, horizon - 6.4f * u, paint);
        }
        // suvdagi yaltirash
        for (int i = 0; i < 9; i++) {
            float yy = horizon + (i + 1) * (h - horizon) / 10f;
            float ww = w * (0.05f + 0.02f * (float) Math.sin(t * 1.5f + i));
            paint.setColor(0x33F2B84B);
            c.drawRect(cx - ww, yy, cx + ww, yy + 1.5f, paint);
        }
        postInvalidateOnAnimation();
    }
}
