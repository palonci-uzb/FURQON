package com.furqon.app;

import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.RectF;
import android.view.View;

/** Chiziqli ikonkalar (rasm fayli yo'q, kod bilan chiziladi): mockupdagi uslub. */
final class IconView extends View {
    private final Paint p = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Path path = new Path();
    private final RectF r = new RectF();
    private String key;
    private int color;

    IconView(Context c, String key, int color) {
        super(c);
        this.key = key;
        this.color = color;
        p.setStyle(Paint.Style.STROKE);
        p.setStrokeCap(Paint.Cap.ROUND);
        p.setStrokeJoin(Paint.Join.ROUND);
    }

    void set(String key, int color) { this.key = key; this.color = color; invalidate(); }

    @Override
    protected void onDraw(Canvas c) {
        float s = Math.min(getWidth(), getHeight());
        float o = s * 0.2f, w = s - 2 * o;              // 0.2 chekka
        p.setColor(color);
        p.setStrokeWidth(Math.max(2f, s * 0.075f));
        c.save();
        c.translate((getWidth() - s) / 2f + o, (getHeight() - s) / 2f + o);
        draw(c, w);
        c.restore();
    }

    private void draw(Canvas c, float w) {
        path.reset();
        switch (key) {
            case "home":
                path.moveTo(0, w * 0.48f); path.lineTo(w * 0.5f, 0); path.lineTo(w, w * 0.48f);
                path.moveTo(w * 0.14f, w * 0.4f); path.lineTo(w * 0.14f, w); path.lineTo(w * 0.86f, w); path.lineTo(w * 0.86f, w * 0.4f);
                path.moveTo(w * 0.4f, w); path.lineTo(w * 0.4f, w * 0.62f); path.lineTo(w * 0.6f, w * 0.62f); path.lineTo(w * 0.6f, w);
                c.drawPath(path, p); break;
            case "chat":
                r.set(0, 0, w, w * 0.78f); c.drawRoundRect(r, w * 0.2f, w * 0.2f, p);
                path.moveTo(w * 0.25f, w * 0.78f); path.lineTo(w * 0.2f, w); path.lineTo(w * 0.46f, w * 0.78f);
                c.drawPath(path, p); break;
            case "calendar":
                r.set(0, w * 0.12f, w, w); c.drawRoundRect(r, w * 0.14f, w * 0.14f, p);
                c.drawLine(0, w * 0.4f, w, w * 0.4f, p);
                c.drawLine(w * 0.3f, 0, w * 0.3f, w * 0.24f, p); c.drawLine(w * 0.7f, 0, w * 0.7f, w * 0.24f, p);
                break;
            case "book":
                path.moveTo(w * 0.5f, w * 0.18f); path.cubicTo(w * 0.35f, 0, w * 0.12f, 0, 0, w * 0.1f);
                path.lineTo(0, w * 0.9f); path.cubicTo(w * 0.12f, w * 0.8f, w * 0.35f, w * 0.8f, w * 0.5f, w);
                path.cubicTo(w * 0.65f, w * 0.8f, w * 0.88f, w * 0.8f, w, w * 0.9f);
                path.lineTo(w, w * 0.1f); path.cubicTo(w * 0.88f, 0, w * 0.65f, 0, w * 0.5f, w * 0.18f);
                path.moveTo(w * 0.5f, w * 0.18f); path.lineTo(w * 0.5f, w);
                c.drawPath(path, p); break;
            case "brain":
                c.drawCircle(w * 0.32f, w * 0.38f, w * 0.26f, p); c.drawCircle(w * 0.68f, w * 0.38f, w * 0.26f, p);
                c.drawCircle(w * 0.36f, w * 0.7f, w * 0.24f, p); c.drawCircle(w * 0.64f, w * 0.7f, w * 0.24f, p);
                c.drawLine(w * 0.5f, w * 0.15f, w * 0.5f, w, p); break;
            case "apps":
                for (int i = 0; i < 2; i++) for (int j = 0; j < 2; j++) {
                    r.set(i * w * 0.56f, j * w * 0.56f, i * w * 0.56f + w * 0.44f, j * w * 0.56f + w * 0.44f);
                    c.drawRoundRect(r, w * 0.1f, w * 0.1f, p);
                }
                break;
            case "gear":
                c.drawCircle(w * 0.5f, w * 0.5f, w * 0.2f, p);
                for (int i = 0; i < 8; i++) {
                    double a = Math.PI / 4 * i;
                    c.drawLine(w * 0.5f + (float) Math.cos(a) * w * 0.34f, w * 0.5f + (float) Math.sin(a) * w * 0.34f,
                        w * 0.5f + (float) Math.cos(a) * w * 0.5f, w * 0.5f + (float) Math.sin(a) * w * 0.5f, p);
                }
                c.drawCircle(w * 0.5f, w * 0.5f, w * 0.34f, p); break;
            case "search":
                c.drawCircle(w * 0.42f, w * 0.42f, w * 0.34f, p); c.drawLine(w * 0.68f, w * 0.68f, w, w, p); break;
            case "mic":
                r.set(w * 0.32f, 0, w * 0.68f, w * 0.6f); c.drawRoundRect(r, w * 0.18f, w * 0.18f, p);
                r.set(w * 0.12f, w * 0.2f, w * 0.88f, w * 0.8f); c.drawArc(r, 0, 180, false, p);
                c.drawLine(w * 0.5f, w * 0.8f, w * 0.5f, w, p); break;
            case "send":
                path.moveTo(0, w * 0.45f); path.lineTo(w, 0); path.lineTo(w * 0.62f, w); path.lineTo(w * 0.46f, w * 0.6f); path.close();
                c.drawPath(path, p); break;
            case "bolt":
                path.moveTo(w * 0.6f, 0); path.lineTo(w * 0.15f, w * 0.58f); path.lineTo(w * 0.5f, w * 0.58f); path.lineTo(w * 0.38f, w);
                path.lineTo(w * 0.85f, w * 0.38f); path.lineTo(w * 0.5f, w * 0.38f); path.close();
                c.drawPath(path, p); break;
            case "sound":
                path.moveTo(0, w * 0.36f); path.lineTo(w * 0.28f, w * 0.36f); path.lineTo(w * 0.55f, w * 0.12f); path.lineTo(w * 0.55f, w * 0.88f);
                path.lineTo(w * 0.28f, w * 0.64f); path.lineTo(0, w * 0.64f); path.close();
                c.drawPath(path, p);
                r.set(w * 0.5f, w * 0.25f, w * 0.95f, w * 0.75f); c.drawArc(r, -50, 100, false, p); break;
            case "bell":
                path.moveTo(w * 0.12f, w * 0.78f); path.lineTo(w * 0.88f, w * 0.78f);
                path.cubicTo(w * 0.7f, w * 0.66f, w * 0.78f, w * 0.1f, w * 0.5f, w * 0.1f);
                path.cubicTo(w * 0.22f, w * 0.1f, w * 0.3f, w * 0.66f, w * 0.12f, w * 0.78f);
                c.drawPath(path, p);
                r.set(w * 0.38f, w * 0.82f, w * 0.62f, w * 1.0f); c.drawArc(r, 0, 180, false, p); break;
            case "phone":
                path.moveTo(w * 0.2f, w * 0.05f); path.lineTo(w * 0.38f, w * 0.05f); path.lineTo(w * 0.46f, w * 0.3f);
                path.lineTo(w * 0.33f, w * 0.4f); path.cubicTo(w * 0.42f, w * 0.6f, w * 0.55f, w * 0.72f, w * 0.7f, w * 0.78f);
                path.lineTo(w * 0.8f, w * 0.65f); path.lineTo(w * 0.98f, w * 0.75f); path.lineTo(w * 0.98f, w * 0.9f);
                path.cubicTo(w * 0.5f, w * 1.0f, w * 0.0f, w * 0.5f, w * 0.2f, w * 0.05f);
                c.drawPath(path, p); break;
            case "star":
                for (int i = 0; i < 10; i++) {
                    double a2 = Math.PI / 5 * i - Math.PI / 2;
                    float rr = (i % 2 == 0 ? 0.5f : 0.22f) * w;
                    float x = w * 0.5f + (float) Math.cos(a2) * rr, y = w * 0.52f + (float) Math.sin(a2) * rr;
                    if (i == 0) path.moveTo(x, y); else path.lineTo(x, y);
                }
                path.close(); c.drawPath(path, p); break;
            case "user":
                c.drawCircle(w * 0.5f, w * 0.32f, w * 0.22f, p);
                r.set(w * 0.08f, w * 0.62f, w * 0.92f, w * 1.3f); c.drawArc(r, 180, 180, false, p); break;
            case "back":
                path.moveTo(w * 0.7f, 0); path.lineTo(w * 0.2f, w * 0.5f); path.lineTo(w * 0.7f, w);
                c.drawPath(path, p); break;
            case "close":
                c.drawLine(w * 0.1f, w * 0.1f, w * 0.9f, w * 0.9f, p); c.drawLine(w * 0.9f, w * 0.1f, w * 0.1f, w * 0.9f, p); break;
            case "plus":
                c.drawLine(w * 0.5f, w * 0.05f, w * 0.5f, w * 0.95f, p); c.drawLine(w * 0.05f, w * 0.5f, w * 0.95f, w * 0.5f, p); break;
            case "more":
                for (int i = 0; i < 3; i++) c.drawCircle(w * 0.5f, w * (0.15f + 0.35f * i), w * 0.06f, p);
                break;
            case "shield":
                path.moveTo(w * 0.5f, 0); path.lineTo(w * 0.92f, w * 0.18f); path.lineTo(w * 0.92f, w * 0.52f);
                path.cubicTo(w * 0.92f, w * 0.78f, w * 0.7f, w * 0.94f, w * 0.5f, w);
                path.cubicTo(w * 0.3f, w * 0.94f, w * 0.08f, w * 0.78f, w * 0.08f, w * 0.52f);
                path.lineTo(w * 0.08f, w * 0.18f); path.close(); c.drawPath(path, p); break;
            case "globe":
                c.drawCircle(w * 0.5f, w * 0.5f, w * 0.5f, p); c.drawLine(0, w * 0.5f, w, w * 0.5f, p);
                r.set(w * 0.2f, 0, w * 0.8f, w); c.drawOval(r, p); break;
            case "info":
                c.drawCircle(w * 0.5f, w * 0.5f, w * 0.5f, p); c.drawLine(w * 0.5f, w * 0.45f, w * 0.5f, w * 0.75f, p);
                c.drawCircle(w * 0.5f, w * 0.28f, w * 0.02f, p); break;
            case "check":
                path.moveTo(w * 0.1f, w * 0.55f); path.lineTo(w * 0.4f, w * 0.85f); path.lineTo(w * 0.92f, w * 0.15f);
                c.drawPath(path, p); break;
            case "ear":
                r.set(w * 0.15f, 0, w * 0.85f, w); c.drawArc(r, 120, 300, false, p);
                c.drawCircle(w * 0.5f, w * 0.55f, w * 0.12f, p); break;
            default:
                c.drawCircle(w * 0.5f, w * 0.5f, w * 0.4f, p);
        }
    }
}
