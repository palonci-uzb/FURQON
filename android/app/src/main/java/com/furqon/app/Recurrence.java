package com.furqon.app;

import java.time.DayOfWeek;
import java.time.Instant;
import java.time.LocalDate;
import java.time.YearMonth;
import java.time.ZoneId;
import java.time.ZonedDateTime;
import java.util.HashSet;
import java.util.Set;

/** Takrorlanish qoidalari. Serverdagi furqon/timeparse.py dagi next_due bilan bir xil natija berishi kerak. */
final class Recurrence {
    static final int KEEP = 0;
    static final int FIRE_NOW = 1;
    static final int ADVANCE = 2;
    static final int DROP = 3;

    private Recurrence() {}

    /** after dan KEYINGI (qat'iy) takrorlanish vaqti, millisekund. Takrorlanmasa -1. */
    static long nextAfter(long afterMs, String repeat, int hh, int mm, ZoneId zone) {
        if (repeat == null || repeat.isEmpty()) return -1;
        ZonedDateTime after = Instant.ofEpochMilli(afterMs).atZone(zone);

        if (repeat.equals("monthly")) {
            int y = after.getYear();
            int m = after.getMonthValue();
            int d = after.getDayOfMonth();
            for (int i = 0; i < 14; i++) {
                int len = YearMonth.of(y, m).lengthOfMonth();
                ZonedDateTime cand = LocalDate.of(y, m, Math.min(d, len)).atTime(hh, mm).atZone(zone);
                if (cand.isAfter(after)) return cand.toInstant().toEpochMilli();
                m++;
                if (m == 13) { m = 1; y++; }
            }
            return -1;
        }

        Set<Integer> days = new HashSet<>();
        if (repeat.equals("daily")) {
            for (int i = 0; i < 7; i++) days.add(i);
        } else if (repeat.equals("weekdays")) {
            for (int i = 0; i < 5; i++) days.add(i);
        } else if (repeat.startsWith("weekly:")) {
            for (String s : repeat.substring(7).split(",")) {
                s = s.trim();
                if (!s.isEmpty()) days.add(Integer.parseInt(s));
            }
        } else {
            return -1;
        }
        if (days.isEmpty()) return -1;
        LocalDate base = after.toLocalDate();
        for (int add = 0; add < 9; add++) {
            LocalDate d = base.plusDays(add);
            ZonedDateTime cand = d.atTime(hh, mm).atZone(zone);
            DayOfWeek dow = cand.getDayOfWeek();
            if (cand.isAfter(after) && days.contains(dow.getValue() - 1)) return cand.toInstant().toEpochMilli();
        }
        return -1;
    }

    /** Elementning keyingi vaqti (afterMs dan keyin). Takrorlanmasa -1. */
    static long nextFor(ScheduleItem it, long afterMs, ZoneId zone) {
        return nextAfter(afterMs, it.repeat, it.hour, it.minute, zone);
    }

    /** Telefon o'chiq yoki ilova to'xtatilgan bo'lsa, o'tib ketgan elementni nima qilish. */
    static int classify(ScheduleItem it, long nowMs) {
        if (it.triggerMs > nowMs) return KEEP;
        long late = nowMs - it.triggerMs;
        long grace = it.isAlarm() ? 10 * 60_000L : 60 * 60_000L;
        if (late <= grace) return FIRE_NOW;
        return it.repeat.isEmpty() ? DROP : ADVANCE;
    }
}
