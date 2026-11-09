package com.furqon.app;

import android.content.Context;
import android.content.SharedPreferences;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.util.Iterator;

/** Ilovaning mahalliy sozlamalari (server manzili, kalit, jadval, ko'rsatilganlar ro'yxati). */
final class Prefs {
    private static final Object LOCK = new Object();
    private final SharedPreferences sp;

    private Prefs(Context c) {
        sp = c.getApplicationContext().getSharedPreferences("furqon", Context.MODE_PRIVATE);
    }

    static Prefs of(Context c) {
        return new Prefs(c);
    }

    String serverUrl() { return sp.getString("server", ""); }
    String token() { return sp.getString("token", ""); }
    String deviceId() { return sp.getString("device_id", ""); }
    String tz() { return sp.getString("tz", "Asia/Tashkent"); }
    String fcmToken() { return sp.getString("fcm", ""); }
    String version() { return sp.getString("version", ""); }
    long lastSync() { return sp.getLong("last_sync", 0); }
    String lastSyncStatus() { return sp.getString("last_sync_status", ""); }
    String schedule() { return sp.getString("schedule", "[]"); }

    /** Masofaviy boshqaruv: standart O'CHIQ. Faqat foydalanuvchi ilovada aniq rozilik bilan yoqadi. */
    boolean controlEnabled() { return sp.getBoolean("control", false); }
    void setControlEnabled(boolean on) { sp.edit().putBoolean("control", on).apply(); }

    /** «Hey Furqon» fon tinglash: standart O'CHIQ. Foydalanuvchi yoqadi va istalgan payt o'chiradi. */
    boolean wakeEnabled() { return sp.getBoolean("wake_bg", false); }
    void setWakeEnabled(boolean on) { sp.edit().putBoolean("wake_bg", on).apply(); }
    String porcupineKey() { return sp.getString("pv_key", ""); }
    void setPorcupineKey(String k) { sp.edit().putString("pv_key", k == null ? "" : k.trim()).apply(); }
    String wakeError() { return sp.getString("wake_err", ""); }
    void setWakeError(String e) { sp.edit().putString("wake_err", e == null ? "" : e).apply(); }

    boolean paired() { return !token().isEmpty() && !serverUrl().isEmpty(); }

    void setPairing(String server, String token, String deviceId, String tz) {
        sp.edit().putString("server", server).putString("token", token).putString("device_id", deviceId)
            .putString("tz", tz).putString("version", "").apply();
    }

    void clearPairing() {
        sp.edit().remove("server").remove("token").remove("device_id").remove("version").putBoolean("control", false)
            .remove("last_sync").remove("last_sync_status").putString("schedule", "[]").apply();
    }

    void setFcmToken(String t) { sp.edit().putString("fcm", t == null ? "" : t).apply(); }
    void setVersion(String v) { sp.edit().putString("version", v).apply(); }
    void setSchedule(String json) { sp.edit().putString("schedule", json).apply(); }

    void setLastSync(long ts, String status) {
        sp.edit().putLong("last_sync", ts).putString("last_sync_status", status).apply();
    }

    /**
     * Bildirishnoma kalitini "ko'rsatildi" deb belgilaydi. Birinchi marta bo'lsa true qaytaradi.
     * Mahalliy signal va server push bir xil eslatmani ikki marta ko'rsatmasligi uchun.
     */
    boolean markShown(String key, long nowMs) {
        synchronized (LOCK) {
            try {
                JSONObject o = new JSONObject(sp.getString("shown", "{}"));
                Iterator<String> it = o.keys();
                java.util.List<String> drop = new java.util.ArrayList<>();
                while (it.hasNext()) {
                    String k = it.next();
                    if (nowMs - o.optLong(k, 0) > 3L * 24 * 3600 * 1000) drop.add(k);
                }
                for (String k : drop) o.remove(k);
                if (o.has(key)) return false;
                o.put(key, nowMs);
                sp.edit().putString("shown", o.toString()).apply();
                return true;
            } catch (JSONException e) {
                sp.edit().putString("shown", "{}").apply();
                return true;
            }
        }
    }

    /** Server bilan aloqa bo'lmaganda saqlab qo'yiladigan tasdiqlar. */
    void addPendingAck(long id, String action) {
        synchronized (LOCK) {
            try {
                JSONArray a = new JSONArray(sp.getString("acks", "[]"));
                a.put(new JSONObject().put("id", id).put("action", action));
                while (a.length() > 50) a.remove(0);
                sp.edit().putString("acks", a.toString()).apply();
            } catch (JSONException ignored) { }
        }
    }

    JSONArray takePendingAcks() {
        synchronized (LOCK) {
            try {
                JSONArray a = new JSONArray(sp.getString("acks", "[]"));
                sp.edit().putString("acks", "[]").apply();
                return a;
            } catch (JSONException e) {
                return new JSONArray();
            }
        }
    }
}
