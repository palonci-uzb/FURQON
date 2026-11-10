package com.furqon.app;

import android.content.Context;
import android.graphics.Canvas;
import android.graphics.LinearGradient;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.Shader;
import android.view.View;

/** FURQON belgisi: oltin gumbaz-kamar ichida to'rt qirrali yulduz (kod bilan chizilgan). */
final class LogoView extends View {
    private final Paint p = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Path path = new Path();

    LogoView(Context c) {
        super(c);
        p.setStyle(Paint.Style.STROKE);
        p.setStrokeCap(Paint.Cap.ROUND);
        p.setStrokeJoin(Paint.Join.ROUND);
        setLayerType(LAYER_TYPE_SOFTWARE, null);          // yorug'lik (shadow) uchun
    }

    @Override
    protected void onDraw(Canvas c) {
        float s = Math.min(getWidth(), getHeight());
        float ox = (getWidth() - s) / 2f, oy = (getHeight() - s) / 2f;
        p.setShader(new LinearGradient(0, oy, 0, oy + s, Fx.GOLD2, Fx.GOLD, Shader.TileMode.CLAMP));
        p.setShadowLayer(s * 0.07f, 0, 0, 0xAAF2B84B);
        p.setStrokeWidth(Math.max(2f, s * 0.035f));
        // tashqi kamar
        path.reset();
        path.moveTo(ox + s * 0.10f, oy + s * 0.86f);
        path.cubicTo(ox + s * 0.10f, oy + s * 0.55f, ox + s * 0.40f, oy + s * 0.50f, ox + s * 0.50f, oy + s * 0.12f);
        path.cubicTo(ox + s * 0.60f, oy + s * 0.50f, ox + s * 0.90f, oy + s * 0.55f, ox + s * 0.90f, oy + s * 0.86f);
        c.drawPath(path, p);
        // ichki kamar
        p.setStrokeWidth(Math.max(1.5f, s * 0.022f));
        path.reset();
        path.moveTo(ox + s * 0.22f, oy + s * 0.86f);
        path.cubicTo(ox + s * 0.22f, oy + s * 0.64f, ox + s * 0.43f, oy + s * 0.58f, ox + s * 0.50f, oy + s * 0.30f);
        path.cubicTo(ox + s * 0.57f, oy + s * 0.58f, ox + s * 0.78f, oy + s * 0.64f, ox + s * 0.78f, oy + s * 0.86f);
        c.drawPath(path, p);
        // yulduz
        float cx = ox + s * 0.5f, cy = oy + s * 0.68f, R = s * 0.17f, r = s * 0.05f;
        path.reset();
        for (int i = 0; i < 8; i++) {
            double a = Math.PI / 4 * i - Math.PI / 2;
            float rr = i % 2 == 0 ? R : r;
            float x = cx + (float) Math.cos(a) * rr, y = cy + (float) Math.sin(a) * rr;
            if (i == 0) path.moveTo(x, y); else path.lineTo(x, y);
        }
        path.close();
        c.drawPath(path, p);
    }
}
