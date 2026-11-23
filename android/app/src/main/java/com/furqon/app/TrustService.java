package com.furqon.app;

import android.app.Notification;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ServiceInfo;
import android.os.Build;
import android.os.IBinder;

import org.json.JSONObject;

/**
 * Ishonch oynasi: egasi telefonda 5/10/60 daqiqa tanlaydi. Shu vaqt davomida xizmat serverdan buyruqlarni
 * to'xtovsiz kutadi va bajaradi (so'ramasdan). Doimiy bildirishnomada qolgan vaqt va nima qilinayotgani ko'rinadi.
 * Vaqt tugaganda yoki «To'xtatish» bosilganda hammasi o'zi yopiladi.
 */
public class TrustService extends Service {
    static final String ACTION_STOP = "com.furqon.app.TRUST_STOP";
    static final int ID = 7003;
    private volatile boolean running = false;

    /** Oynani ochadi: serverga xabar beradi, keyin xizmatni boshlaydi. Orqa oqimdan chaqiring. */
    static boolean open(Context c, int minutes) {
        Prefs p = Prefs.of(c);
        Api.Result r = Api.post(p, "/api/v1/trust", jsonMinutes(minutes));
        if (!r.ok()) return false;
        p.setTrustUntil(System.currentTimeMillis() + minutes * 60_000L);
        AppLog.add(c, "Ishonch oynasi ochildi: " + minutes + " daqiqa");
        Intent i = new Intent(c, TrustService.class);
        if (Build.VERSION.SDK_INT >= 26) c.startForegroundService(i); else c.startService(i);
        return true;
    }

    static void close(Context c) {
        Prefs p = Prefs.of(c);
        p.setTrustUntil(0);
        c.stopService(new Intent(c, TrustService.class));
        NotificationHelper.clearTrust(c);
        new Thread(() -> Api.post(p, "/api/v1/trust", jsonMinutes(0)), "furqon-trust-close").start();
        AppLog.add(c, "Ishonch oynasi yopildi");
    }

    private static JSONObject jsonMinutes(int m) {
        try {
            return new JSONObject().put("minutes", m);
        } catch (Exception e) {
            return new JSONObject();
        }
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        final Context app = getApplicationContext();
        if (intent != null && ACTION_STOP.equals(intent.getAction())) {
            close(app);
            stopSelf();
            return START_NOT_STICKY;
        }
        Prefs p = Prefs.of(app);
        if (!p.trustActive()) {
            stopSelf();
            return START_NOT_STICKY;
        }
        Notification n = NotificationHelper.trustNotification(app, p.trustUntil());
        if (Build.VERSION.SDK_INT >= 29) startForeground(ID, n, ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC);
        else startForeground(ID, n);
        if (!running) {
            running = true;
            new Thread(() -> loop(app), "furqon-trust").start();
        }
        return START_NOT_STICKY;
    }

    private void loop(Context app) {
        Prefs p = Prefs.of(app);
        try {
            while (running && p.trustActive()) {
                int n = CommandRunner.run(app, "trust");
                if (n == 0) {
                    try { Thread.sleep(800); } catch (InterruptedException e) { break; }
                }
            }
        } finally {
            running = false;
            if (!p.trustActive()) {
                close(app);
                stopSelf();
            }
        }
    }

    @Override
    public void onDestroy() {
        running = false;
        super.onDestroy();
    }

    @Override
    public IBinder onBind(Intent intent) { return null; }
}
