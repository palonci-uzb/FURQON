package com.furqon.app;

import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.graphics.drawable.Drawable;
import android.net.Uri;

import org.json.JSONArray;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.List;

/** Serverdagi «kuzatiladigan ilovalar» ro'yxati (/apps buyrug'i bilan boshqariladi). Oflayn uchun keshlanadi. */
final class AppRegistry {
    private AppRegistry() {}

    static final class Entry {
        String label = "", pkg = "", url = "";
        boolean watch = true, launch = true;
    }

    private static SharedPreferences sp(Context c) {
        return c.getSharedPreferences("furqon_registry", Context.MODE_PRIVATE);
    }

    /** Bloklaydi: orqa oqimdan chaqiring. true = yangilandi. */
    static boolean fetch(Context c) {
        Prefs p = Prefs.of(c);
        if (!p.paired()) return false;
        Api.Result r = Api.get(p, "/api/v1/registry");
        if (!r.ok()) return false;
        JSONArray a = r.json.optJSONArray("apps");
        sp(c).edit().putString("apps", a == null ? "[]" : a.toString()).apply();
        return true;
    }

    static List<Entry> cached(Context c) {
        List<Entry> out = new ArrayList<>();
        try {
            JSONArray a = new JSONArray(sp(c).getString("apps", "[]"));
            for (int i = 0; i < a.length(); i++) {
                JSONObject o = a.getJSONObject(i);
                Entry e = new Entry();
                e.label = o.optString("label");
                e.pkg = o.optString("package");
                e.url = o.optString("url");
                e.watch = o.optInt("watch", 1) == 1;
                e.launch = o.optInt("launch", 1) == 1;
                if (!e.label.isEmpty()) out.add(e);
            }
        } catch (Exception ignored) { /* bo'sh ro'yxat */ }
        return out;
    }

    static List<String> watchedPackages(Context c) {
        List<String> l = new ArrayList<>();
        for (Entry e : cached(c)) if (e.watch && !e.pkg.isEmpty()) l.add(e.pkg);
        return l;
    }

    static boolean installed(Context c, Entry e) {
        if (e.pkg.isEmpty()) return false;
        return c.getPackageManager().getLaunchIntentForPackage(e.pkg) != null;
    }

    /** Ilovaning haqiqiy ikonkasi (o'rnatilgan bo'lsa), aks holda null. */
    static Drawable icon(Context c, Entry e) {
        if (e.pkg.isEmpty()) return null;
        try {
            return c.getPackageManager().getApplicationIcon(e.pkg);
        } catch (PackageManager.NameNotFoundException ex) {
            return null;
        }
    }

    /** Ilovaning o'zini ishga tushiradi; o'rnatilmagan bo'lsa va havola bo'lsa, ilova ichidagi oynada ochadi. */
    static String open(Context c, Entry e) {
        if (!e.launch) return "Bu ilovani ochish o'chirilgan";
        if (installed(c, e)) {
            Intent i = c.getPackageManager().getLaunchIntentForPackage(e.pkg);
            i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            try {
                c.startActivity(i);
                return "";
            } catch (RuntimeException ex) {
                return "Ochilmadi: " + ex.getClass().getSimpleName();
            }
        }
        if (!e.url.isEmpty() && e.url.startsWith("https://")) {
            Intent i = new Intent(c, WebActivity.class).putExtra("url", e.url).putExtra("title", e.label)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            c.startActivity(i);
            return "";
        }
        if (!e.pkg.isEmpty()) {
            try {
                c.startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse("market://details?id=" + e.pkg)).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
                return "";
            } catch (RuntimeException ex) { /* do'kon yo'q */ }
        }
        return e.label + " telefonda o'rnatilmagan";
    }
}
