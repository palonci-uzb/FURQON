package com.furqon.app;

import java.util.Arrays;
import java.util.List;
import java.util.Random;

/** VoiceLogic (gap boshlanishi/tugashi, WAV, ilova nomini topish) sinovi. */
public class VoiceLogicTest {
    static int fails = 0;

    static void check(String name, boolean cond) {
        if (!cond) { fails++; System.out.println("  XATO   " + name); }
    }

    static short[] frame(int amp, Random r) {
        short[] f = new short[VoiceLogic.FRAME];
        for (int i = 0; i < f.length; i++) f[i] = (short) ((r.nextDouble() * 2 - 1) * amp * 1.7);   // RMS ~ amp
        return f;
    }

    /** noise: shovqin kadrlari soni; speech: gap kadrlari; keyin jimlik. */
    static int run(int lead, int noiseAmp, int speech, int speechAmp, int tail, int[] out) {
        VoiceLogic.Vad v = new VoiceLogic.Vad();
        Random r = new Random(1);
        int verdict = VoiceLogic.WAIT, frames = 0;
        for (int i = 0; i < lead + speech + tail; i++) {
            int a = i < lead ? noiseAmp : (i < lead + speech ? speechAmp : noiseAmp);
            int st = v.accept(frame(a, r), VoiceLogic.FRAME);
            frames++;
            if (st == VoiceLogic.END || st == VoiceLogic.NO_SPEECH || st == VoiceLogic.TOO_LONG) { verdict = st; break; }
        }
        out[0] = frames;
        out[1] = v.started() ? 1 : 0;
        out[2] = v.startSample() / VoiceLogic.FRAME;
        return verdict;
    }

    public static void main(String[] args) {
        int[] o = new int[3];

        // jim xona: 1 soniya jimlik, 1,5 soniya gap, jimlik -> END
        int v = run(50, 60, 75, 3000, 100, o);
        check("jim xonada gap tugashi topildi", v == VoiceLogic.END);
        check("gap boshlandi", o[1] == 1);
        check("gap boshlanishi to'g'ri joyda (+-2 kadr)", Math.abs(o[2] - 50) <= 2);
        check("tugash ~1,1 s jimlikdan keyin (50+75+55 kadr atrofida)", Math.abs(o[0] - (50 + 75 + 55)) <= 3);

        // shovqinli xona (RMS ~ 500): shovqin ham gap emas
        v = run(50, 500, 75, 4500, 100, o);
        check("shovqinli xonada ham gap topildi", v == VoiceLogic.END && o[1] == 1);
        check("shovqinli xonada boshlanish to'g'ri (+-3)", Math.abs(o[2] - 50) <= 3);

        // faqat shovqin: 6 soniyadan keyin NO_SPEECH
        v = run(400, 500, 0, 0, 0, o);
        check("faqat shovqin = gap yo'q", v == VoiceLogic.NO_SPEECH && o[1] == 0);

        // juda jim: gap yo'q
        v = run(400, 40, 0, 0, 0, o);
        check("jimlik = gap yo'q", v == VoiceLogic.NO_SPEECH);

        // qisqa tasodifiy shovqin (2 kadr) gap emas
        v = run(40, 60, 2, 4000, 400, o);
        check("2 kadrlik zarba gap emas", v == VoiceLogic.NO_SPEECH && o[1] == 0);

        // gap darhol boshlanadi (kalibrovka yo'q): boshidanoq gapirsa ham topiladi
        v = run(0, 60, 75, 3000, 100, o);
        check("darhol boshlangan gap topildi", v == VoiceLogic.END && o[1] == 1);

        // juda uzun gap kesiladi
        v = run(10, 60, 900, 3000, 10, o);
        check("uzun gap kesiladi", v == VoiceLogic.TOO_LONG);

        // gap ichidagi qisqa pauza (0,5 s) gapni tugatmaydi
        VoiceLogic.Vad vad = new VoiceLogic.Vad();
        Random r = new Random(2);
        int ends = 0;
        for (int i = 0; i < 30; i++) vad.accept(frame(60, r), VoiceLogic.FRAME);
        for (int i = 0; i < 30; i++) if (vad.accept(frame(3000, r), VoiceLogic.FRAME) == VoiceLogic.END) ends++;
        for (int i = 0; i < 25; i++) if (vad.accept(frame(60, r), VoiceLogic.FRAME) == VoiceLogic.END) ends++;
        for (int i = 0; i < 30; i++) if (vad.accept(frame(3000, r), VoiceLogic.FRAME) == VoiceLogic.END) ends++;
        check("qisqa pauza gapni tugatmadi", ends == 0 && vad.started());

        // RMS va amp
        short[] z = new short[VoiceLogic.FRAME];
        check("jimlik RMS = 0", VoiceLogic.rms(z, z.length) == 0);
        Arrays.fill(z, (short) 1000);
        check("RMS doimiy signalda = amplituda", Math.abs(VoiceLogic.rms(z, z.length) - 1000) < 1e-6);
        check("amp 0..1", VoiceLogic.amp(0) == 0f && VoiceLogic.amp(1e9) == 1f && VoiceLogic.amp(1500) > 0f);

        // WAV
        short[] pcm = {1, -2, 300, -32768, 32767};
        byte[] w = VoiceLogic.toWav(pcm, pcm.length, 16000);
        check("WAV uzunligi", w.length == 44 + 10);
        check("WAV sarlavhasi", new String(w, 0, 4).equals("RIFF") && new String(w, 8, 4).equals("WAVE")
            && new String(w, 12, 4).equals("fmt ") && new String(w, 36, 4).equals("data"));
        check("WAV RIFF o'lchami", (w[4] & 0xff) == 46 && w[5] == 0);
        check("WAV chastota 16000", (w[24] & 0xff) == 0x80 && (w[25] & 0xff) == 0x3e);
        check("WAV data o'lchami", (w[40] & 0xff) == 10);
        check("WAV namuna little-endian", w[44] == 1 && w[45] == 0 && w[46] == (byte) 0xfe && w[47] == (byte) 0xff);
        check("WAV -32768", w[50] == 0 && w[51] == (byte) 0x80);

        // ilova nomini topish
        List<String> apps = Arrays.asList("Telegram", "YouTube", "Instagram", "Google Maps", "Chrome", "Spotify", "Gmail", "WhatsApp", "Yo'lTop");
        check("aniq nom", VoiceLogic.bestMatch("telegram", apps) == 0);
        check("talaffuz xatosi teligram", VoiceLogic.bestMatch("teligram", apps) == 0);
        check("yutub", VoiceLogic.bestMatch("yutub", apps) == 1 || VoiceLogic.bestMatch("yutub", apps) == -1);
        check("instagrm", VoiceLogic.bestMatch("instagrm", apps) == 2);
        check("vatsap", VoiceLogic.bestMatch("vatsap", apps) == 7 || VoiceLogic.bestMatch("vatsap", apps) == -1);
        check("whatsap", VoiceLogic.bestMatch("whatsap", apps) == 7);
        check("apostrof va katta harf", VoiceLogic.bestMatch("YOLTOP", apps) == 8);
        check("alohida bo'shliq", VoiceLogic.bestMatch("google maps", apps) == 3 && VoiceLogic.bestMatch("googlemaps", apps) == 3);
        check("tasodifiy so'z topilmaydi", VoiceLogic.bestMatch("kalkulyator", apps) == -1);
        check("bo'sh so'rov", VoiceLogic.bestMatch("", apps) == -1);
        check("noaniq (ikki nomga teng) rad etiladi", VoiceLogic.bestMatch("gmai", Arrays.asList("Gmail", "Gmaim")) == -1);
        check("o'xshashlik 1.0 o'ziga", VoiceLogic.similarity("Chrome", "chrome") == 1.0);
        check("o'xshashlik 0 bo'sh", VoiceLogic.similarity("", "x") == 0.0);

        if (fails == 0) System.out.println("  OK     VoiceLogic");
        System.exit(fails == 0 ? 0 : 1);
    }
}
