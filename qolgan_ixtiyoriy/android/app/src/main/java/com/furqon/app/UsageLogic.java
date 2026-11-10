package com.furqon.app;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * UsageStatsManager hodisalaridan ilova foydalanishini hisoblash (Android'ga bog'liq emas).
 * Hodisa turi: 1 = old planga chiqdi, 2 = orqaga ketdi. Vaqt: millisekund.
 */
final class UsageLogic {
    private UsageLogic() {}

    static final class Ev {
        final String pkg; final int type; final long t;
        Ev(String pkg, int type, long t) { this.pkg = pkg; this.type = type; this.t = t; }
    }

    static final class Stat {
        long ms; int opens; long last;
        int seconds() { return (int) (ms / 1000); }
    }

    /** events vaqt bo'yicha tartiblangan bo'lishi shart. dayStart..now oralig'ida; faqat watched paketlar. */
    static Map<String, Stat> compute(List<Ev> events, List<String> watched, long dayStart, long now) {
        Map<String, Stat> out = new LinkedHashMap<>();
        Map<String, Long> open = new LinkedHashMap<>();
        for (Ev e : events) {
            if (!watched.contains(e.pkg) || e.t < dayStart || e.t > now) continue;
            Stat s = out.get(e.pkg);
            if (s == null) { s = new Stat(); out.put(e.pkg, s); }
            if (e.type == 1) {
                if (!open.containsKey(e.pkg)) { open.put(e.pkg, e.t); s.opens++; }
            } else if (e.type == 2) {
                Long st = open.remove(e.pkg);
                long from = st != null ? st : dayStart;       // yarim tunda ochiq qolgan seans
                if (e.t > from) s.ms += e.t - from;
                s.last = Math.max(s.last, e.t);
            }
        }
        for (Map.Entry<String, Long> en : open.entrySet()) {   // hozir ochiq turgan ilova
            Stat s = out.get(en.getKey());
            if (now > en.getValue()) s.ms += now - en.getValue();
            s.last = now;
        }
        List<String> drop = new ArrayList<>();
        for (Map.Entry<String, Stat> en : out.entrySet()) if (en.getValue().ms == 0 && en.getValue().opens == 0) drop.add(en.getKey());
        for (String k : drop) out.remove(k);
        return out;
    }
}
