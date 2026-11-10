package com.furqon.app;

import java.util.Arrays;
import java.util.HashSet;
import java.util.Locale;
import java.util.Set;

/** «Hey Furqon» uyg'onish iborasini aniqlash (Android'ga bog'liq emas, JDK bilan sinaladi). */
final class WakeLogic {
    private WakeLogic() {}

    private static final Set<String> HEY = new HashSet<>(Arrays.asList(
        "hey", "hay", "hei", "hej", "xey", "xay", "hi", "ey", "ay", "eyy", "heyy", "he", "hello", "salom", "assalomu"));
    private static final Set<String> NAME = new HashSet<>(Arrays.asList(
        "furqon", "furqan", "furkan", "furgon", "furqonjon", "furqanjon", "forqon", "furkon", "furqon,", "furqona", "furqonni"));

    /**
     * Matn uyg'onish iborasi bilan boshlansa, iboradan keyingi qismni qaytaradi (bo'sh bo'lishi mumkin: faqat uyg'otdi).
     * Ibora yo'q bo'lsa null. Ibora matnning boshidan 4 ta so'z ichida bo'lishi kerak.
     */
    static String afterWake(String text) {
        if (text == null) return null;
        String[] w = text.toLowerCase(Locale.ROOT).replaceAll("[^\\p{L}\\p{N}' ’ʻʼ]+", " ").trim().split("\\s+");
        int limit = Math.min(w.length, 4);
        for (int i = 0; i < limit; i++) {
            if (NAME.contains(w[i])) {
                if (i > 0 && !HEY.contains(w[i - 1]) && i > 1) continue;     // "bugun men furqon bilan..." emas
                StringBuilder sb = new StringBuilder();
                for (int j = i + 1; j < w.length; j++) sb.append(sb.length() > 0 ? " " : "").append(w[j]);
                return sb.toString();
            }
        }
        return null;
    }
}
