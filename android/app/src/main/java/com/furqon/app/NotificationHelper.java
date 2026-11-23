package com.furqon.app;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.net.Uri;

/** Bildirishnoma kanallari va eslatma bildirishnomasi. */
final class NotificationHelper {
    static final String CH_REMINDER = "reminders";
    static final String CH_ALARM = "alarms";
    static final String CH_INFO = "info";
    static final String CH_CONTROL = "control";
    static final int ID_CONTROL = 7001;

    private NotificationHelper() {}

    static void createChannels(Context c) {
        NotificationManager nm = c.getSystemService(NotificationManager.class);
        NotificationChannel rem = new NotificationChannel(CH_REMINDER, "Eslatmalar", NotificationManager.IMPORTANCE_HIGH);
        rem.setDescription("Vaqti kelgan eslatmalar");
        rem.enableVibration(true);
        NotificationChannel alarm = new NotificationChannel(CH_ALARM, "Budilnik", NotificationManager.IMPORTANCE_HIGH);
        alarm.setDescription("Budilnik jiringlayotganda");
        alarm.setSound(null, null);          // tovushni AlarmService o'zi chaladi
        alarm.enableVibration(false);
        alarm.setBypassDnd(true);
        NotificationChannel info = new NotificationChannel(CH_INFO, "Boshqa xabarlar", NotificationManager.IMPORTANCE_DEFAULT);
        NotificationChannel ctl = new NotificationChannel(CH_CONTROL, "Masofaviy boshqaruv", NotificationManager.IMPORTANCE_LOW);
        ctl.setDescription("Boshqaruv yoqilgan paytda doim ko'rinib turadi");
        nm.createNotificationChannel(ctl);
        nm.createNotificationChannel(rem);
        nm.createNotificationChannel(alarm);
        nm.createNotificationChannel(info);
    }

    static boolean enabled(Context c) {
        return c.getSystemService(NotificationManager.class).areNotificationsEnabled();
    }

    static int idFor(String key) {
        return key.hashCode() & 0x7fffffff;
    }

    static PendingIntent openApp(Context c) {
        return PendingIntent.getActivity(c, 1, new Intent(c, HomeActivity.class),
            PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT);
    }

    private static PendingIntent action(Context c, String act, ScheduleItem it, int salt) {
        Intent i = new Intent(c, ActionReceiver.class).setAction(act)
            .setData(Uri.parse("furqon://action/" + act + "/" + idFor(it.key)))
            .putExtra("key", it.key).putExtra("sid", it.serverId).putExtra("title", it.title)
            .putExtra("body", it.body).putExtra("prio", it.priority);
        return PendingIntent.getBroadcast(c, idFor(it.key) + salt, i,
            PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT);
    }

    /** Boshqaruv yoqilganda doim ko'rinadigan bildirishnoma: egasi nima bo'layotganini bilib tursin, bir bosishda o'chira oladi. */
    static void showControlActive(Context c) {
        if (!enabled(c)) return;
        PendingIntent stop = PendingIntent.getBroadcast(c, 7002,
            new Intent(c, ActionReceiver.class).setAction(ActionReceiver.ACTION_STOP_CONTROL),
            PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT);
        Notification n = new Notification.Builder(c, CH_CONTROL)
            .setSmallIcon(R.drawable.ic_stat)
            .setContentTitle("FURQON boshqaruv faol")
            .setContentText("Telefon sizning buyruqlaringizni bajarishi mumkin. To'xtatish uchun bosing.")
            .setOngoing(true)
            .setOnlyAlertOnce(true)
            .setCategory(Notification.CATEGORY_STATUS)
            .setContentIntent(openApp(c))
            .addAction(0, "To'xtatish", stop)
            .build();
        c.getSystemService(NotificationManager.class).notify(ID_CONTROL, n);
    }

    static Notification trustNotification(Context c, long untilMs) {
        PendingIntent stop = PendingIntent.getService(c, 7003,
            new Intent(c, TrustService.class).setAction(TrustService.ACTION_STOP),
            PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT);
        return new Notification.Builder(c, CH_CONTROL)
            .setSmallIcon(R.drawable.ic_stat)
            .setContentTitle("FURQON AI telefoningizda ishlayapti")
            .setContentText("Ishonch oynasi ochiq: ekranni o'qiydi, bosadi, yozadi. Tugashiga qoldi:")
            .setWhen(untilMs)
            .setUsesChronometer(true)
            .setChronometerCountDown(true)
            .setShowWhen(true)
            .setOngoing(true)
            .setOnlyAlertOnce(true)
            .setCategory(Notification.CATEGORY_STATUS)
            .setContentIntent(openApp(c))
            .addAction(0, "To'xtatish", stop)
            .build();
    }

    static void clearTrust(Context c) {
        c.getSystemService(NotificationManager.class).cancel(TrustService.ID);
    }

    static void clearControl(Context c) {
        c.getSystemService(NotificationManager.class).cancel(ID_CONTROL);
    }

    /** Buyruq natijasi: bosilganda berilgan amal bajariladi (fonda ilova ochish cheklangan bo'lsa, ishonchli yo'l). */
    static void showCommand(Context c, String title, String body, PendingIntent tap, int id) {
        if (!enabled(c)) return;
        Notification.Builder b = new Notification.Builder(c, CH_INFO)
            .setSmallIcon(R.drawable.ic_stat)
            .setContentTitle(title)
            .setContentText(body)
            .setAutoCancel(true)
            .setTimeoutAfter(120_000L)
            .setCategory(Notification.CATEGORY_MESSAGE);
        if (tap != null) b.setContentIntent(tap);
        c.getSystemService(NotificationManager.class).notify(id, b.build());
    }

    /** Eslatma/xabar ko'rsatadi. nag=true: takroriy eslatish (har safar yangi bildirishnoma). */
    static void showReminder(Context c, ScheduleItem it, boolean nag) {
        if (!enabled(c)) {
            AppLog.add(c, "Bildirishnoma ko'rsatilmadi: ruxsat yo'q (" + it.title + ")");
            return;
        }
        String channel = it.kind.equals("info") ? CH_INFO : CH_REMINDER;
        Notification.Builder b = new Notification.Builder(c, channel)
            .setSmallIcon(R.drawable.ic_stat)
            .setContentTitle(it.title)
            .setContentText(it.body.isEmpty() ? "Eslatma" : it.body)
            .setAutoCancel(true)
            .setCategory(Notification.CATEGORY_REMINDER)
            .setContentIntent(openApp(c))
            .setWhen(System.currentTimeMillis())
            .addAction(0, "Bajarildi", action(c, ActionReceiver.ACTION_DONE, it, 1))
            .addAction(0, "10 daqiqadan keyin", action(c, ActionReceiver.ACTION_SNOOZE, it, 2));
        if (!it.body.isEmpty()) b.setStyle(new Notification.BigTextStyle().bigText(it.body));
        c.getSystemService(NotificationManager.class).notify(idFor(it.key + (nag ? "|nag" + System.currentTimeMillis() : "")),
            b.build());
        AppLog.add(c, (nag ? "Qayta eslatma: " : "Eslatma: ") + it.title);
    }
}
