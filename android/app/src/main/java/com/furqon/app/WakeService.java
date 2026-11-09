package com.furqon.app;

import ai.picovoice.porcupine.PorcupineManager;

import android.Manifest;
import android.app.Notification;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.content.pm.ServiceInfo;
import android.os.Build;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;
import android.os.VibrationEffect;
import android.os.Vibrator;

import java.io.IOException;
import java.io.InputStream;

/**
 * «Hey Furqon» fon xizmati: ekran o'chiq yoki qulflangan bo'lsa ham mikrofonni tinglaydi.
 * Aniqlash telefonning o'zida (Porcupine, internet kerak emas). So'z aniqlansa mikrofon bo'shatiladi,
 * ekran yoqiladi va HomeActivity buyruqni tinglaydi. To'liq o'chirish: stop() yoki bildirishnomadagi «O'chirish».
 */
public class WakeService extends Service {
    /** Picovoice Console'dan olingan fayl: android/app/src/main/assets/hey_furqon.ppn */
    static final String KEYWORD_ASSET = "hey_furqon.ppn";
    static final int ID_FG = 7101;
    static final int ID_CALL = 7102;
    private static final long PAUSE_MAX_MS = 45_000;     // pauza hech qachon abadiy qolib ketmasin
    private static final float SENSITIVITY = 0.6f;

    private static WakeService inst;                       // bitta jarayon ichida

    private final Handler h = new Handler(Looper.getMainLooper());
    private final Runnable autoResume = this::startDetect;
    private PorcupineManager pm;
    private boolean detecting = false;

    // ------------------------------------------------------------ tashqi boshqaruv
    static boolean running() { return inst != null; }

    static boolean micOk(Context c) {
        return c.checkSelfPermission(Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED;
    }

    static boolean keywordPresent(Context c) {
        try (InputStream is = c.getAssets().open(KEYWORD_ASSET)) {
            return is != null;
        } catch (IOException e) {
            return false;
        }
    }

    /** Faqat ilova ekranda turganda chaqiring (Android 14+ mikrofon xizmatini fondan boshlashga ruxsat bermaydi). */
    static boolean start(Context c) {
        try {
            Intent i = new Intent(c, WakeService.class);
            if (Build.VERSION.SDK_INT >= 26) c.startForegroundService(i); else c.startService(i);
            return true;
        } catch (RuntimeException e) {
            AppLog.add(c, "Hey Furqon xizmati boshlanmadi: " + e.getMessage());
            return false;
        }
    }

    static void stop(Context c) {
        c.stopService(new Intent(c, WakeService.class));
    }

    /** Suhbat paytida (SpeechRecognizer mikrofonni ishlatganda) tinglashni to'xtatib turadi. */
    static void pause(Context c) {
        final WakeService s = inst;
        if (s != null) s.h.post(s::pauseNow);
    }

    static void resume(Context c) {
        final WakeService s = inst;
        if (s != null) s.h.post(s::resumeNow);
    }

    // ------------------------------------------------------------ hayot sikli
    @Override
    public void onCreate() {
        super.onCreate();
        inst = this;
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        inst = this;
        try {
            Notification n = ongoing("Ishga tushmoqda…");
            if (Build.VERSION.SDK_INT >= 29) startForeground(ID_FG, n, ServiceInfo.FOREGROUND_SERVICE_TYPE_MICROPHONE);
            else startForeground(ID_FG, n);
        } catch (RuntimeException e) {
            fail(e);
            return START_NOT_STICKY;
        }
        if (!Prefs.of(this).wakeEnabled() || !micOk(this)) {
            stopSelf();
            return START_NOT_STICKY;
        }
        startDetect();
        return START_NOT_STICKY;
    }

    @Override
    public IBinder onBind(Intent intent) { return null; }

    @Override
    public void onDestroy() {
        h.removeCallbacksAndMessages(null);
        stopDetect();
        if (pm != null) {
            try { pm.delete(); } catch (Exception ignored) { }
            pm = null;
        }
        try { getSystemService(NotificationManager.class).cancel(ID_CALL); } catch (RuntimeException ignored) { }
        if (inst == this) inst = null;
        super.onDestroy();
    }

    // ------------------------------------------------------------ aniqlash
    private void startDetect() {
        h.removeCallbacks(autoResume);
        if (detecting) return;
        Prefs p = Prefs.of(this);
        if (!p.wakeEnabled()) { stopSelf(); return; }
        try {
            if (pm == null) {
                pm = new PorcupineManager.Builder()
                    .setAccessKey(p.porcupineKey())
                    .setKeywordPaths(new String[]{KEYWORD_ASSET})
                    .setSensitivity(SENSITIVITY)
                    .build(getApplicationContext(), idx -> h.post(this::onWakeWord));
            }
            pm.start();
            detecting = true;
            updateNotif("«Hey Furqon» deb chaqiring");
        } catch (Exception e) {
            fail(e);
        }
    }

    private void stopDetect() {
        detecting = false;
        if (pm != null) {
            try { pm.stop(); } catch (Exception ignored) { }
        }
    }

    private void pauseNow() {
        if (inst != this) return;
        stopDetect();
        h.removeCallbacks(autoResume);
        h.postDelayed(autoResume, PAUSE_MAX_MS);
    }

    private void resumeNow() {
        if (inst != this) return;
        startDetect();
    }

    private void onWakeWord() {
        if (!detecting) return;
        stopDetect();                                     // mikrofon HomeActivity uchun bo'shaydi
        h.removeCallbacks(autoResume);
        h.postDelayed(autoResume, PAUSE_MAX_MS);
        updateNotif("Buyruqni tinglayapman…");
        buzz();
        launchUi();
    }

    private void launchUi() {
        Intent i = new Intent(this, HomeActivity.class).putExtra("wake", true)
            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_SINGLE_TOP | Intent.FLAG_ACTIVITY_CLEAR_TOP);
        PendingIntent pi = PendingIntent.getActivity(this, 7104, i,
            PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT);
        if (NotificationHelper.enabled(this)) {
            Notification n = new Notification.Builder(this, NotificationHelper.CH_WAKE_CALL)
                .setSmallIcon(R.drawable.ic_stat)
                .setContentTitle("FURQON")
                .setContentText("Tinglayapman…")
                .setAutoCancel(true)
                .setTimeoutAfter(15_000)
                .setContentIntent(pi)
                .setFullScreenIntent(pi, true)
                .build();
            getSystemService(NotificationManager.class).notify(ID_CALL, n);
        }
        try { startActivity(i); } catch (RuntimeException ignored) { }   // ruxsat bo'lsa darhol ochiladi
    }

    private void buzz() {
        try {
            Vibrator v = (Vibrator) getSystemService(Context.VIBRATOR_SERVICE);
            if (v != null && v.hasVibrator()) v.vibrate(VibrationEffect.createOneShot(50, VibrationEffect.DEFAULT_AMPLITUDE));
        } catch (RuntimeException ignored) { }
    }

    // ------------------------------------------------------------ bildirishnoma va xato
    private Notification ongoing(String text) {
        PendingIntent off = PendingIntent.getBroadcast(this, 7103,
            new Intent(this, ActionReceiver.class).setAction(ActionReceiver.ACTION_STOP_WAKE),
            PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT);
        return new Notification.Builder(this, NotificationHelper.CH_WAKE)
            .setSmallIcon(R.drawable.ic_stat)
            .setContentTitle("FURQON tinglayapti")
            .setContentText(text)
            .setOngoing(true)
            .setOnlyAlertOnce(true)
            .setCategory(Notification.CATEGORY_SERVICE)
            .setContentIntent(NotificationHelper.openApp(this))
            .addAction(0, "O'chirish", off)
            .build();
    }

    private void updateNotif(String text) {
        try { getSystemService(NotificationManager.class).notify(ID_FG, ongoing(text)); } catch (RuntimeException ignored) { }
    }

    private void fail(Exception e) {
        String msg = e.getMessage() == null ? e.getClass().getSimpleName() : e.getMessage();
        AppLog.add(this, "Hey Furqon xato: " + msg);
        Prefs p = Prefs.of(this);
        p.setWakeEnabled(false);
        p.setWakeError(msg);
        stopDetect();
        if (NotificationHelper.enabled(this)) {
            Notification n = new Notification.Builder(this, NotificationHelper.CH_INFO)
                .setSmallIcon(R.drawable.ic_stat)
                .setContentTitle("«Hey Furqon» to'xtadi")
                .setContentText(msg)
                .setStyle(new Notification.BigTextStyle().bigText(msg))
                .setAutoCancel(true)
                .setContentIntent(NotificationHelper.openApp(this))
                .build();
            try { getSystemService(NotificationManager.class).notify(NotificationHelper.idFor("wake-fail"), n); } catch (RuntimeException ignored) { }
        }
        stopSelf();
    }
}
