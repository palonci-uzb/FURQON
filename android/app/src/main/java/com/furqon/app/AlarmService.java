package com.furqon.app;

import android.app.Notification;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ServiceInfo;
import android.media.AudioAttributes;
import android.media.MediaPlayer;
import android.media.RingtoneManager;
import android.net.Uri;
import android.os.Build;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;
import android.os.PowerManager;
import android.os.VibrationEffect;
import android.os.Vibrator;

/**
 * Budilnik jiringlashi: oldingi planli xizmat (ilova yopiq bo'lsa ham ishlaydi), tovush, tebranish va to'liq ekran oynasi.
 */
public class AlarmService extends Service {
    static final String ACTION_DISMISS = "com.furqon.app.ALARM_DISMISS";
    static final String ACTION_SNOOZE = "com.furqon.app.ALARM_SNOOZE";
    static final String BROADCAST_STOPPED = "com.furqon.app.ALARM_STOPPED";
    private static final int NOTIF_ID = 7001;
    private static final long AUTO_STOP_MS = 2 * 60_000L;

    private MediaPlayer player;
    private PowerManager.WakeLock wakeLock;
    private final Handler handler = new Handler(Looper.getMainLooper());
    private ScheduleItem current;
    private final Runnable autoStop = () -> {
        AppLog.add(this, "Budilnik javobsiz qoldi, to'xtatildi: " + (current == null ? "" : current.title));
        stopRinging(false);
    };

    static void start(Context c, ScheduleItem it) {
        Intent i = new Intent(c, AlarmService.class)
            .putExtra("key", it.key).putExtra("title", it.title).putExtra("snz", it.snoozeMin)
            .putExtra("body", it.body).putExtra("sid", it.serverId);
        c.startForegroundService(i);
    }

    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        String act = intent == null || intent.getAction() == null ? "" : intent.getAction();
        if (current == null && intent != null) {
            current = new ScheduleItem();
            current.key = nz(intent.getStringExtra("key"));
            current.title = nz(intent.getStringExtra("title"));
            current.body = nz(intent.getStringExtra("body"));
            current.snoozeMin = intent.getIntExtra("snz", 5);
            current.serverId = intent.getLongExtra("sid", 0);
            current.kind = ScheduleItem.ALARM;
        }
        if (act.equals(ACTION_DISMISS)) {
            AppLog.add(this, "Budilnik o'chirildi");
            if (current != null) ActionAckAsync.ack(this, current.serverId);
            stopRinging(false);
            return START_NOT_STICKY;
        }
        if (act.equals(ACTION_SNOOZE)) {
            stopRinging(true);
            return START_NOT_STICKY;
        }

        Notification n = buildNotification();
        if (Build.VERSION.SDK_INT >= 29) {
            startForeground(NOTIF_ID, n, ServiceInfo.FOREGROUND_SERVICE_TYPE_MEDIA_PLAYBACK);
        } else {
            startForeground(NOTIF_ID, n);
        }
        startRinging();
        handler.removeCallbacks(autoStop);
        handler.postDelayed(autoStop, AUTO_STOP_MS);
        // to'liq ekran oynasini to'g'ridan-to'g'ri ham ochishga urinamiz (overlay ruxsati bo'lsa fon holatda ham ochiladi)
        try {
            startActivity(new Intent(this, AlarmActivity.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                .putExtra("title", current == null ? "" : current.title)
                .putExtra("snz", current == null ? 5 : current.snoozeMin));
        } catch (RuntimeException e) {
            AppLog.add(this, "Budilnik oynasi fonda ochilmadi (bildirishnomadan ochiladi)");
        }
        return START_NOT_STICKY;
    }

    private Notification buildNotification() {
        String title = current == null || current.title.isEmpty() ? "Budilnik" : current.title;
        Intent full = new Intent(this, AlarmActivity.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
            .putExtra("title", title).putExtra("snz", current == null ? 5 : current.snoozeMin);
        PendingIntent fullPi = PendingIntent.getActivity(this, 11, full,
            PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT);
        PendingIntent dismiss = PendingIntent.getService(this, 12,
            new Intent(this, AlarmService.class).setAction(ACTION_DISMISS),
            PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT);
        PendingIntent snooze = PendingIntent.getService(this, 13,
            new Intent(this, AlarmService.class).setAction(ACTION_SNOOZE),
            PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT);
        int snz = current == null ? 5 : current.snoozeMin;
        return new Notification.Builder(this, NotificationHelper.CH_ALARM)
            .setSmallIcon(R.drawable.ic_stat)
            .setContentTitle(title)
            .setContentText("Budilnik jiringlayapti")
            .setCategory(Notification.CATEGORY_ALARM)
            .setOngoing(true)
            .setFullScreenIntent(fullPi, true)
            .setContentIntent(fullPi)
            .addAction(0, snz + " daq. keyin", snooze)
            .addAction(0, "O'chirish", dismiss)
            .build();
    }

    private void startRinging() {
        PowerManager pm = (PowerManager) getSystemService(Context.POWER_SERVICE);
        if (wakeLock == null) {
            wakeLock = pm.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "furqon:alarm");
            wakeLock.acquire(AUTO_STOP_MS + 10_000L);
        }
        if (player != null) return;
        try {
            Uri uri = RingtoneManager.getDefaultUri(RingtoneManager.TYPE_ALARM);
            if (uri == null) uri = RingtoneManager.getDefaultUri(RingtoneManager.TYPE_NOTIFICATION);
            player = new MediaPlayer();
            player.setAudioAttributes(new AudioAttributes.Builder()
                .setUsage(AudioAttributes.USAGE_ALARM)
                .setContentType(AudioAttributes.CONTENT_TYPE_SONIFICATION).build());
            player.setDataSource(this, uri);
            player.setLooping(true);
            player.prepare();
            player.start();
        } catch (Exception e) {
            AppLog.add(this, "XATO: budilnik ovozi chalinmadi: " + e.getClass().getSimpleName());
            player = null;
        }
        Vibrator v = (Vibrator) getSystemService(Context.VIBRATOR_SERVICE);
        if (v != null && v.hasVibrator()) v.vibrate(VibrationEffect.createWaveform(new long[]{0, 700, 400}, 0));
    }

    private void stopRinging(boolean snooze) {
        handler.removeCallbacks(autoStop);
        if (snooze && current != null) {
            ScheduleItem s = current.copy();
            s.key = "snz:" + System.currentTimeMillis();
            s.repeat = "";
            s.triggerMs = System.currentTimeMillis() + Math.max(1, current.snoozeMin) * 60_000L;
            s.kind = ScheduleItem.ALARM;
            Scheduler.addAndSchedule(this, s);
            AppLog.add(this, "Budilnik " + current.snoozeMin + " daqiqaga kechiktirildi");
        }
        try {
            if (player != null) {
                player.stop();
                player.release();
            }
        } catch (RuntimeException ignored) { }
        player = null;
        Vibrator v = (Vibrator) getSystemService(Context.VIBRATOR_SERVICE);
        if (v != null) v.cancel();
        if (wakeLock != null && wakeLock.isHeld()) wakeLock.release();
        wakeLock = null;
        sendBroadcast(new Intent(BROADCAST_STOPPED).setPackage(getPackageName()));
        getSystemService(NotificationManager.class).cancel(NOTIF_ID);
        stopForeground(STOP_FOREGROUND_REMOVE);
        stopSelf();
    }

    @Override
    public void onDestroy() {
        handler.removeCallbacks(autoStop);
        try {
            if (player != null) player.release();
        } catch (RuntimeException ignored) { }
        player = null;
        if (wakeLock != null && wakeLock.isHeld()) wakeLock.release();
        super.onDestroy();
    }

    private static String nz(String s) {
        return s == null ? "" : s;
    }

    /** Serverga orqa oqimda tasdiq yuborish. */
    static final class ActionAckAsync {
        static void ack(Context c, long serverId) {
            final Context app = c.getApplicationContext();
            if (serverId <= 0) return;
            new Thread(() -> ActionReceiver.ack(app, serverId), "furqon-ack").start();
        }
    }
}
