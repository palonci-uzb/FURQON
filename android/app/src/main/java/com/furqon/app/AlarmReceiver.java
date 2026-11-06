package com.furqon.app;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;

/** AlarmManager vaqti kelganda ishga tushadi. */
public class AlarmReceiver extends BroadcastReceiver {
    @Override
    public void onReceive(Context ctx, Intent intent) {
        Context c = ctx.getApplicationContext();
        ScheduleItem it = new ScheduleItem();
        it.key = str(intent, "key");
        it.kind = str(intent, "kind").isEmpty() ? ScheduleItem.REMINDER : str(intent, "kind");
        it.serverId = intent.getLongExtra("sid", 0);
        it.title = str(intent, "title");
        it.body = str(intent, "body");
        it.priority = str(intent, "prio").isEmpty() ? "normal" : str(intent, "prio");
        it.snoozeMin = intent.getIntExtra("snz", 5);
        it.triggerMs = intent.getLongExtra("t", System.currentTimeMillis());

        try {
            if (it.isAlarm()) {
                AppLog.add(c, "Budilnik vaqti keldi: " + it.title);
                AlarmService.start(c, it);
            } else if (Prefs.of(c).markShown(ScheduleItem.reminderKey(it.title, it.triggerMs), System.currentTimeMillis())) {
                NotificationHelper.showReminder(c, it, false);
            } else {
                AppLog.add(c, "Eslatma allaqachon ko'rsatilgan (takror yo'q): " + it.title);
            }
        } catch (RuntimeException e) {
            AppLog.add(c, "XATO: signal ishlamadi: " + e.getClass().getSimpleName() + " " + e.getMessage());
        }
        // takrorlanuvchini keyingisiga o'tkazamiz, bir martalikni jadvaldan olib tashlaymiz
        Scheduler.afterFired(c, it.key);
    }

    private static String str(Intent i, String k) {
        String s = i.getStringExtra(k);
        return s == null ? "" : s;
    }
}
