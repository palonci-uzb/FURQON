package com.furqon.app;

import android.content.Context;

import com.google.android.gms.tasks.Tasks;
import com.google.firebase.FirebaseApp;
import com.google.firebase.messaging.FirebaseMessaging;

import org.json.JSONArray;
import org.json.JSONObject;

import java.util.concurrent.TimeUnit;

/** Server bilan sinxronlash: budilnik/eslatmalarni olish, ruxsat holatini yuborish, kutilayotgan tasdiqlarni jo'natish. */
final class Sync {
    private static final Object RUN_LOCK = new Object();

    private Sync() {}

    /** FCM token (Firebase sozlanmagan bo'lsa null). Bloklaydi: orqa oqimdan chaqiring. */
    static String fcmToken(Context c) {
        try {
            if (FirebaseApp.getApps(c).isEmpty()) return null;
            return Tasks.await(FirebaseMessaging.getInstance().getToken(), 15, TimeUnit.SECONDS);
        } catch (Exception e) {
            AppLog.add(c, "FCM token olinmadi: " + e.getClass().getSimpleName());
            return null;
        }
    }

    static boolean firebaseReady(Context c) {
        try {
            return !FirebaseApp.getApps(c).isEmpty();
        } catch (Exception e) {
            return false;
        }
    }

    /** To'liq sinxronlash. Natija matni qaytadi (jurnalga ham yoziladi). */
    static String run(Context c, String reason) {
        synchronized (RUN_LOCK) {
            Prefs p = Prefs.of(c);
            if (!p.paired()) return "Ulanmagan";
            String status;
            try {
                flushAcks(c, p);
                pushDeviceState(c, p);
                if (p.controlEnabled()) CommandRunner.run(c, "sync");
                try {
                    AppRegistry.fetch(c);
                    String u = UsageTracker.push(c, p);
                    if (!u.isEmpty()) AppLog.add(c, u);
                } catch (RuntimeException e) {
                    AppLog.add(c, "Ilovalar kuzatuvi: " + e.getClass().getSimpleName());
                }

                Api.Result r = Api.get(p, "/api/v1/sync");
                if (r.code == 401) {
                    status = "Server kalitni rad etdi (qurilma o'chirilgan). Qayta ulang.";
                } else if (!r.ok()) {
                    status = "Sinxronlash xatosi: " + (r.error.isEmpty() ? "HTTP " + r.code : r.error);
                } else {
                    String version = r.json.optString("version", "");
                    if (!version.equals(p.version()) || Scheduler.load(c).isEmpty()) {
                        int n = Scheduler.applySnapshot(c, r.json);
                        p.setVersion(version);
                        status = "OK: " + n + " ta o'rnatildi (" + r.ms + " ms)";
                    } else {
                        status = "OK: o'zgarish yo'q (" + r.ms + " ms)";
                    }
                    if (r.json.has("tz")) {
                        p.setPairing(p.serverUrl(), p.token(), p.deviceId(), r.json.optString("tz", p.tz()));
                        p.setVersion(version);
                    }
                }
            } catch (Exception e) {
                status = "Sinxronlash xatosi: " + e.getClass().getSimpleName() + " " + e.getMessage();
            }
            p.setLastSync(System.currentTimeMillis(), status);
            AppLog.add(c, "Sync [" + reason + "]: " + status);
            return status;
        }
    }

    /** Ruxsatlar holati va FCM tokenni serverga yuboradi (/devices buyrug'i shuni ko'rsatadi). */
    static void pushDeviceState(Context c, Prefs p) {
        try {
            JSONObject body = new JSONObject().put("caps", Perms.caps(c));
            String t = fcmToken(c);
            if (t != null && !t.equals(p.fcmToken())) {
                p.setFcmToken(t);
                body.put("fcm_token", t);
            }
            Api.Result r = Api.post(p, "/api/v1/device", body);
            if (!r.ok() && r.code != 401) AppLog.add(c, "Qurilma holati yuborilmadi: " + r.error + " " + r.code);
        } catch (Exception e) {
            AppLog.add(c, "Qurilma holati xatosi: " + e.getClass().getSimpleName());
        }
    }

    private static void flushAcks(Context c, Prefs p) {
        JSONArray acks = p.takePendingAcks();
        for (int i = 0; i < acks.length(); i++) {
            JSONObject a = acks.optJSONObject(i);
            if (a == null) continue;
            Api.Result r = Api.post(p, "/api/v1/ack", a);
            if (!r.ok() && r.code != 404 && r.code != 401) p.addPendingAck(a.optLong("id"), a.optString("action", "read"));
        }
    }

    static void runAsync(Context c, String reason) {
        final Context app = c.getApplicationContext();
        new Thread(() -> run(app, reason), "furqon-sync").start();
    }
}
