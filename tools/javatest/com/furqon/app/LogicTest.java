package com.furqon.app;

import java.nio.file.Files;
import java.nio.file.Paths;
import java.time.ZoneId;
import java.util.List;

/** Android'siz ishlaydigan mantiq sinovi: python tools/test_android_logic.py shuni chaqiradi. */
public class LogicTest {
    static int passed = 0, failed = 0;

    static void check(String name, boolean ok) {
        if (ok) { passed++; System.out.println("  OK     " + name); }
        else { failed++; System.out.println("  XATO   " + name); }
    }

    public static void main(String[] args) throws Exception {
        ZoneId tz = ZoneId.of("Asia/Tashkent");

        // 1) Python (serverdagi) bilan bir xil natija berishi
        List<String> lines = Files.readAllLines(Paths.get(args[0]));
        int bad = 0;
        for (String line : lines) {
            if (line.isBlank()) continue;
            String[] p = line.split(",", 5);
            // "weekly:0,4" ichida vergul bor: qayta yig'amiz
            String[] all = line.split(",");
            long start = Long.parseLong(all[0]);
            long expected = Long.parseLong(all[all.length - 1]);
            int mm = Integer.parseInt(all[all.length - 2]);
            int hh = Integer.parseInt(all[all.length - 3]);
            StringBuilder rep = new StringBuilder(all[1]);
            for (int i = 2; i < all.length - 3; i++) rep.append(',').append(all[i]);
            long got = Recurrence.nextAfter(start, rep.toString(), hh, mm, tz);
            if (got != expected) {
                bad++;
                if (bad <= 3) System.out.println("    farq: " + line + " -> java " + got);
            }
        }
        check("recurrence_matches_python_" + lines.size() + "_vectors", bad == 0);

        // 2) yaroqsiz qoidalar
        check("recurrence_invalid_returns_minus1",
            Recurrence.nextAfter(0, "", 7, 0, tz) == -1
            && Recurrence.nextAfter(0, "zzz", 7, 0, tz) == -1
            && Recurrence.nextAfter(0, "weekly:", 7, 0, tz) == -1);

        // 3) o'tib ketgan elementlarni tasniflash
        long now = 1_000_000_000_000L;
        ScheduleItem a = new ScheduleItem(); a.kind = ScheduleItem.ALARM; a.triggerMs = now - 5 * 60_000L;
        ScheduleItem r = new ScheduleItem(); r.kind = ScheduleItem.REMINDER; r.triggerMs = now - 30 * 60_000L;
        ScheduleItem old = new ScheduleItem(); old.kind = ScheduleItem.REMINDER; old.triggerMs = now - 5 * 3600_000L;
        ScheduleItem oldRep = old.copy(); oldRep.repeat = "daily";
        ScheduleItem fut = new ScheduleItem(); fut.triggerMs = now + 1000;
        ScheduleItem oldAlarm = new ScheduleItem(); oldAlarm.kind = ScheduleItem.ALARM; oldAlarm.triggerMs = now - 11 * 60_000L;
        check("classify_future_keep", Recurrence.classify(fut, now) == Recurrence.KEEP);
        check("classify_alarm_5min_late_fires", Recurrence.classify(a, now) == Recurrence.FIRE_NOW);
        check("classify_alarm_11min_late_dropped", Recurrence.classify(oldAlarm, now) == Recurrence.DROP);
        check("classify_reminder_30min_late_fires", Recurrence.classify(r, now) == Recurrence.FIRE_NOW);
        check("classify_old_once_dropped", Recurrence.classify(old, now) == Recurrence.DROP);
        check("classify_old_repeating_advances", Recurrence.classify(oldRep, now) == Recurrence.ADVANCE);

        // 4) kalit va so'rov kodi
        ScheduleItem k = new ScheduleItem(); k.key = "Dentist|12345";
        check("request_code_non_negative_and_stable", k.requestCode() >= 0 && k.requestCode() == k.requestCode());
        check("reminder_key_minute_precision",
            ScheduleItem.reminderKey("Suv", 120_000L).equals(ScheduleItem.reminderKey("Suv", 150_000L))
            && !ScheduleItem.reminderKey("Suv", 120_000L).equals(ScheduleItem.reminderKey("Suv", 180_000L)));

        // 5) ishlab chiqaruvchi aniqlash
        check("oem_families",
            OemGuide.family("Xiaomi").equals("xiaomi") && OemGuide.family("realme").equals("oppo")
            && OemGuide.family("HONOR").equals("huawei") && OemGuide.family("samsung").equals("samsung")
            && OemGuide.family("INFINIX").equals("transsion") && OemGuide.family("Google").equals("generic")
            && OemGuide.family(null).equals("generic"));
        boolean steps = true;
        for (String f : new String[]{"xiaomi", "samsung", "huawei", "oppo", "vivo", "transsion", "generic"})
            steps &= OemGuide.steps(f).length() > 30 && !OemGuide.title(f).isEmpty();
        check("oem_steps_exist_for_every_family", steps);
        check("oem_autostart_candidates", OemGuide.autostartCandidates("xiaomi").length == 1
            && OemGuide.autostartCandidates("samsung").length == 0);

        System.out.println();
        System.out.println("Natija: " + passed + " ta o'tdi, " + failed + " ta yiqildi");
        System.exit(failed == 0 ? 0 : 1);
    }
}
