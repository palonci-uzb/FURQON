package com.furqon.app;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import java.util.Map;

/** WakeLogic va UsageLogic sinovi. */
public class WakeUsageTest {
    static int fails = 0;

    static void check(String name, boolean cond) {
        if (!cond) { fails++; System.out.println("  XATO   " + name); }
    }

    public static void main(String[] args) {
        check("hey furqon", "".equals(WakeLogic.afterWake("Hey Furqon")));
        check("hey furqon + buyruq", "bugungi rejani ayt".equals(WakeLogic.afterWake("hey furqon, bugungi rejani ayt")));
        check("furqon boshida", "salom".equals(WakeLogic.afterWake("Furqon salom")));
        check("furqan imlosi", WakeLogic.afterWake("hay furqan") != null);
        check("faqat salom emas", WakeLogic.afterWake("salom dunyo") == null);
        check("oddiy gap", WakeLogic.afterWake("bugun men gym qildim") == null);
        check("gap ichidagi furqon uyg'otmaydi", WakeLogic.afterWake("kecha men dostim furqon bilan gaplashdim") == null);
        check("null", WakeLogic.afterWake(null) == null);
        check("bo'sh", WakeLogic.afterWake("") == null);

        List<String> w = Arrays.asList("a.b", "c.d");
        long D = 1_000_000L;
        List<UsageLogic.Ev> ev = new ArrayList<>();
        ev.add(new UsageLogic.Ev("a.b", 1, D + 1000));
        ev.add(new UsageLogic.Ev("a.b", 2, D + 61_000));          // 60 s
        ev.add(new UsageLogic.Ev("a.b", 1, D + 100_000));
        ev.add(new UsageLogic.Ev("a.b", 1, D + 101_000));         // ikkilangan "old plan": ochish sanalmaydi
        ev.add(new UsageLogic.Ev("a.b", 2, D + 130_000));         // 30 s
        ev.add(new UsageLogic.Ev("x.y", 1, D + 5));               // kuzatilmaydi
        ev.add(new UsageLogic.Ev("c.d", 1, D + 200_000));         // hali ochiq
        Map<String, UsageLogic.Stat> r = UsageLogic.compute(ev, w, D, D + 260_000);
        check("a.b sekund", r.get("a.b").seconds() == 90);
        check("a.b ochilish", r.get("a.b").opens == 2);
        check("c.d ochiq seans", r.get("c.d").seconds() == 60 && r.get("c.d").opens == 1);
        check("kuzatilmaydigan yo'q", !r.containsKey("x.y"));

        List<UsageLogic.Ev> e2 = new ArrayList<>();
        e2.add(new UsageLogic.Ev("a.b", 2, D + 50_000));          // kecha ochilgan, bugun 50 s
        r = UsageLogic.compute(e2, w, D, D + 100_000);
        check("yarim tun seansi", r.get("a.b").seconds() == 50 && r.get("a.b").opens == 0);
        check("bo'sh", UsageLogic.compute(new ArrayList<UsageLogic.Ev>(), w, D, D + 1).isEmpty());

        if (fails == 0) System.out.println("  Wake/Usage: hammasi OK");
        System.exit(fails == 0 ? 0 : 1);
    }
}
