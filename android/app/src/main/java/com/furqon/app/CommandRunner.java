package com.furqon.app;

import android.accessibilityservice.AccessibilityService;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.net.ConnectivityManager;
import android.net.Network;
import android.net.NetworkCapabilities;
import android.net.Uri;
import android.os.BatteryManager;
import android.os.Build;
import android.os.PowerManager;

import org.json.JSONArray;
import org.json.JSONObject;

import java.time.Instant;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;

/**
 * Serverdan buyruqlarni oladi va bajaradi. Qoidalar:
 *  - telefondagi «Masofaviy boshqaruv» o'chiq bo'lsa hech narsa bajarilmaydi (server o'chiq deydi, baribir rad etiladi);
 *  - faqat ControlLogic.ACTIONS ro'yxati, parametrlar telefonda yana tekshiriladi;
 *  - muddati o'tgan (120 s) va avval bajarilgan buyruq qayta bajarilmaydi;
 *  - har bir buyruq natijasi serverga (va u orqali Telegramga) xabar qilinadi.
 */
final class CommandRunner {
    private static final Object LOCK = new Object();

    private CommandRunner() {}

    static void runAsync(Context c, String reason) {
        final Context app = c.getApplicationContext();
        new Thread(() -> run(app, reason), "furqon-command").start();
    }

    /** Kutilayotgan buyruqlarni olib bajaradi. Nechta bajarilganini qaytaradi. Orqa oqimdan chaqiring. */
    static int run(Context c, String reason) {
        synchronized (LOCK) {
            Prefs p = Prefs.of(c);
            boolean trust = p.trustActive();
            if (!p.paired() || (!p.controlEnabled() && !trust)) return 0;
            Api.Result r = Api.get(p, "/api/v1/commands" + (trust && "trust".equals(reason) ? "?wait=20" : ""));
            if (!r.ok()) {
                if (r.code != 0) AppLog.add(c, "Buyruqlar olinmadi: HTTP " + r.code);
                return 0;
            }
            JSONArray items = r.json.optJSONArray("items");
            if (items == null) return 0;
            int n = 0;
            for (int i = 0; i < items.length(); i++) {
                JSONObject it = items.optJSONObject(i);
                if (it == null) continue;
                if (execute(c, p, it)) n++;
            }
            if (n > 0) AppLog.add(c, "Buyruqlar bajarildi [" + reason + "]: " + n);
            return n;
        }
    }

    private static boolean execute(Context c, Prefs p, JSONObject it) {
        long id = it.optLong("id", 0);
        String action = it.optString("action", "");
        JSONObject prm = it.optJSONObject("params");
        if (prm == null) prm = new JSONObject();
        if (id <= 0) return false;
        if (!p.markShown("cmd:" + id, System.currentTimeMillis())) return false;        // takror (push + so'rov)
        long exp = 0;
        try {
            exp = Instant.parse(it.optString("expires", "")).toEpochMilli();
        } catch (Exception ignored) { }
        if (ControlLogic.expired(exp, System.currentTimeMillis())) {
            AppLog.add(c, "Buyruq #" + id + " muddati o'tgan, bajarilmadi");
            return false;
        }
        boolean ui = ControlLogic.isUi(action);
        if (ui && !p.trustActive()) {
            report(p, id, "denied", "Ishonch oynasi yopiq");
            return false;
        }
        if (!p.controlEnabled() && !p.trustActive()) {
            report(p, id, "denied", "Telefondagi boshqaruv o'chiq");
            return false;
        }
        if (!ControlLogic.knownAction(action)) {
            report(p, id, "denied", "Noma'lum amal rad etildi");
            AppLog.add(c, "Noma'lum amal rad etildi: " + action);
            return false;
        }
        String[] res;
        try {
            switch (action) {
                case "open_app": res = openApp(c, prm.optString("app", "")); break;
                case "open_url": res = openUrl(c, prm.optString("url", "")); break;
                case "open_maps": res = openMaps(c, prm); break;
                case "show_message": res = showMessage(c, id, prm.optString("text", "")); break;
                case "status": res = status(c); break;
                case "home": res = global(AccessibilityService.GLOBAL_ACTION_HOME, "Bosh ekranga qaytdi"); break;
                case "back": res = global(AccessibilityService.GLOBAL_ACTION_BACK, "Orqaga bosildi"); break;
                case "screenshot": res = screenshot(c, p, id); break;
                case "ui_snapshot": res = uiSnapshot(); break;
                case "ui_click": res = uiResult(FurqonAccessibilityService.click(prm.optInt("index", -1), prm.optString("text", "")), "Bosildi"); break;
                case "ui_type": res = uiResult(FurqonAccessibilityService.type(prm.optString("text", ""), prm.optBoolean("submit", false)), "Yozildi"); break;
                case "ui_tap": res = FurqonAccessibilityService.tapAt(prm.optInt("x"), prm.optInt("y")) ? new String[] {"done", "Bosildi"} : new String[] {"failed", "Bosilmadi"}; break;
                case "ui_swipe": res = FurqonAccessibilityService.swipe(prm.optInt("x1"), prm.optInt("y1"), prm.optInt("x2"), prm.optInt("y2")) ? new String[] {"done", "Surildi"} : new String[] {"failed", "Surilmadi"}; break;
                case "volume": res = volume(c, prm.optInt("level", -1)); break;
                case "flashlight": res = flashlight(c, prm.optBoolean("on", true)); break;
                case "battery": res = battery(c); break;
                case "ui_scroll": res = uiResult(FurqonAccessibilityService.scroll("down".equals(prm.optString("dir", "down"))), "Aylantirildi"); break;
                default: res = new String[] {"denied", "Qo'llanmaydi"};
            }
        } catch (Exception e) {
            res = new String[] {"failed", "Xato: " + e.getClass().getSimpleName()};
        }
        AppLog.add(c, "Buyruq #" + id + " " + action + " -> " + res[0] + ": " + res[1]);
        if (!"skip".equals(res[0])) report(p, id, res[0], res[1]);
        return "done".equals(res[0]);
    }

    private static void report(Prefs p, long id, String status, String text) {
        try {
            Api.post(p, "/api/v1/commands/" + id + "/result",
                new JSONObject().put("status", status).put("text", ControlLogic.clipRaw(text, 6000)));
        } catch (Exception ignored) { }
    }

    // ---------- ilova / havola / xarita ----------

    /**
     * Fonda boshqa ilova ochish Android 10+ da cheklangan: «Boshqa ilovalar ustida ko'rsatish» ruxsati yoki ochiq oyna kerak.
     * Shuning uchun ikki yo'l: (1) ruxsat bo'lsa to'g'ridan-to'g'ri ochishga urinamiz, (2) har doim bosiladigan
     * bildirishnoma ham chiqaramiz (u cheklovga tushmaydi). Natija matni qaysi yo'l ishlaganini ochiq aytadi.
     */
    private static String[] launch(Context c, Intent i, String label, int notifId) {
        i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
        PendingIntent tap = PendingIntent.getActivity(c, notifId, i, PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT);
        boolean direct = Perms.overlay(c) || FurqonAccessibilityService.connected;
        boolean tried = false;
        if (FurqonAccessibilityService.startFromService(new Intent(i))) {
            return new String[] {"done", label + " ochildi"};       // ishonch oynasi/xizmat orqali: bildirishnomasiz
        }
        if (direct) {
            try {
                c.startActivity(i);
                tried = true;
            } catch (RuntimeException ignored) { }
        }
        NotificationHelper.showCommand(c, "FURQON: " + label, "Ochish uchun bosing", tap, notifId);
        if (tried) return new String[] {"done", label + ": ochishga urindim va bildirishnoma ham qoldirdim"};
        return new String[] {"done", label + ": fonda ochish cheklangan, bildirishnoma qoldirdim (telefonda bosing). "
            + "To'g'ridan-to'g'ri ochilishi uchun ilovada «Boshqa ilovalar ustida ko'rsatish» ruxsatini bering."};
    }

    private static String[] openApp(Context c, String app) {
        String bad = ControlLogic.checkApp(app);
        if (bad != null) return new String[] {"denied", bad};
        String pkg = AppLauncher.find(c, app);
        if (pkg == null) return new String[] {"failed", "'" + app + "' ilovasi topilmadi"};
        Intent i = c.getPackageManager().getLaunchIntentForPackage(pkg);
        if (i == null) return new String[] {"failed", "'" + app + "' ochib bo'lmaydi"};
        return launch(c, i, app, 7100 + (pkg.hashCode() & 0xff));
    }

    private static String[] openUrl(Context c, String url) {
        String bad = ControlLogic.checkUrl(url);
        if (bad != null) return new String[] {"denied", bad};
        Intent i = new Intent(Intent.ACTION_VIEW, Uri.parse(url.trim())).addCategory(Intent.CATEGORY_BROWSABLE);
        return launch(c, i, "havola", 7400);
    }

    private static String[] openMaps(Context c, JSONObject prm) {
        String lat = prm.has("lat") ? String.valueOf(prm.optDouble("lat")) : "";
        String lng = prm.has("lng") ? String.valueOf(prm.optDouble("lng")) : "";
        String q = prm.optString("query", "");
        String bad = ControlLogic.checkMaps(q, lat, lng);
        if (bad != null) return new String[] {"denied", bad};
        Intent i = new Intent(Intent.ACTION_VIEW, Uri.parse(ControlLogic.mapsUri(q, lat, lng)));
        if (c.getPackageManager().getLaunchIntentForPackage("com.google.android.apps.maps") != null) {
            i.setPackage("com.google.android.apps.maps");
        }
        return launch(c, i, "Xarita", 7401);
    }

    private static String[] showMessage(Context c, long id, String text) {
        String bad = ControlLogic.checkText(text);
        if (bad != null) return new String[] {"denied", bad};
        NotificationHelper.showCommand(c, "FURQON", ControlLogic.clipText(text, 200), NotificationHelper.openApp(c), (int) (7500 + (id % 400)));
        return new String[] {"done", "Xabar ko'rsatildi"};
    }

    private static String[] volume(Context c, int level) {
        android.media.AudioManager am = (android.media.AudioManager) c.getSystemService(Context.AUDIO_SERVICE);
        int max = am.getStreamMaxVolume(android.media.AudioManager.STREAM_MUSIC);
        if (level >= 0) am.setStreamVolume(android.media.AudioManager.STREAM_MUSIC, Math.round(max * Math.min(level, 100) / 100f), 0);
        int cur = am.getStreamVolume(android.media.AudioManager.STREAM_MUSIC);
        return new String[] {"done", "Ovoz: " + Math.round(cur * 100f / Math.max(max, 1)) + "%"};
    }

    private static String[] flashlight(Context c, boolean on) {
        try {
            android.hardware.camera2.CameraManager cm = (android.hardware.camera2.CameraManager) c.getSystemService(Context.CAMERA_SERVICE);
            for (String id : cm.getCameraIdList()) {
                Boolean f = cm.getCameraCharacteristics(id).get(android.hardware.camera2.CameraCharacteristics.FLASH_INFO_AVAILABLE);
                if (f != null && f) {
                    cm.setTorchMode(id, on);
                    return new String[] {"done", on ? "Chiroq yoqildi" : "Chiroq o'chirildi"};
                }
            }
            return new String[] {"failed", "Chiroq yo'q"};
        } catch (Exception e) {
            return new String[] {"failed", "Chiroq: " + e.getClass().getSimpleName()};
        }
    }

    private static String[] battery(Context c) {
        Intent b = c.registerReceiver(null, new android.content.IntentFilter(Intent.ACTION_BATTERY_CHANGED));
        if (b == null) return new String[] {"failed", "Batareya o'qilmadi"};
        int lvl = b.getIntExtra(android.os.BatteryManager.EXTRA_LEVEL, -1), sc = b.getIntExtra(android.os.BatteryManager.EXTRA_SCALE, 100);
        int st = b.getIntExtra(android.os.BatteryManager.EXTRA_STATUS, -1);
        boolean ch = st == android.os.BatteryManager.BATTERY_STATUS_CHARGING || st == android.os.BatteryManager.BATTERY_STATUS_FULL;
        return new String[] {"done", "Batareya " + Math.round(lvl * 100f / sc) + "%" + (ch ? ", quvvatlanyapti" : "")};
    }

    private static String[] uiSnapshot() {
        String t = FurqonAccessibilityService.snapshot();
        if (t == null) return new String[] {"failed", "Maxsus imkoniyatlar yoqilmagan"};
        if (t.isEmpty()) return new String[] {"failed", "Ekran o'qilmadi (qulf yoki himoyalangan oyna)"};
        return new String[] {"done", t};
    }

    private static String[] uiResult(String err, String ok) {
        return err.isEmpty() ? new String[] {"done", ok} : new String[] {"failed", err};
    }

    // ---------- holat ----------
    private static String[] status(Context c) {
        StringBuilder sb = new StringBuilder();
        Intent b = c.registerReceiver(null, new IntentFilter(Intent.ACTION_BATTERY_CHANGED));
        if (b != null) {
            int level = b.getIntExtra(BatteryManager.EXTRA_LEVEL, -1);
            int scale = b.getIntExtra(BatteryManager.EXTRA_SCALE, 100);
            int st = b.getIntExtra(BatteryManager.EXTRA_STATUS, -1);
            boolean charging = st == BatteryManager.BATTERY_STATUS_CHARGING || st == BatteryManager.BATTERY_STATUS_FULL;
            if (level >= 0 && scale > 0) sb.append("Batareya ").append(level * 100 / scale).append("%").append(charging ? " (zaryadda)" : "");
        }
        String net = "internet yo'q";
        try {
            ConnectivityManager cm = c.getSystemService(ConnectivityManager.class);
            Network n = cm.getActiveNetwork();
            NetworkCapabilities nc = n == null ? null : cm.getNetworkCapabilities(n);
            if (nc != null) {
                if (nc.hasTransport(NetworkCapabilities.TRANSPORT_WIFI)) net = "Wi-Fi";
                else if (nc.hasTransport(NetworkCapabilities.TRANSPORT_CELLULAR)) net = "mobil internet";
                else net = "boshqa tarmoq";
            }
        } catch (Exception ignored) { }
        sb.append(sb.length() > 0 ? ", " : "").append(net);
        PowerManager pm = c.getSystemService(PowerManager.class);
        sb.append(", ekran ").append(pm != null && pm.isInteractive() ? "yoniq" : "o'chiq");
        sb.append(", Android ").append(Build.VERSION.RELEASE).append(", ").append(Build.MODEL);
        sb.append(FurqonAccessibilityService.canScreenshot() ? ", ekran rasmiga tayyor" : ", ekran rasmiga tayyor emas");
        return new String[] {"done", sb.toString()};
    }

    private static String[] global(int action, String okText) {
        if (!FurqonAccessibilityService.connected) {
            return new String[] {"failed", "Maxsus imkoniyatlar yoqilmagan (ilovada yoqing)"};
        }
        return FurqonAccessibilityService.global(action) ? new String[] {"done", okText} : new String[] {"failed", "Bajarilmadi"};
    }

    // ---------- ekran rasmi ----------
    private static String[] screenshot(Context c, Prefs p, long id) {
        if (!FurqonAccessibilityService.canScreenshot()) {
            return new String[] {"failed", "Ekran rasmi mavjud emas: Maxsus imkoniyatlar yoqilmagan yoki Android 11 dan past"};
        }
        final byte[][] box = new byte[1][];
        final String[] err = {""};
        final CountDownLatch latch = new CountDownLatch(1);
        FurqonAccessibilityService.screenshot((jpeg, e) -> {
            box[0] = jpeg;
            err[0] = e == null ? "" : e;
            latch.countDown();
        });
        try {
            if (!latch.await(12, TimeUnit.SECONDS)) return new String[] {"failed", "Ekran rasmi vaqtida olinmadi"};
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
            return new String[] {"failed", "To'xtatildi"};
        }
        if (box[0] == null) return new String[] {"failed", err[0].isEmpty() ? "Rasm olinmadi" : err[0]};
        Api.Result r = Api.postBytes(p, "/api/v1/commands/" + id + "/screenshot", box[0], "image/jpeg");
        box[0] = null;
        if (r.ok()) return new String[] {"skip", "yuborildi"};         // server natijani o'zi yozadi (rasm Telegramga ketadi)
        return new String[] {"failed", "Rasm yuborilmadi: " + (r.serverError().isEmpty() ? "HTTP " + r.code : r.serverError())};
    }
}
