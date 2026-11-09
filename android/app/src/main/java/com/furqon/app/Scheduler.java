package com.furqon.app;

import android.app.AlarmManager;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.net.Uri;
import android.os.Build;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.time.Instant;
import java.time.ZoneId;
import java.time.ZonedDateTime;
import java.util.ArrayList;
import java.util.List;

/**
 * Budilnik va eslatmalarni telefonning O'ZIDA o'rnatadi (AlarmManager). Internet yoki push bo'lmasa ham jiringlaydi.
 * Jadval Prefs'da saqlanadi, shuning uchun telefon qayta yoqilganda tiklanadi.
 */
final class Scheduler {
    static final String ACTION_FIRE = "com.furqon.app.FIRE";
    private static final Object LOCK = new Object();

    private Scheduler() {}

    static ZoneId zone(Context c) {
        try {
            return ZoneId.of(Prefs.of(c).tz());
        } catch (Exception e) {
            return ZoneId.systemDefault();
        }
    }

    // ================= saqlash =================
    private static JSONObject toJson(ScheduleItem it) throws JSONException {
        return new JSONObject().put("key", it.key).put("kind", it.kind).put("sid", it.serverId)
            .put("title", it.title).put("body", it.body).put("prio", it.priority).put("rep", it.repeat)
            .put("h", it.hour).put("m", it.minute).put("snz", it.snoozeMin).put("t", it.triggerMs);
    }

    private static ScheduleItem fromJson(JSONObject o) {
        ScheduleItem it = new ScheduleItem();
        it.key = o.optString("key"); it.kind = o.optString("kind", ScheduleItem.REMINDER);
        it.serverId = o.optLong("sid"); it.title = o.optString("title"); it.body = o.optString("body");
        it.priority = o.optString("prio", "normal"); it.repeat = o.optString("rep");
        it.hour = o.optInt("h"); it.minute = o.optInt("m"); it.snoozeMin = o.optInt("snz", 5);
        it.triggerMs = o.optLong("t");
        return it;
    }

    static List<ScheduleItem> load(Context c) {
        List<ScheduleItem> out = new ArrayList<>();
        try {
            JSONArray a = new JSONArray(Prefs.of(c).schedule());
            for (int i = 0; i < a.length(); i++) out.add(fromJson(a.getJSONObject(i)));
        } catch (JSONException ignored) { }
        return out;
    }

    static void save(Context c, List<ScheduleItem> items) {
        JSONArray a = new JSONArray();
        try {
            for (ScheduleItem it : items) a.put(toJson(it));
        } catch (JSONException ignored) { }
        Prefs.of(c).setSchedule(a.toString());
    }

    // ================= server holatini qo'llash =================
    /** Serverdan kelgan /sync javobini telefonga o'rnatadi. O'rnatilganlar soni qaytadi. */
    static int applySnapshot(Context c, JSONObject snap) throws JSONException {
        ZoneId z = zone(c);
        List<ScheduleItem> items = new ArrayList<>();

        JSONArray alarms = snap.optJSONArray("alarms");
        for (int i = 0; alarms != null && i < alarms.length(); i++) {
            JSONObject a = alarms.getJSONObject(i);
            String next = a.optString("next_fire", "");
            if (next.isEmpty()) continue;
            ScheduleItem it = new ScheduleItem();
            it.kind = ScheduleItem.ALARM;
            it.key = "alarm:" + a.getLong("id");
            it.hour = a.getInt("hour");
            it.minute = a.getInt("minute");
            String label = a.optString("label", "");
            it.title = label.isEmpty() ? String.format(java.util.Locale.US, "Budilnik %02d:%02d", it.hour, it.minute) : label;
            it.repeat = a.optString("repeat", "");
            it.snoozeMin = a.optInt("snooze_min", 5);
            it.priority = "high";
            it.triggerMs = Instant.parse(next).toEpochMilli();
            items.add(it);
        }

        JSONArray rems = snap.optJSONArray("reminders");
        for (int i = 0; rems != null && i < rems.length(); i++) {
            JSONObject r = rems.getJSONObject(i);
            ScheduleItem it = new ScheduleItem();
            it.kind = ScheduleItem.REMINDER;
            it.serverId = r.getLong("id");
            it.title = r.optString("title");
            it.body = r.optString("body");
            it.priority = r.optString("priority", "normal");
            it.repeat = r.optString("repeat", "");
            it.triggerMs = Instant.parse(r.getString("due")).toEpochMilli();
            ZonedDateTime local = Instant.ofEpochMilli(it.triggerMs).atZone(z);
            it.hour = local.getHour();
            it.minute = local.getMinute();
            it.key = ScheduleItem.reminderKey(it.title, it.triggerMs);
            items.add(it);
        }

        synchronized (LOCK) {
            // eskilarini bekor qilamiz (snooze qilinganlar ham ro'yxatda qoladi, ularni saqlab qolamiz)
            List<ScheduleItem> old = load(c);
            List<ScheduleItem> keep = new ArrayList<>();
            for (ScheduleItem o : old) {
                if (o.key.startsWith("snz:") && o.triggerMs > System.currentTimeMillis()) keep.add(o);
                else cancel(c, o);
            }
            items.addAll(keep);
            for (ScheduleItem it : items) scheduleOne(c, it);
            save(c, items);
        }
        return items.size();
    }

    /** Qayta yoqilgandan keyin saqlangan jadvalni tiklash. */
    static void rescheduleFromStore(Context c) {
        synchronized (LOCK) {
            List<ScheduleItem> items = load(c);
            List<ScheduleItem> kept = new ArrayList<>();
            for (ScheduleItem it : items) {
                if (scheduleOne(c, it)) kept.add(it);
            }
            save(c, kept);
            AppLog.add(c, "Jadval tiklandi: " + kept.size() + " ta");
        }
    }

    /** Bitta elementni qo'shadi (snooze, sinov) va saqlaydi. */
    static void addAndSchedule(Context c, ScheduleItem it) {
        synchronized (LOCK) {
            List<ScheduleItem> items = load(c);
            items.removeIf(x -> x.key.equals(it.key));
            if (scheduleOne(c, it)) items.add(it);
            save(c, items);
        }
    }

    /** Signal berganidan keyin: takrorlanuvchini keyingisiga o'tkazadi, bir martalikni o'chiradi. */
    static void afterFired(Context c, String key) {
        synchronized (LOCK) {
            List<ScheduleItem> items = load(c);
            List<ScheduleItem> out = new ArrayList<>();
            long now = System.currentTimeMillis();
            for (ScheduleItem it : items) {
                if (!it.key.equals(key)) { out.add(it); continue; }
                if (it.repeat.isEmpty()) continue;
                long next = Recurrence.nextFor(it, Math.max(now, it.triggerMs), zone(c));
                if (next < 0) continue;
                it.triggerMs = next;
                if (it.kind.equals(ScheduleItem.REMINDER)) it.key = ScheduleItem.reminderKey(it.title, next);
                cancel(c, it);
                if (scheduleOne(c, it)) out.add(it);
            }
            save(c, out);
        }
    }

    static List<ScheduleItem> upcoming(Context c) {
        List<ScheduleItem> items = load(c);
        items.sort((a, b) -> Long.compare(a.triggerMs, b.triggerMs));
        return items;
    }

    // ================= AlarmManager =================
    private static PendingIntent firePi(Context c, ScheduleItem it, boolean create) {
        Intent i = new Intent(c, AlarmReceiver.class).setAction(ACTION_FIRE)
            .setData(Uri.parse("furqon://fire/" + it.requestCode()));
        if (create) {
            i.putExtra("key", it.key).putExtra("kind", it.kind).putExtra("sid", it.serverId)
                .putExtra("title", it.title).putExtra("body", it.body).putExtra("prio", it.priority)
                .putExtra("snz", it.snoozeMin).putExtra("t", it.triggerMs);
        }
        int flags = PendingIntent.FLAG_IMMUTABLE | (create ? PendingIntent.FLAG_UPDATE_CURRENT : PendingIntent.FLAG_NO_CREATE);
        return PendingIntent.getBroadcast(c, it.requestCode(), i, flags);
    }

    static void cancel(Context c, ScheduleItem it) {
        PendingIntent pi = firePi(c, it, false);
        if (pi != null) {
            AlarmManager am = (AlarmManager) c.getSystemService(Context.ALARM_SERVICE);
            am.cancel(pi);
            pi.cancel();
        }
    }

    /** true qaytarsa, element jadvalda qoladi. Vaqti o'tib ketgan bo'lsa tasniflanadi (Recurrence.classify). */
    private static boolean scheduleOne(Context c, ScheduleItem it) {
        long now = System.currentTimeMillis();
        long when = it.triggerMs;
        switch (Recurrence.classify(it, now)) {
            case Recurrence.DROP:
                return false;
            case Recurrence.FIRE_NOW:
                when = now + 2000;
                it.triggerMs = when;
                break;
            case Recurrence.ADVANCE: {
                long next = Recurrence.nextFor(it, now, zone(c));
                if (next < 0) return false;
                when = next;
                it.triggerMs = next;
                if (it.kind.equals(ScheduleItem.REMINDER)) it.key = ScheduleItem.reminderKey(it.title, next);
                break;
            }
            default:
                break;
        }

        AlarmManager am = (AlarmManager) c.getSystemService(Context.ALARM_SERVICE);
        PendingIntent pi = firePi(c, it, true);
        boolean canExact = Build.VERSION.SDK_INT < 31 || am.canScheduleExactAlarms();
        try {
            if (!canExact) {
                am.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, when, pi);
                AppLog.add(c, "DIQQAT: aniq budilnik ruxsati yo'q, '" + it.title + "' taxminiy vaqtda jiringlaydi");
            } else if (it.isAlarm()) {
                PendingIntent show = PendingIntent.getActivity(c, 0, new Intent(c, HomeActivity.class),
                    PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT);
                am.setAlarmClock(new AlarmManager.AlarmClockInfo(when, show), pi);
            } else {
                am.setExactAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, when, pi);
            }
        } catch (SecurityException e) {
            am.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, when, pi);
            AppLog.add(c, "Aniq budilnik rad etildi (" + it.title + "), taxminiy rejimda");
        }
        return true;
    }
}
