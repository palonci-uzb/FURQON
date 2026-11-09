package com.furqon.app;

import android.app.NotificationManager;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;

import org.json.JSONObject;

/** Bildirishnomadagi "Bajarildi" va "10 daqiqadan keyin" tugmalari. */
public class ActionReceiver extends BroadcastReceiver {
    static final String ACTION_DONE = "com.furqon.app.DONE";
    static final String ACTION_SNOOZE = "com.furqon.app.SNOOZE";
    static final String ACTION_STOP_CONTROL = "com.furqon.app.STOP_CONTROL";
    static final String ACTION_STOP_WAKE = "com.furqon.app.STOP_WAKE";

    @Override
    public void onReceive(Context ctx, Intent intent) {
        final Context c = ctx.getApplicationContext();
        final String act = intent.getAction() == null ? "" : intent.getAction();
        if (ACTION_STOP_CONTROL.equals(act)) {
            Prefs.of(c).setControlEnabled(false);
            NotificationHelper.clearControl(c);
            AppLog.add(c, "Masofaviy boshqaruv bildirishnomadan o'chirildi");
            Sync.runAsync(c, "control-off");      // serverga darhol xabar beradi
            return;
        }
        if (ACTION_STOP_WAKE.equals(act)) {
            Prefs.of(c).setWakeEnabled(false);
            WakeService.stop(c);
            AppLog.add(c, "«Hey Furqon» bildirishnomadan o'chirildi");
            return;
        }
        final ScheduleItem it = new ScheduleItem();
        it.key = intent.getStringExtra("key") == null ? "" : intent.getStringExtra("key");
        it.serverId = intent.getLongExtra("sid", 0);
        it.title = intent.getStringExtra("title") == null ? "" : intent.getStringExtra("title");
        it.body = intent.getStringExtra("body") == null ? "" : intent.getStringExtra("body");
        it.priority = intent.getStringExtra("prio") == null ? "normal" : intent.getStringExtra("prio");

        c.getSystemService(NotificationManager.class).cancel(NotificationHelper.idFor(it.key));
        final PendingResult pr = goAsync();
        new Thread(() -> {
            try {
                if (act.equals(ACTION_SNOOZE)) {
                    ScheduleItem s = it.copy();
                    s.key = "snz:" + System.currentTimeMillis();
                    s.kind = ScheduleItem.REMINDER;
                    s.serverId = 0;
                    s.repeat = "";
                    s.triggerMs = System.currentTimeMillis() + 10 * 60_000L;
                    Scheduler.addAndSchedule(c, s);
                    AppLog.add(c, "Keyinroq (10 daq): " + it.title);
                } else {
                    AppLog.add(c, "Bajarildi: " + it.title);
                }
                ack(c, it.serverId);
            } finally {
                pr.finish();
            }
        }, "furqon-action").start();
    }

    /** Serverga "o'qildi" deb xabar beradi (qayta eslatish to'xtashi uchun). Bo'lmasa keyinga saqlanadi. */
    static void ack(Context c, long serverId) {
        if (serverId <= 0) return;
        Prefs p = Prefs.of(c);
        if (!p.paired()) return;
        try {
            Api.Result r = Api.post(p, "/api/v1/ack", new JSONObject().put("id", serverId).put("action", "read"));
            if (!r.ok() && r.code != 404) p.addPendingAck(serverId, "read");
        } catch (Exception e) {
            p.addPendingAck(serverId, "read");
        }
    }
}
