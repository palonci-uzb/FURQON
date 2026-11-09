package com.furqon.app;

import java.util.ArrayList;
import java.util.List;

/** Chat ekranining Android'ga bog'liq bo'lmagan mantig'i (JDK bilan sinaladi). */
final class ChatLogic {
    private ChatLogic() {}

    static final int TTS_CHUNK = 3000;   // TextToSpeech.getMaxSpeechInputLength() odatda 4000

    /** Ovozda o'qish uchun matnni tozalaydi: emoji, belgilar, havolalar, markdown va [[amal]] olib tashlanadi. */
    static String cleanForSpeech(String s) {
        if (s == null) return "";
        String t = s.replaceAll("\\[\\[[^\\]]*\\]\\]", " ")
            .replaceAll("https?://\\S+", " ")
            .replaceAll("[*_`#>|~]", "");
        StringBuilder sb = new StringBuilder();
        for (int i = 0; i < t.length(); ) {
            int cp = t.codePointAt(i);
            i += Character.charCount(cp);
            if (isSymbolOrEmoji(cp)) { sb.append(' '); continue; }
            sb.appendCodePoint(cp);
        }
        return sb.toString().replaceAll("[\\t ]+", " ").replaceAll("\\s*\\n\\s*", ". ").replaceAll("(\\.\\s*){2,}", ". ").trim();
    }

    private static boolean isSymbolOrEmoji(int cp) {
        if (cp >= 0x1F000 || (cp >= 0x2600 && cp <= 0x27BF) || (cp >= 0x2B00 && cp <= 0x2BFF) || cp == 0xFE0F || cp == 0x200D) return true;
        int type = Character.getType(cp);
        return type == Character.OTHER_SYMBOL || type == Character.MODIFIER_SYMBOL || type == Character.MATH_SYMBOL
            || type == Character.CURRENCY_SYMBOL && cp != '$';
    }

    /** Uzun matnni jumla chegarasida TTS limitiga mos bo'laklarga ajratadi. */
    static List<String> speechChunks(String text, int max) {
        List<String> out = new ArrayList<>();
        String rest = cleanForSpeech(text);
        while (rest.length() > max) {
            int cut = Math.max(rest.lastIndexOf(". ", max), Math.max(rest.lastIndexOf("? ", max), rest.lastIndexOf("! ", max)));
            if (cut < max / 3) cut = rest.lastIndexOf(' ', max);
            if (cut < 1) cut = max;
            out.add(rest.substring(0, cut + 1).trim());
            rest = rest.substring(cut + 1).trim();
        }
        if (!rest.isEmpty()) out.add(rest);
        return out;
    }

    /** Mikrofon shovqin darajasi (dB, taxminan -2..10) -> 0..1. */
    static float rmsToAmp(float rmsDb) {
        float v = (rmsDb + 2f) / 12f;
        return v < 0f ? 0f : (v > 1f ? 1f : v);
    }

    /** Salomlashish: kun vaqtiga qarab. */
    static String greeting(int hour) {
        if (hour < 5) return "Tun xayrli";
        if (hour < 11) return "Xayrli tong";
        if (hour < 17) return "Xayrli kun";
        if (hour < 22) return "Xayrli kech";
        return "Tun xayrli";
    }

    /** Server xatosi kodini foydalanuvchiga tushunarli matnga aylantiradi. */
    static String errorText(int code, String serverError) {
        if (code == 0) return "Serverga ulanib bo'lmadi. Render uyg'onayotgan bo'lishi mumkin: 30-60 soniyadan keyin qayta yozing.";
        if (code == 401) return "Bu telefon ulangan emas yoki uzilgan. Sozlamalardan qayta ulang.";
        if (code == 503) return "FURQON hali ishga tushmoqda, birozdan keyin urinib ko'ring.";
        if (code == 400) return "Xabar noto'g'ri (bo'sh yoki juda uzun).";
        return "Xato (" + code + (serverError == null || serverError.isEmpty() ? "" : ": " + serverError) + ").";
    }
}
