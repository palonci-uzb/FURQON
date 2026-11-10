package com.furqon.app;

import android.content.Context;
import android.graphics.Color;
import android.graphics.drawable.GradientDrawable;

/** FURQON dizayn tizimi: to'q navy, kosmik ko'k, oltin aksent. */
final class Fx {
    static final int NAVY0 = Color.parseColor("#030816");
    static final int NAVY1 = Color.parseColor("#071240");
    static final int NAVY2 = Color.parseColor("#0B1F66");
    static final int BLUE = Color.parseColor("#2F7BFF");
    static final int CYAN = Color.parseColor("#5CB8FF");
    static final int GOLD = Color.parseColor("#F2B84B");
    static final int GOLD2 = Color.parseColor("#FFE29A");
    static final int TEXT = Color.parseColor("#EEF4FF");
    static final int MUTED = Color.parseColor("#9DB0DA");
    static final int OK = Color.parseColor("#5BE3A0");
    static final int WARN = Color.parseColor("#FFB84D");
    static final int BAD = Color.parseColor("#FF7A7A");
    static final int GLASS_TOP = Color.parseColor("#D9132466");
    static final int GLASS_BOT = Color.parseColor("#D90A1546");
    static final int EDGE = Color.parseColor("#663A7BFF");
    static final int EDGE_GOLD = Color.parseColor("#99F2B84B");

    private Fx() {}

    static int dp(Context c, float v) {
        return Math.round(v * c.getResources().getDisplayMetrics().density);
    }

    /** Shisha kartasi: vertikal gradient + ingichka chekka. */
    static GradientDrawable glass(Context c, float radiusDp, int edge) {
        GradientDrawable g = new GradientDrawable(GradientDrawable.Orientation.TOP_BOTTOM, new int[]{GLASS_TOP, GLASS_BOT});
        g.setCornerRadius(dp(c, radiusDp));
        g.setStroke(Math.max(1, dp(c, 1)), edge);
        return g;
    }

    static GradientDrawable fill(Context c, int color, float radiusDp) {
        GradientDrawable g = new GradientDrawable();
        g.setColor(color);
        g.setCornerRadius(dp(c, radiusDp));
        return g;
    }

    static GradientDrawable outline(Context c, int fill, int stroke, float radiusDp, float strokeDp) {
        GradientDrawable g = fill(c, fill, radiusDp);
        g.setStroke(Math.max(1, dp(c, strokeDp)), stroke);
        return g;
    }

    static GradientDrawable oval(int color) {
        GradientDrawable g = new GradientDrawable();
        g.setShape(GradientDrawable.OVAL);
        g.setColor(color);
        return g;
    }
}
