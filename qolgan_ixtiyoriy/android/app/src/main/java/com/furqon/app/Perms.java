package com.furqon.app;

import android.Manifest;
import android.app.Activity;
import android.app.AlarmManager;
import android.app.NotificationManager;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.net.Uri;
import android.os.Build;
import android.os.PowerManager;
import android.provider.Settings;

import org.json.JSONException;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.List;

/** Ruxsatlar: holatini tekshirish va so'rash (oddiy tizim oynasi yoki tegishli sozlama sahifasi). */
final class Perms {
    static final int REQ_RUNTIME = 501;

    static final String NOTIFICATIONS = "notifications";
    static final String EXACT_ALARM = "exact_alarm";
    static final String BATTERY = "battery_unrestricted";
    static final String FULL_SCREEN = "full_screen";
    static final String OVERLAY = "overlay";
    static final String ACCESSIBILITY = "accessibility";
    static final String MICROPHONE = "microphone";
    static final String USAGE = "usage_stats";

    private Perms() {}

    static final class Item {
        final String key, title, why;
        final boolean required, ok;

        Item(String key, String title, String why, boolean required, boolean ok) {
            this.key = key; this.title = title; this.why = why; this.required = required; this.ok = ok;
        }
    }

    // ================= holat =================
    static boolean notifications(Context c) {
        if (Build.VERSION.SDK_INT >= 33
            && c.checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
            return false;
        }
        return c.getSystemService(NotificationManager.class).areNotificationsEnabled();
    }

    static boolean exactAlarm(Context c) {
        if (Build.VERSION.SDK_INT < 31) return true;
        return ((AlarmManager) c.getSystemService(Context.ALARM_SERVICE)).canScheduleExactAlarms();
    }

    static boolean battery(Context c) {
        PowerManager pm = (PowerManager) c.getSystemService(Context.POWER_SERVICE);
        return pm.isIgnoringBatteryOptimizations(c.getPackageName());
    }

    static boolean fullScreen(Context c) {
        if (Build.VERSION.SDK_INT < 34) return true;
        return c.getSystemService(NotificationManager.class).canUseFullScreenIntent();
    }

    static boolean overlay(Context c) {
        return Settings.canDrawOverlays(c);
    }

    static boolean accessibility(Context c) {
        String enabled = Settings.Secure.getString(c.getContentResolver(), Settings.Secure.ENABLED_ACCESSIBILITY_SERVICES);
        if (enabled == null) return false;
        ComponentName cn = new ComponentName(c, FurqonAccessibilityService.class);
        return enabled.contains(cn.flattenToString()) || enabled.contains(cn.flattenToShortString());
    }

    static boolean microphone(Context c) {
        return c.checkSelfPermission(Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED;
    }

    static boolean usage(Context c) {
        return UsageTracker.granted(c);
    }

    static boolean isGranted(Context c, String key) {
        switch (key) {
            case NOTIFICATIONS: return notifications(c);
            case EXACT_ALARM: return exactAlarm(c);
            case BATTERY: return battery(c);
            case FULL_SCREEN: return fullScreen(c);
            case OVERLAY: return overlay(c);
            case ACCESSIBILITY: return accessibility(c);
            case MICROPHONE: return microphone(c);
            case USAGE: return usage(c);
            default: return false;
        }
    }

    static List<Item> items(Context c) {
        List<Item> l = new ArrayList<>();
        l.add(new Item(NOTIFICATIONS, "Bildirishnomalar",
            "Eslatmalar va xabarlar ko'rinishi uchun.", true, notifications(c)));
        l.add(new Item(EXACT_ALARM, "Aniq budilnik",
            "Budilnik va eslatma aynan belgilangan daqiqada ishlashi uchun.", true, exactAlarm(c)));
        l.add(new Item(BATTERY, "Fonda ishlash (batareya cheklovsiz)",
            "Telefon uxlab qolganda ham signal o'tkazib yuborilmasligi uchun.", true, battery(c)));
        l.add(new Item(FULL_SCREEN, "To'liq ekran budilnik",
            "Qulflangan ekranda budilnik oynasi chiqishi uchun.", false, fullScreen(c)));
        l.add(new Item(OVERLAY, "Boshqa ilovalar ustida ko'rsatish",
            "Fonda turib boshqa ilovani (masalan YouTube) ochish va budilnik oynasi uchun.", false, overlay(c)));
        l.add(new Item(ACCESSIBILITY, "Boshqa ilovalarni boshqarish",
            "Ekran rasmi, «Bosh ekran» va «Orqaga» buyruqlari uchun. Ekran mazmunini o'qimaydi. Faqat qo'lda yoqiladi.", false, accessibility(c)));
        l.add(new Item(USAGE, "Ilovalar kuzatuvi (foydalanish statistikasi)",
            "Faqat o'zingiz tanlagan ilovalarning (Grow Up, Discipline...) qancha vaqt ishlatilganini ko'radi. Ichidagi mazmunni o'qimaydi.", false, usage(c)));
        l.add(new Item(MICROPHONE, "Mikrofon",
            "Ovozli buyruqlar uchun (9-bosqich).", false, microphone(c)));
        return l;
    }

    /** Serverga yuboriladigan holat: /devices buyrug'ida ko'rinadi. */
    static JSONObject caps(Context c) {
        JSONObject o = new JSONObject();
        try {
            o.put(NOTIFICATIONS, notifications(c)).put(EXACT_ALARM, exactAlarm(c)).put(BATTERY, battery(c))
                .put(FULL_SCREEN, fullScreen(c)).put(OVERLAY, overlay(c)).put(ACCESSIBILITY, accessibility(c))
                .put(MICROPHONE, microphone(c)).put(USAGE, usage(c))
                .put("control", Prefs.of(c).controlEnabled())
                .put("screenshot", FurqonAccessibilityService.canScreenshot());
        } catch (JSONException ignored) { }
        return o;
    }

    // ================= so'rash =================
    private static SharedPreferences asked(Context c) {
        return c.getSharedPreferences("furqon_asked", Context.MODE_PRIVATE);
    }

    private static Intent pkgUri(String action, Context c) {
        return new Intent(action, Uri.parse("package:" + c.getPackageName()));
    }

    private static void open(Activity a, Intent i, Intent fallback) {
        try {
            a.startActivity(i);
        } catch (RuntimeException e) {
            try {
                a.startActivity(fallback);
            } catch (RuntimeException e2) {
                AppLog.add(a, "Sozlama sahifasi ochilmadi: " + e2.getClass().getSimpleName());
            }
        }
    }

    /** Ruxsatni so'raydi: oddiy dialog bo'lsa dialog, aks holda tegishli sozlama sahifasini ochadi. */
    static void request(Activity a, String key) {
        Intent details = pkgUri(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, a);
        switch (key) {
            case NOTIFICATIONS: {
                boolean asked = asked(a).getBoolean(NOTIFICATIONS, false);
                if (Build.VERSION.SDK_INT >= 33 && !asked
                    && a.checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
                    asked(a).edit().putBoolean(NOTIFICATIONS, true).apply();
                    a.requestPermissions(new String[]{Manifest.permission.POST_NOTIFICATIONS}, REQ_RUNTIME);
                } else {
                    Intent i = new Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS)
                        .putExtra(Settings.EXTRA_APP_PACKAGE, a.getPackageName());
                    open(a, i, details);
                }
                break;
            }
            case MICROPHONE: {
                boolean asked = asked(a).getBoolean(MICROPHONE, false);
                if (!asked) {
                    asked(a).edit().putBoolean(MICROPHONE, true).apply();
                    a.requestPermissions(new String[]{Manifest.permission.RECORD_AUDIO}, REQ_RUNTIME);
                } else {
                    open(a, details, details);
                }
                break;
            }
            case EXACT_ALARM:
                if (Build.VERSION.SDK_INT >= 31) open(a, pkgUri(Settings.ACTION_REQUEST_SCHEDULE_EXACT_ALARM, a), details);
                break;
            case BATTERY:
                open(a, pkgUri(Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS, a),
                    new Intent(Settings.ACTION_IGNORE_BATTERY_OPTIMIZATION_SETTINGS));
                break;
            case FULL_SCREEN:
                if (Build.VERSION.SDK_INT >= 34) open(a, pkgUri(Settings.ACTION_MANAGE_APP_USE_FULL_SCREEN_INTENT, a), details);
                break;
            case OVERLAY:
                open(a, pkgUri(Settings.ACTION_MANAGE_OVERLAY_PERMISSION, a), details);
                break;
            case ACCESSIBILITY:
                open(a, new Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS), details);
                break;
            case USAGE:
                open(a, new Intent(Settings.ACTION_USAGE_ACCESS_SETTINGS), details);
                break;
            default:
                break;
        }
    }

    /** Ishlab chiqaruvchining avto-ishga tushirish sahifasini ochishga urinadi. */
    static void openAutostart(Activity a) {
        String family = OemGuide.family(Build.MANUFACTURER);
        for (String[] cand : OemGuide.autostartCandidates(family)) {
            try {
                a.startActivity(new Intent().setComponent(new ComponentName(cand[0], cand[1])));
                return;
            } catch (RuntimeException ignored) { }
        }
        open(a, pkgUri(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, a), new Intent(Settings.ACTION_SETTINGS));
    }
}
