package com.furqon.app;

import java.net.URLEncoder;
import java.nio.charset.StandardCharsets;
import java.util.Arrays;
import java.util.HashSet;
import java.util.Locale;
import java.util.Set;
import java.util.regex.Pattern;

/**
 * Masofaviy boshqaruv qoidalari (Android'ga bog'liq emas, JDK bilan sinaladi).
 * Server (furqon/control/actions.py) tekshirgan buyruq telefonda YANA BIR BOR shu yerda tekshiriladi:
 * telefon serverga ko'r-ko'rona ishonmaydi. Ro'yxatda bo'lmagan amal hech qachon bajarilmaydi.
 */
final class ControlLogic {
    static final Set<String> ACTIONS = new HashSet<>(Arrays.asList(
        "open_app", "open_url", "open_maps", "show_message", "status", "screenshot", "home", "back",
        "ui_snapshot", "ui_click", "ui_type", "ui_scroll", "ui_tap", "ui_swipe", "volume", "flashlight", "battery"));
    /** Faqat ishonch oynasi ochiq bo'lganda bajariladi. */
    static final Set<String> UI_ACTIONS = new HashSet<>(Arrays.asList("ui_snapshot", "ui_click", "ui_type", "ui_scroll", "ui_tap", "ui_swipe", "volume", "flashlight", "battery"));
    private static final Pattern APP = Pattern.compile("^[\\p{L}\\p{N}_ .'\\-]{1,40}$");
    static final long TTL_MS = 120_000L;

    private ControlLogic() {}

    static boolean isUi(String a) {
        return a != null && UI_ACTIONS.contains(a);
    }

    static boolean knownAction(String a) {
        return a != null && ACTIONS.contains(a);
    }

    private static String clip(String s, int n) {
        String t = s == null ? "" : s.trim().replaceAll("\\s+", " ");
        return t.length() > n ? t.substring(0, n) : t;
    }

    /** null = yaroqli, aks holda sabab. */
    static String checkApp(String app) {
        String a = clip(app, 200);
        if (a.isEmpty() || a.length() > 40 || !APP.matcher(a).matches()) return "ilova nomi noto'g'ri";
        return null;
    }

    static String checkUrl(String url) {
        String u = url == null ? "" : url.trim();
        if (u.isEmpty() || u.length() > 300) return "havola uzunligi noto'g'ri";
        for (int i = 0; i < u.length(); i++) {
            char ch = u.charAt(i);
            if (Character.isWhitespace(ch) || Character.isISOControl(ch)) return "havolada bo'shliq/boshqaruv belgisi";
        }
        if (!u.toLowerCase(Locale.ROOT).startsWith("https://")) return "faqat https://";
        String rest = u.substring(8);
        int end = rest.length();
        for (char stop : new char[] {'/', '?', '#'}) {
            int i = rest.indexOf(stop);
            if (i >= 0 && i < end) end = i;
        }
        String authority = rest.substring(0, end);
        if (authority.indexOf('@') >= 0) return "havolada login/parol bo'lmasin";
        String host = authority;
        int colon = host.lastIndexOf(':');
        if (colon >= 0) host = host.substring(0, colon);
        if (host.isEmpty() || host.indexOf('.') < 0) return "manzil noto'g'ri";
        return null;
    }

    static String checkMaps(String query, String lat, String lng) {
        boolean hasCoord = (lat != null && !lat.isEmpty()) || (lng != null && !lng.isEmpty());
        if (hasCoord) {
            try {
                double a = Double.parseDouble(lat == null ? "" : lat.trim());
                double b = Double.parseDouble(lng == null ? "" : lng.trim());
                if (Double.isNaN(a) || Double.isNaN(b) || a < -90 || a > 90 || b < -180 || b > 180) return "koordinata diapazondan tashqarida";
            } catch (NumberFormatException e) {
                return "koordinata noto'g'ri";
            }
            return null;
        }
        return clip(query, 100).isEmpty() ? "manzil yoki koordinata kerak" : null;
    }

    static String checkText(String t) {
        return clip(t, 200).isEmpty() ? "matn bo'sh" : null;
    }

    /** Xarita URI'si (geo:). Koordinata bo'lsa o'sha, bo'lmasa qidiruv so'rovi. */
    static String mapsUri(String query, String lat, String lng) {
        boolean hasCoord = lat != null && !lat.isEmpty() && lng != null && !lng.isEmpty();
        if (hasCoord) {
            String ll = lat.trim() + "," + lng.trim();
            String q = clip(query, 100);
            return "geo:" + ll + "?q=" + ll + (q.isEmpty() ? "" : "(" + enc(q) + ")");
        }
        return "geo:0,0?q=" + enc(clip(query, 100));
    }

    private static String enc(String s) {
        return URLEncoder.encode(s, StandardCharsets.UTF_8).replace("+", "%20");
    }

    static boolean expired(long expiresMs, long nowMs) {
        return expiresMs > 0 && nowMs > expiresMs;
    }

    /** Ekran rasmini yuborishdan oldin kichraytirish: eng uzun tomoni maxDim dan oshmasin. {w, h}. */
    static int[] shotSize(int w, int h, int maxDim) {
        if (w <= 0 || h <= 0) return new int[] {1, 1};
        int longest = Math.max(w, h);
        if (longest <= maxDim) return new int[] {w, h};
        double k = (double) maxDim / longest;
        return new int[] {Math.max(1, (int) Math.round(w * k)), Math.max(1, (int) Math.round(h * k))};
    }

    /** Qator uzilishlarini saqlaydi (ekran ro'yxati uchun). */
    static String clipRaw(String s, int n) {
        String t = s == null ? "" : s;
        return t.length() > n ? t.substring(0, n) : t;
    }

    static String clipText(String s, int n) {
        return clip(s, n);
    }
}
