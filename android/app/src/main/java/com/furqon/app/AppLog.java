package com.furqon.app;

import android.content.Context;
import android.content.SharedPreferences;

import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.Locale;

/** Kichik jurnal (oxirgi 80 qator). Test markazida ko'rsatiladi: nima ishlayotgani va nima ishlamayotgani. */
final class AppLog {
    private static final Object LOCK = new Object();
    private static final int MAX = 80;

    private AppLog() {}

    static void add(Context c, String msg) {
        android.util.Log.i("FURQON", msg);
        synchronized (LOCK) {
            SharedPreferences sp = c.getApplicationContext().getSharedPreferences("furqon_log", Context.MODE_PRIVATE);
            String line = new SimpleDateFormat("dd.MM HH:mm:ss", Locale.US).format(new Date()) + "  " + msg;
            String old = sp.getString("log", "");
            String[] lines = old.isEmpty() ? new String[0] : old.split("\n");
            StringBuilder sb = new StringBuilder();
            int start = Math.max(0, lines.length - (MAX - 1));
            for (int i = start; i < lines.length; i++) sb.append(lines[i]).append('\n');
            sb.append(line);
            sp.edit().putString("log", sb.toString()).apply();
        }
    }

    static String dump(Context c) {
        synchronized (LOCK) {
            String s = c.getApplicationContext().getSharedPreferences("furqon_log", Context.MODE_PRIVATE)
                .getString("log", "");
            if (s.isEmpty()) return "(jurnal bo'sh)";
            String[] lines = s.split("\n");
            StringBuilder sb = new StringBuilder();
            for (int i = lines.length - 1; i >= 0; i--) sb.append(lines[i]).append('\n');
            return sb.toString().trim();
        }
    }

    static void clear(Context c) {
        synchronized (LOCK) {
            c.getApplicationContext().getSharedPreferences("furqon_log", Context.MODE_PRIVATE).edit().clear().apply();
        }
    }
}
