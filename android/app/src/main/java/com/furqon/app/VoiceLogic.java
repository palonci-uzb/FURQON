package com.furqon.app;

import java.util.List;
import java.util.Locale;

/**
 * Ovozli buyruqning Android'ga bog'liq bo'lmagan mantig'i (JDK bilan sinaladi):
 * gap boshlanishi va tugashini aniqlash (VAD), WAV tayyorlash, ilova nomini talaffuzga yaqin topish.
 */
final class VoiceLogic {
    private VoiceLogic() {}

    static final int RATE = 16000;
    static final int FRAME = 320;                      // 20 ms
    static final int PREROLL_FRAMES = 15;              // gap boshlanishidan oldingi 300 ms ham yuboriladi

    static final int WAIT = 0, STARTED = 1, END = 2, NO_SPEECH = 3, TOO_LONG = 4;

    private static final int START_FRAMES = 4;         // 80 ms ketma-ket baland = gap boshlandi
    private static final int END_SILENCE_FRAMES = 55;  // 1,1 soniya jimlik = gap tugadi
    private static final int NO_SPEECH_FRAMES = 300;   // 6 soniya gapirilmasa to'xtaydi
    private static final int MAX_SPEECH_FRAMES = 750;  // 15 soniyadan uzun gap kesiladi
    private static final double MIN_THRESHOLD = 400.0;
    private static final double MAX_THRESHOLD = 2500.0;

    /** Bir kadr (20 ms) ning o'rtacha kuchi (RMS), 16 bitli PCM uchun. */
    static double rms(short[] f, int n) {
        if (n <= 0) return 0;
        double s = 0;
        for (int i = 0; i < n; i++) s += (double) f[i] * f[i];
        return Math.sqrt(s / n);
    }

    /** Ekrandagi shar uchun 0..1. */
    static float amp(double rms) {
        double v = Math.sqrt(rms / 6000.0);
        return (float) Math.max(0.0, Math.min(1.0, v));
    }

    /** Gap boshlanishi/tugashini aniqlaydi. Shovqin darajasiga o'zi moslashadi (xona jim bo'lmasa ham ishlaydi). */
    static final class Vad {
        private int frames = 0, loud = 0, quiet = 0, speechFrames = 0, startFrame = -1;
        private boolean started = false;
        private double floor = Double.MAX_VALUE;       // eng past (jim) daraja
        private double level = 0;
        private final double[] win = new double[5];

        double level() { return level; }
        boolean started() { return started; }
        /** Birinchi baland kadrning boshlanish joyi (namuna indeksi). */
        int startSample() { return Math.max(0, startFrame) * FRAME; }

        int accept(short[] f, int n) {
            level = rms(f, n);
            win[frames % win.length] = level;
            frames++;
            if (!started && frames >= win.length) {
                double avg = 0;
                for (double w : win) avg += w;
                floor = Math.min(floor, avg / win.length);
            }
            if (!started && floor == Double.MAX_VALUE) return WAIT;     // dastlabki 100 ms: shovqin darajasi hali noma'lum
            double thr = Math.min(MAX_THRESHOLD, Math.max(MIN_THRESHOLD, floor * 3.0));
            if (!started) {
                loud = level > thr ? loud + 1 : 0;
                if (loud >= START_FRAMES) {
                    started = true;
                    quiet = 0;
                    speechFrames = loud;
                    startFrame = frames - loud;
                    return STARTED;
                }
                return frames >= NO_SPEECH_FRAMES ? NO_SPEECH : WAIT;
            }
            speechFrames++;
            quiet = level > thr * 0.7 ? 0 : quiet + 1;
            if (quiet >= END_SILENCE_FRAMES) return END;
            if (speechFrames >= MAX_SPEECH_FRAMES) return TOO_LONG;
            return WAIT;
        }
    }

    /** 16 kHz, mono, 16 bit WAV. */
    static byte[] toWav(short[] pcm, int len, int rate) {
        int dataLen = len * 2;
        byte[] out = new byte[44 + dataLen];
        put(out, 0, "RIFF");
        le32(out, 4, 36 + dataLen);
        put(out, 8, "WAVE");
        put(out, 12, "fmt ");
        le32(out, 16, 16);
        le16(out, 20, 1);                 // PCM
        le16(out, 22, 1);                 // mono
        le32(out, 24, rate);
        le32(out, 28, rate * 2);
        le16(out, 32, 2);
        le16(out, 34, 16);
        put(out, 36, "data");
        le32(out, 40, dataLen);
        for (int i = 0; i < len; i++) {
            out[44 + 2 * i] = (byte) (pcm[i] & 0xff);
            out[45 + 2 * i] = (byte) ((pcm[i] >> 8) & 0xff);
        }
        return out;
    }

    private static void put(byte[] b, int at, String s) {
        for (int i = 0; i < s.length(); i++) b[at + i] = (byte) s.charAt(i);
    }

    private static void le16(byte[] b, int at, int v) {
        b[at] = (byte) (v & 0xff);
        b[at + 1] = (byte) ((v >> 8) & 0xff);
    }

    private static void le32(byte[] b, int at, int v) {
        le16(b, at, v & 0xffff);
        le16(b, at + 2, (v >> 16) & 0xffff);
    }

    // ------------------------------------------------------------ ilova nomini yaqin talaffuz bo'yicha topish
    static String norm(String s) {
        if (s == null) return "";
        StringBuilder sb = new StringBuilder();
        for (char ch : s.toLowerCase(Locale.ROOT).toCharArray()) {
            if (Character.isLetterOrDigit(ch)) sb.append(ch);
        }
        return sb.toString();
    }

    /** 0..1: 1 = bir xil. Harf almashishi, tushib qolishi yoki ortiqcha harf (Levenshtein) hisobga olinadi. */
    static double similarity(String a, String b) {
        String x = norm(a), y = norm(b);
        if (x.isEmpty() || y.isEmpty()) return 0;
        int[] prev = new int[y.length() + 1], cur = new int[y.length() + 1];
        for (int j = 0; j <= y.length(); j++) prev[j] = j;
        for (int i = 1; i <= x.length(); i++) {
            cur[0] = i;
            for (int j = 1; j <= y.length(); j++) {
                int cost = x.charAt(i - 1) == y.charAt(j - 1) ? 0 : 1;
                cur[j] = Math.min(Math.min(cur[j - 1] + 1, prev[j] + 1), prev[j - 1] + cost);
            }
            int[] t = prev; prev = cur; cur = t;
        }
        return 1.0 - (double) prev[y.length()] / Math.max(x.length(), y.length());
    }

    /**
     * So'rovga eng yaqin nomning indeksi, yo'q bo'lsa -1. Yetarlicha o'xshash bo'lishi (>= 0,72) va
     * ikkinchi eng yaqin nomdan sezilarli ustun bo'lishi kerak: noto'g'ri ilovani ochib yubormaslik uchun.
     */
    static int bestMatch(String query, List<String> labels) {
        int best = -1;
        double top = 0, second = 0;
        for (int i = 0; i < labels.size(); i++) {
            double s = similarity(query, labels.get(i));
            if (s > top) { second = top; top = s; best = i; }
            else if (s > second) second = s;
        }
        if (best < 0 || top < 0.72) return -1;
        if (top < 1.0 && top - second < 0.05) return -1;
        return best;
    }
}
