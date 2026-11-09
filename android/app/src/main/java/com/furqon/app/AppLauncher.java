package com.furqon.app;

import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.content.pm.ResolveInfo;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;

/** Boshqa ilovalarni ochish. Nom bo'yicha (masalan "youtube") yoki o'rnatilgan ilovalar ro'yxatidan qidiradi. */
final class AppLauncher {
    private static final Map<String, String> KNOWN = new HashMap<>();

    static {
        KNOWN.put("youtube", "com.google.android.youtube");
        KNOWN.put("telegram", "org.telegram.messenger");
        KNOWN.put("instagram", "com.instagram.android");
        KNOWN.put("whatsapp", "com.whatsapp");
        KNOWN.put("chrome", "com.android.chrome");
        KNOWN.put("spotify", "com.spotify.music");
        KNOWN.put("gmail", "com.google.android.gm");
        KNOWN.put("maps", "com.google.android.apps.maps");
        // o'zbekcha aytilishi / ovoz tanish yozuvi
        KNOWN.put("yutub", "com.google.android.youtube");
        KNOWN.put("yutube", "com.google.android.youtube");
        KNOWN.put("teligram", "org.telegram.messenger");
        KNOWN.put("telegramm", "org.telegram.messenger");
        KNOWN.put("vatsap", "com.whatsapp");
        KNOWN.put("vatsapp", "com.whatsapp");
        KNOWN.put("votsap", "com.whatsapp");
        KNOWN.put("insta", "com.instagram.android");
        KNOWN.put("xrom", "com.android.chrome");
        KNOWN.put("hrom", "com.android.chrome");
    }

    private AppLauncher() {}

    /** Ilova paketini topadi, topilmasa null. */
    static String find(Context c, String query) {
        String q = query == null ? "" : query.toLowerCase(Locale.ROOT).trim();
        if (q.isEmpty()) return null;
        PackageManager pm = c.getPackageManager();
        String known = KNOWN.get(q);
        if (known != null && pm.getLaunchIntentForPackage(known) != null) return known;
        Intent main = new Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER);
        List<ResolveInfo> apps = pm.queryIntentActivities(main, 0);
        for (ResolveInfo ri : apps) {
            String label = String.valueOf(ri.loadLabel(pm)).toLowerCase(Locale.ROOT);
            if (label.equals(q)) return ri.activityInfo.packageName;
        }
        for (ResolveInfo ri : apps) {
            String label = String.valueOf(ri.loadLabel(pm)).toLowerCase(Locale.ROOT);
            if (label.contains(q)) return ri.activityInfo.packageName;
        }
        // ovoz tanish biroz adashgan bo'lsa ("teligram"), eng yaqin nomni olamiz (noaniq bo'lsa ochmaymiz)
        List<String> labels = new ArrayList<>();
        for (ResolveInfo ri : apps) labels.add(String.valueOf(ri.loadLabel(pm)));
        int i = VoiceLogic.bestMatch(q, labels);
        if (i >= 0) return apps.get(i).activityInfo.packageName;
        return null;
    }

    /** Ilovani ochadi. Natija matni qaytadi. */
    static String launch(Context c, String query) {
        String pkg = find(c, query);
        if (pkg == null) return "'" + query + "' ilovasi topilmadi";
        Intent i = c.getPackageManager().getLaunchIntentForPackage(pkg);
        if (i == null) return "'" + query + "' ochib bo'lmaydi";
        i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
        try {
            c.startActivity(i);
            return "Ochildi: " + pkg;
        } catch (RuntimeException e) {
            return "Ochilmadi: " + e.getClass().getSimpleName();
        }
    }
}
