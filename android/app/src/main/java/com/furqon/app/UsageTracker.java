package com.furqon.app;

import android.app.AppOpsManager;
import android.app.usage.UsageEvents;
import android.app.usage.UsageStatsManager;
import android.content.Context;
import android.os.Process;

import org.json.JSONArray;
import org.json.JSONObject;

import java.text.SimpleDateFormat;
import java.util.ArrayList;
import java.util.Calendar;
import java.util.Date;
import java.util.List;
import java.util.Locale;
import java.util.Map;

/**
 * Faqat serverdagi ro'yxatda «kuzatiladi» deb belgilangan ilovalarning bugungi vaqtini va ochilishlar sonini yuboradi.
 * Ilova ichidagi mazmunni, ekranni, xabarlarni o'qimaydi. Maxsus ruxsat: Foydalanish statistikasi.
 */
final class UsageTracker {
    private UsageTracker() {}

    @SuppressWarnings("deprecation")
    static boolean granted(Context c) {
        AppOpsManager ops = (AppOpsManager) c.getSystemService(Context.APP_OPS_SERVICE);
        int mode = ops.checkOpNoThrow(AppOpsManager.OPSTR_GET_USAGE_STATS, Process.myUid(), c.getPackageName());
        return mode == AppOpsManager.MODE_ALLOWED;
    }

    /** Bloklaydi. Natija matni (jurnal uchun), bo'sh bo'lsa hech narsa yuborilmadi. */
    static String push(Context c, Prefs p) {
        if (!granted(c)) return "";
        List<String> watched = AppRegistry.watchedPackages(c);
        if (watched.isEmpty()) return "";
        Calendar cal = Calendar.getInstance();
        long now = cal.getTimeInMillis();
        cal.set(Calendar.HOUR_OF_DAY, 0); cal.set(Calendar.MINUTE, 0); cal.set(Calendar.SECOND, 0); cal.set(Calendar.MILLISECOND, 0);
        long dayStart = cal.getTimeInMillis();
        UsageStatsManager usm = (UsageStatsManager) c.getSystemService(Context.USAGE_STATS_SERVICE);
        if (usm == null) return "";
        UsageEvents events = usm.queryEvents(dayStart, now);
        List<UsageLogic.Ev> list = new ArrayList<>();
        UsageEvents.Event e = new UsageEvents.Event();
        while (events != null && events.hasNextEvent()) {
            events.getNextEvent(e);
            int t = e.getEventType();
            if (t == UsageEvents.Event.MOVE_TO_FOREGROUND) list.add(new UsageLogic.Ev(e.getPackageName(), 1, e.getTimeStamp()));
            else if (t == UsageEvents.Event.MOVE_TO_BACKGROUND) list.add(new UsageLogic.Ev(e.getPackageName(), 2, e.getTimeStamp()));
        }
        Map<String, UsageLogic.Stat> m = UsageLogic.compute(list, watched, dayStart, now);
        if (m.isEmpty()) return "";
        try {
            JSONArray items = new JSONArray();
            SimpleDateFormat iso = new SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ss", Locale.US);
            for (Map.Entry<String, UsageLogic.Stat> en : m.entrySet()) {
                UsageLogic.Stat s = en.getValue();
                items.put(new JSONObject().put("package", en.getKey()).put("seconds", Math.min(s.seconds(), 86400))
                    .put("opens", Math.min(s.opens, 5000)).put("last", s.last > 0 ? iso.format(new Date(s.last)) : ""));
            }
            String day = new SimpleDateFormat("yyyy-MM-dd", Locale.US).format(new Date(now));
            Api.Result r = Api.post(p, "/api/v1/usage", new JSONObject().put("day", day).put("items", items));
            return r.ok() ? "Statistika: " + r.json.optInt("saved") + " ta ilova" : "Statistika yuborilmadi";
        } catch (Exception ex) {
            return "Statistika xatosi: " + ex.getClass().getSimpleName();
        }
    }
}
