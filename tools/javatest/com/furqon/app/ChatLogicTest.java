package com.furqon.app;

import java.util.List;

/** ChatLogic (ovozda o'qish uchun tozalash, bo'laklash, xato matnlari) sinovi. */
public class ChatLogicTest {
    static int fails = 0;

    static void check(String name, boolean cond) {
        if (!cond) { fails++; System.out.println("  XATO   " + name); }
    }

    public static void main(String[] args) {
        String s = ChatLogic.cleanForSpeech("Brooo juda zo'r g'oya 😎🔥🔥 **qalin** https://x.com/a [[amal: /kun]] #tag");
        check("emoji olib tashlandi", !s.contains("😎") && !s.contains("🔥"));
        check("markdown/havola/amal yo'q", !s.contains("*") && !s.contains("http") && !s.contains("[[") && !s.contains("#"));
        check("matn saqlandi", s.contains("juda zo'r g'oya") && s.contains("qalin"));
        check("apostrof saqlandi", s.contains("zo'r"));
        check("null", ChatLogic.cleanForSpeech(null).isEmpty());
        check("qator -> jumla", ChatLogic.cleanForSpeech("Birinchi\nIkkinchi").equals("Birinchi. Ikkinchi"));

        StringBuilder sb = new StringBuilder();
        for (int i = 0; i < 300; i++) sb.append("Bu bir jumla. ");
        List<String> parts = ChatLogic.speechChunks(sb.toString(), 500);
        check("bo'laklar ko'p", parts.size() > 5);
        boolean allShort = true, endsOk = true;
        for (String p : parts) { if (p.length() > 500) allShort = false; if (!p.endsWith(".")) endsOk = false; }
        check("har bo'lak limitdan kichik", allShort);
        check("jumla chegarasida kesildi", endsOk);
        check("qisqa matn bitta bo'lak", ChatLogic.speechChunks("Salom", 500).size() == 1);
        check("bo'sh matn bo'laksiz", ChatLogic.speechChunks("   ", 500).isEmpty());
        StringBuilder nospace = new StringBuilder();
        for (int i = 0; i < 1200; i++) nospace.append('a');
        check("probelsiz matn ham bo'linadi", ChatLogic.speechChunks(nospace.toString(), 500).size() >= 3);

        check("rms past", ChatLogic.rmsToAmp(-10f) == 0f);
        check("rms baland", ChatLogic.rmsToAmp(30f) == 1f);
        check("rms o'rta", Math.abs(ChatLogic.rmsToAmp(4f) - 0.5f) < 1e-6);

        check("tong", ChatLogic.greeting(7).equals("Xayrli tong"));
        check("kun", ChatLogic.greeting(13).equals("Xayrli kun"));
        check("kech", ChatLogic.greeting(19).equals("Xayrli kech"));
        check("tun", ChatLogic.greeting(2).equals("Tun xayrli") && ChatLogic.greeting(23).equals("Tun xayrli"));

        check("tarmoq xatosi", ChatLogic.errorText(0, "").contains("Render"));
        check("401", ChatLogic.errorText(401, "unauthorized").contains("ulangan emas"));
        check("503", ChatLogic.errorText(503, "").contains("ishga tushmoqda"));
        check("boshqa kod", ChatLogic.errorText(500, "boom").contains("500") && ChatLogic.errorText(500, "boom").contains("boom"));

        if (fails > 0) { System.out.println(fails + " ta xato"); System.exit(1); }
        System.out.println("  OK     ChatLogic sinovlari");
    }
}
