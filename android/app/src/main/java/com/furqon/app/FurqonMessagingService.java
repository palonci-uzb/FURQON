package com.furqon.app;

import com.google.firebase.messaging.FirebaseMessagingService;
import com.google.firebase.messaging.RemoteMessage;

import java.time.Instant;
import java.util.Map;

/** Firebase push: server yuborgan xabarlarni qabul qiladi (ilova yopiq bo'lsa ham ishlaydi). */
public class FurqonMessagingService extends FirebaseMessagingService {

    @Override
    public void onNewToken(String token) {
        Prefs p = Prefs.of(this);
        p.setFcmToken(token);
        AppLog.add(this, "FCM token yangilandi");
        if (p.paired()) Sync.run(this, "token");
    }

    @Override
    public void onMessageReceived(RemoteMessage msg) {
        Map<String, String> d = msg.getData();
        String kind = d.containsKey("kind") ? d.get("kind") : "reminder";
        AppLog.add(this, "Push keldi: " + kind + (d.containsKey("title") ? " '" + d.get("title") + "'" : ""));

        if ("command".equals(kind)) {
            CommandRunner.runAsync(this, "push");
            return;
        }
        if ("sync".equals(kind)) {
            Sync.run(this, "push");
            return;
        }

        ScheduleItem it = new ScheduleItem();
        it.kind = kind;
        it.serverId = parseLong(d.get("id"));
        it.title = d.get("title") == null ? "" : d.get("title");
        it.body = d.get("body") == null ? "" : d.get("body");
        it.priority = d.get("priority") == null ? "normal" : d.get("priority");
        it.triggerMs = parseIso(d.get("due"));
        boolean nag = "1".equals(d.get("nag"));

        if ("alarm".equals(kind)) {
            it.key = "push-alarm:" + it.serverId;
            AlarmService.start(this, it);
            return;
        }
        it.key = ScheduleItem.reminderKey(it.title, it.triggerMs);
        // mahalliy signal allaqachon ko'rsatgan bo'lsa, takror ko'rsatmaymiz (qayta eslatish bundan mustasno)
        if (nag || Prefs.of(this).markShown(it.key, System.currentTimeMillis())) {
            NotificationHelper.showReminder(this, it, nag);
        } else {
            AppLog.add(this, "Push takror, ko'rsatilmadi: " + it.title);
        }
    }

    private static long parseLong(String s) {
        try {
            return s == null ? 0 : Long.parseLong(s);
        } catch (NumberFormatException e) {
            return 0;
        }
    }

    private static long parseIso(String s) {
        try {
            return s == null ? System.currentTimeMillis() : Instant.parse(s).toEpochMilli();
        } catch (Exception e) {
            return System.currentTimeMillis();
        }
    }
}
