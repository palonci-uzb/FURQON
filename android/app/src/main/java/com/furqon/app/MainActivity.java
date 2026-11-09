package com.furqon.app;

import android.app.Activity;
import android.content.Intent;
import android.content.pm.PackageInfo;
import android.graphics.Color;
import android.os.Build;
import android.os.Bundle;
import android.text.InputType;
import android.view.View;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;

import org.json.JSONObject;

import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.HashSet;
import java.util.List;
import java.util.Locale;
import java.util.Set;

/** Bosh oyna: ulash, ruxsatlar, test markazi, jadval va jurnal. */
public class MainActivity extends Activity {
    private LinearLayout content;
    private EditText serverInput;
    private EditText codeInput;
    private boolean wizard = false;
    private final Set<String> wizardTried = new HashSet<>();
    private String pendingServer = "";

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        getWindow().setStatusBarColor(UiKit.BG);
        getWindow().setNavigationBarColor(UiKit.BG);
        ScrollView sv = new ScrollView(this);
        sv.setBackgroundColor(UiKit.BG);
        sv.setFillViewport(true);
        content = new LinearLayout(this);
        content.setOrientation(LinearLayout.VERTICAL);
        content.setPadding(UiKit.dp(this, 16), UiKit.dp(this, 20), UiKit.dp(this, 16), UiKit.dp(this, 32));
        sv.addView(content);
        setContentView(sv);
        NotificationHelper.createChannels(this);
    }

    @Override
    protected void onResume() {
        super.onResume();
        // majburan to'xtatilgan bo'lsa AlarmManager tozalanadi: ochilganda jadvalni tiklaymiz
        final android.content.Context app = getApplicationContext();
        new Thread(() -> {
            Scheduler.rescheduleFromStore(app);
            if (Prefs.of(app).paired()) {
                Sync.run(app, "ochildi");
                runOnUiThread(this::render);
            }
        }, "furqon-resume").start();
        render();
        if (wizard) continueWizard();
    }

    @Override
    public void onRequestPermissionsResult(int requestCode, String[] permissions, int[] grantResults) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults);
        render();
        if (wizard) continueWizard();
    }

    private String versionName() {
        try {
            PackageInfo pi = getPackageManager().getPackageInfo(getPackageName(), 0);
            return pi.versionName == null ? "?" : pi.versionName;
        } catch (Exception e) {
            return "?";
        }
    }

    private void toast(String s) {
        Toast.makeText(this, s, Toast.LENGTH_LONG).show();
    }

    // ================= chizish =================
    private void render() {
        if (serverInput != null) pendingServer = serverInput.getText().toString();
        content.removeAllViews();
        Prefs p = Prefs.of(this);

        TextView h = UiKit.text(this, "FURQON", 30, UiKit.ACCENT, true);
        content.addView(h);
        content.addView(UiKit.text(this, "Shaxsiy yordamchi  ·  v" + versionName() + "  ·  Android " + Build.VERSION.RELEASE,
            12, UiKit.MUTED, false), UiKit.matchWrap(this, 0, 2, 0, 14));

        content.addView(connectionCard(p), UiKit.matchWrap(this, 0, 0, 0, 12));
        content.addView(permissionsCard(), UiKit.matchWrap(this, 0, 0, 0, 12));
        content.addView(oemCard(), UiKit.matchWrap(this, 0, 0, 0, 12));
        content.addView(testCard(p), UiKit.matchWrap(this, 0, 0, 0, 12));
        content.addView(controlCard(p), UiKit.matchWrap(this, 0, 0, 0, 12));
        content.addView(scheduleCard(), UiKit.matchWrap(this, 0, 0, 0, 12));
        content.addView(logCard(), UiKit.matchWrap(this, 0, 0, 0, 0));
    }

    private View connectionCard(Prefs p) {
        LinearLayout card = UiKit.card(this);
        card.addView(UiKit.title(this, "1. Serverga ulanish"));
        if (p.paired()) {
            card.addView(UiKit.text(this, "● Ulangan", 14, UiKit.OK, true));
            card.addView(UiKit.text(this, p.serverUrl(), 12, UiKit.MUTED, false));
            String last = p.lastSync() == 0 ? "hali yo'q"
                : new SimpleDateFormat("dd.MM HH:mm:ss", Locale.US).format(new Date(p.lastSync()));
            card.addView(UiKit.text(this, "Qurilma: " + p.deviceId() + "\nOxirgi sinxronlash: " + last + "\n"
                + p.lastSyncStatus() + "\nFirebase: " + (Sync.firebaseReady(this) ? "tayyor" : "sozlanmagan (push yo'q, mahalliy ishlaydi)"),
                12, UiKit.MUTED, false), UiKit.matchWrap(this, 0, 6, 0, 10));
            card.addView(UiKit.button(this, "FURQON asosiy ekrani (suhbat)", UiKit.CARD2, UiKit.WARN, v -> {
                startActivity(new Intent(this, HomeActivity.class));
                finish();
            }), UiKit.matchWrap(this, 0, 0, 0, 8));
            card.addView(UiKit.button(this, "Hozir sinxronlash", UiKit.ACCENT, Color.BLACK, v -> {
                toast("Sinxronlanmoqda...");
                new Thread(() -> {
                    String r = Sync.run(getApplicationContext(), "qo'lda");
                    runOnUiThread(() -> { toast(r); render(); });
                }).start();
            }), UiKit.matchWrap(this, 0, 0, 0, 8));
            card.addView(UiKit.button(this, "Uzish (bu telefonda)", UiKit.CARD2, UiKit.BAD, v -> {
                for (ScheduleItem it : Scheduler.load(this)) Scheduler.cancel(this, it);
                p.clearPairing();
                SyncJobService.cancel(this);
                AppLog.add(this, "Server bilan aloqa uzildi");
                render();
            }), UiKit.matchWrap(this, 0, 0, 0, 0));
        } else {
            card.addView(UiKit.text(this,
                "Telegram botga /pair yozing. Bot 6 xonali kod va server manzilini beradi.", 13, UiKit.MUTED, false),
                UiKit.matchWrap(this, 0, 0, 0, 10));
            serverInput = UiKit.input(this, "Server manzili (masalan furqon.onrender.com)", UiKit.uriInput());
            serverInput.setText(pendingServer);
            codeInput = UiKit.input(this, "6 xonali kod", InputType.TYPE_CLASS_NUMBER);
            card.addView(serverInput, UiKit.matchWrap(this, 0, 0, 0, 8));
            card.addView(codeInput, UiKit.matchWrap(this, 0, 0, 0, 10));
            card.addView(UiKit.button(this, "Ulash", UiKit.ACCENT, Color.BLACK, v -> doPair()),
                UiKit.matchWrap(this, 0, 0, 0, 0));
        }
        return card;
    }

    private void doPair() {
        final String server = Api.normalizeUrl(serverInput.getText().toString());
        final String code = codeInput.getText().toString().trim();
        if (server.isEmpty()) {
            toast("Server manzili https:// bilan boshlanishi kerak (yoki manzilni domen ko'rinishida yozing)");
            return;
        }
        if (code.length() != 6) {
            toast("Kod 6 ta raqam bo'lishi kerak");
            return;
        }
        toast("Ulanmoqda... (server uyg'onishi 1 daqiqagacha olishi mumkin)");
        final android.content.Context app = getApplicationContext();
        new Thread(() -> {
            String fcm = Sync.fcmToken(app);
            Api.Result r = Api.register(server, code, Build.MANUFACTURER + " " + Build.MODEL, fcm, Perms.caps(app));
            String msg;
            if (r.ok()) {
                Prefs p = Prefs.of(app);
                p.setPairing(server, r.json.optString("token"), r.json.optString("device_id"),
                    r.json.optString("tz", "Asia/Tashkent"));
                if (fcm != null) p.setFcmToken(fcm);
                SyncJobService.schedule(app);
                AppLog.add(app, "Ulandi: qurilma " + r.json.optString("device_id"));
                Sync.run(app, "ulanish");
                msg = "Ulandi!";
            } else if (r.code == 403) {
                msg = "Kod noto'g'ri yoki eskirgan. Botda /pair bilan yangisini oling.";
            } else if (r.code == 429) {
                msg = "Juda ko'p noto'g'ri urinish. 10 daqiqadan keyin qayta urinib ko'ring.";
            } else {
                msg = "Serverga ulanib bo'lmadi: " + (r.error.isEmpty() ? "HTTP " + r.code : r.error);
            }
            final String m = msg;
            runOnUiThread(() -> { toast(m); render(); });
        }, "furqon-pair").start();
    }

    private View permissionsCard() {
        LinearLayout card = UiKit.card(this);
        card.addView(UiKit.title(this, "2. Ruxsatlar"));
        List<Perms.Item> items = Perms.items(this);
        int missingRequired = 0;
        for (Perms.Item it : items) {
            if (!it.ok && it.required) missingRequired++;
            LinearLayout row = new LinearLayout(this);
            row.setOrientation(LinearLayout.VERTICAL);
            String mark = it.ok ? "✔ " : (it.required ? "✖ " : "○ ");
            int color = it.ok ? UiKit.OK : (it.required ? UiKit.BAD : UiKit.WARN);
            row.addView(UiKit.text(this, mark + it.title + (it.required ? "  (majburiy)" : ""), 14, color, true));
            row.addView(UiKit.text(this, it.why, 12, UiKit.MUTED, false));
            if (!it.ok) {
                final String key = it.key;
                row.addView(UiKit.button(this, "Ruxsat berish", UiKit.CARD2, UiKit.ACCENT, v -> Perms.request(this, key)),
                    UiKit.matchWrap(this, 0, 6, 0, 0));
            }
            card.addView(row, UiKit.matchWrap(this, 0, 0, 0, 12));
        }
        card.addView(UiKit.text(this, missingRequired == 0
            ? "Majburiy ruxsatlar tayyor: budilnik va eslatmalar ishonchli ishlaydi."
            : missingRequired + " ta majburiy ruxsat yetishmaydi: usiz budilnik kechikishi yoki o'tkazib yuborilishi mumkin.",
            12, missingRequired == 0 ? UiKit.OK : UiKit.WARN, false), UiKit.matchWrap(this, 0, 0, 0, 10));
        card.addView(UiKit.button(this, "Hammasini ketma-ket sozlash", UiKit.ACCENT, Color.BLACK, v -> {
            wizard = true;
            wizardTried.clear();
            continueWizard();
        }), UiKit.matchWrap(this, 0, 0, 0, 0));
        return card;
    }

    private void continueWizard() {
        String[] order = {Perms.NOTIFICATIONS, Perms.EXACT_ALARM, Perms.BATTERY, Perms.FULL_SCREEN, Perms.OVERLAY};
        for (String key : order) {
            if (!Perms.isGranted(this, key) && !wizardTried.contains(key)) {
                wizardTried.add(key);
                Perms.request(this, key);
                return;
            }
        }
        wizard = false;
        toast(Perms.isGranted(this, Perms.NOTIFICATIONS) && Perms.isGranted(this, Perms.EXACT_ALARM)
            && Perms.isGranted(this, Perms.BATTERY) ? "Majburiy ruxsatlar tayyor ✔" : "Ayrim ruxsatlar berilmadi. Yuqoridagi ro'yxatni tekshiring.");
        final android.content.Context app = getApplicationContext();
        new Thread(() -> {
            if (Prefs.of(app).paired()) Sync.pushDeviceState(app, Prefs.of(app));
        }).start();
        render();
    }

    private View oemCard() {
        String family = OemGuide.family(Build.MANUFACTURER);
        LinearLayout card = UiKit.card(this);
        card.addView(UiKit.title(this, "3. Telefoningiz: " + OemGuide.title(family) + " (" + Build.MODEL + ")"));
        card.addView(UiKit.text(this,
            "Ayrim telefonlar ilovani fonda o'zi o'chirib qo'yadi. Quyidagi sozlama budilnik ishonchli ishlashi uchun muhim "
                + "(menyu nomlari versiyaga qarab biroz farq qilishi mumkin):", 12, UiKit.MUTED, false));
        card.addView(UiKit.text(this, OemGuide.steps(family), 13, UiKit.TEXT, false), UiKit.matchWrap(this, 0, 8, 0, 10));
        card.addView(UiKit.button(this, "Sozlamani ochish", UiKit.CARD2, UiKit.ACCENT, v -> Perms.openAutostart(this)),
            UiKit.matchWrap(this, 0, 0, 0, 0));
        return card;
    }

    private View testCard(Prefs p) {
        LinearLayout card = UiKit.card(this);
        card.addView(UiKit.title(this, "4. Test markazi"));
        card.addView(UiKit.text(this, "Har birini bosing va natijani pastdagi jurnalda ko'ring.", 12, UiKit.MUTED, false),
            UiKit.matchWrap(this, 0, 0, 0, 10));

        card.addView(UiKit.button(this, "Bildirishnomani sinash (10 soniya)", UiKit.CARD2, UiKit.TEXT, v -> {
            ScheduleItem it = new ScheduleItem();
            it.key = "test:" + System.currentTimeMillis();
            it.kind = ScheduleItem.REMINDER;
            it.title = "FURQON sinov bildirishnomasi";
            it.body = "Agar buni ko'rsangiz, bildirishnoma ishlayapti.";
            it.triggerMs = System.currentTimeMillis() + 10_000L;
            Scheduler.addAndSchedule(this, it);
            toast("10 soniyadan keyin bildirishnoma keladi. Ilovani yopib qo'yishingiz mumkin.");
            render();
        }), UiKit.matchWrap(this, 0, 0, 0, 8));

        card.addView(UiKit.button(this, "Budilnikni sinash (60 soniya)", UiKit.CARD2, UiKit.TEXT, v -> {
            ScheduleItem it = new ScheduleItem();
            it.key = "test:" + System.currentTimeMillis();
            it.kind = ScheduleItem.ALARM;
            it.title = "Sinov budilnigi";
            it.priority = "high";
            it.snoozeMin = 1;
            it.triggerMs = System.currentTimeMillis() + 60_000L;
            Scheduler.addAndSchedule(this, it);
            toast("1 daqiqadan keyin budilnik jiringlaydi. Ekranni o'chirib qo'ying.");
            render();
        }), UiKit.matchWrap(this, 0, 0, 0, 8));

        card.addView(UiKit.button(this, "Serverni tekshirish", UiKit.CARD2, UiKit.TEXT, v -> {
            if (!p.paired()) { toast("Avval serverga ulaning"); return; }
            final android.content.Context app = getApplicationContext();
            new Thread(() -> {
                Api.Result r = Api.post(Prefs.of(app), "/api/v1/heartbeat", new JSONObject());
                String s = r.ok() ? "Server javob berdi (" + r.ms + " ms)"
                    : "Server xatosi: " + (r.error.isEmpty() ? "HTTP " + r.code : r.error);
                AppLog.add(app, s);
                runOnUiThread(() -> { toast(s); render(); });
            }).start();
        }), UiKit.matchWrap(this, 0, 0, 0, 8));

        card.addView(UiKit.button(this, "Ruxsatlar holatini serverga yuborish", UiKit.CARD2, UiKit.TEXT, v -> {
            if (!p.paired()) { toast("Avval serverga ulaning"); return; }
            final android.content.Context app = getApplicationContext();
            new Thread(() -> {
                Sync.pushDeviceState(app, Prefs.of(app));
                AppLog.add(app, "Ruxsatlar holati yuborildi (botda /devices)");
                runOnUiThread(this::render);
            }).start();
            toast("Yuborildi. Botda /devices bilan tekshiring.");
        }), UiKit.matchWrap(this, 0, 0, 0, 8));

        card.addView(UiKit.button(this, "YouTube'ni ochish (ilova ochish sinovi)", UiKit.CARD2, UiKit.TEXT, v -> {
            String r = AppLauncher.launch(this, "youtube");
            AppLog.add(this, r);
            toast(r);
        }), UiKit.matchWrap(this, 0, 0, 0, 0));
        return card;
    }

    private View controlCard(Prefs p) {
        LinearLayout card = UiKit.card(this);
        card.addView(UiKit.title(this, "5. Masofaviy boshqaruv"));
        boolean on = p.controlEnabled();
        card.addView(UiKit.text(this, on ? "● YOQILGAN" : "○ O'chiq", 14, on ? UiKit.WARN : UiKit.MUTED, true),
            UiKit.matchWrap(this, 0, 0, 0, 6));
        card.addView(UiKit.text(this,
            "Yoqilsa, FAQAT sizning Telegramdagi buyruqlaringiz bilan: ilova/havola/xarita ochish, holat (batareya, tarmoq), "
                + "xabar ko'rsatish, «Bosh ekran»/«Orqaga» va (alohida yoqilsa) ekran rasmi. Ekrandagi matnni o'qimaydi, "
                + "yashirin ishlamaydi: yoqilganda doim bildirishnoma turadi, undan bir bosishda o'chirasiz.",
            12, UiKit.MUTED, false), UiKit.matchWrap(this, 0, 0, 0, 10));
        if (!p.paired()) {
            card.addView(UiKit.text(this, "Avval serverga ulaning (1-bo'lim).", 12, UiKit.WARN, false));
            return card;
        }
        card.addView(UiKit.button(this, on ? "Boshqaruvni O'CHIRISH" : "Boshqaruvni yoqish", on ? UiKit.CARD2 : UiKit.ACCENT,
            on ? UiKit.BAD : Color.BLACK, v -> {
                if (on) {
                    setControl(false);
                } else {
                    new android.app.AlertDialog.Builder(this)
                        .setTitle("Masofaviy boshqaruvni yoqasizmi?")
                        .setMessage("Telegram botingiz (faqat siz) bu telefonda ilova/havola/xarita ochishi, holatni so'rashi va "
                            + "xabar ko'rsatishi mumkin bo'ladi. Ekran rasmi va tugma bosish alohida ruxsat talab qiladi. "
                            + "Istalgan payt shu yerdan yoki bildirishnomadan o'chira olasiz.")
                        .setPositiveButton("Roziman, yoqish", (d, w) -> setControl(true))
                        .setNegativeButton("Bekor", null)
                        .show();
                }
            }), UiKit.matchWrap(this, 0, 0, 0, 8));
        boolean acc = Perms.accessibility(this);
        card.addView(UiKit.text(this, "Maxsus imkoniyatlar (ekran rasmi, Bosh ekran/Orqaga): " + (acc ? "yoqilgan" : "o'chiq")
            + (Build.VERSION.SDK_INT < 30 ? "\nEkran rasmi Android 11+ da ishlaydi." : ""), 12, acc ? UiKit.OK : UiKit.MUTED, false),
            UiKit.matchWrap(this, 0, 0, 0, 6));
        if (!acc) {
            card.addView(UiKit.button(this, "Maxsus imkoniyatlarni yoqish", UiKit.CARD2, UiKit.ACCENT, v -> Perms.request(this, Perms.ACCESSIBILITY)),
                UiKit.matchWrap(this, 0, 0, 0, 6));
            card.addView(UiKit.text(this, "Android 13+ da ilova GitHub'dan o'rnatilgan bo'lsa: Sozlamalar > Ilovalar > FURQON > ⋮ > "
                + "«Cheklangan sozlamalarga ruxsat berish», so'ng Maxsus imkoniyatlarni yoqing.", 11, UiKit.MUTED, false));
        }
        return card;
    }

    private void setControl(boolean on) {
        Prefs p = Prefs.of(this);
        p.setControlEnabled(on);
        if (on) NotificationHelper.showControlActive(this); else NotificationHelper.clearControl(this);
        AppLog.add(this, on ? "Masofaviy boshqaruv YOQILDI" : "Masofaviy boshqaruv o'chirildi");
        new Thread(() -> {
            Sync.pushDeviceState(getApplicationContext(), Prefs.of(getApplicationContext()));
            runOnUiThread(this::render);
        }).start();
        render();
        if (on && !NotificationHelper.enabled(this)) toast("Bildirishnoma ruxsati yo'q: boshqaruv belgisi ko'rinmaydi. Ruxsat bering.");
    }

    private View scheduleCard() {
        LinearLayout card = UiKit.card(this);
        card.addView(UiKit.title(this, "6. Telefonda o'rnatilgan jadval"));
        List<ScheduleItem> items = Scheduler.upcoming(this);
        if (items.isEmpty()) {
            card.addView(UiKit.text(this, "Hozircha bo'sh. Botda /alarm 06:30 yoki /remind ertaga 9:00 Dentist yozing.",
                12, UiKit.MUTED, false));
        }
        SimpleDateFormat f = new SimpleDateFormat("dd.MM HH:mm", Locale.US);
        int shown = 0;
        for (ScheduleItem it : items) {
            if (shown++ >= 8) break;
            card.addView(UiKit.text(this, (it.isAlarm() ? "⏰ " : "🔔 ") + f.format(new Date(it.triggerMs)) + "  " + it.title
                + (it.repeat.isEmpty() ? "" : "  ↻"), 13, UiKit.TEXT, false), UiKit.matchWrap(this, 0, 0, 0, 4));
        }
        if (items.size() > 8) {
            card.addView(UiKit.text(this, "... va yana " + (items.size() - 8) + " ta", 12, UiKit.MUTED, false));
        }
        return card;
    }

    private View logCard() {
        LinearLayout card = UiKit.card(this);
        card.addView(UiKit.title(this, "7. Jurnal"));
        card.addView(UiKit.mono(this, AppLog.dump(this)));
        card.addView(UiKit.button(this, "Jurnalni tozalash", UiKit.CARD2, UiKit.MUTED, v -> {
            AppLog.clear(this);
            render();
        }), UiKit.matchWrap(this, 0, 10, 0, 0));
        return card;
    }
}
