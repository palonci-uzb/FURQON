package com.furqon.app;

import android.Manifest;
import android.app.Activity;
import android.app.NotificationManager;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.graphics.drawable.Drawable;
import android.graphics.drawable.GradientDrawable;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.provider.Settings;
import android.speech.RecognitionListener;
import android.speech.RecognizerIntent;
import android.util.Base64;
import android.speech.SpeechRecognizer;
import android.speech.tts.TextToSpeech;
import android.speech.tts.UtteranceProgressListener;
import android.text.Editable;
import android.text.InputType;
import android.text.TextWatcher;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.inputmethod.EditorInfo;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.HorizontalScrollView;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.File;
import java.io.FileOutputStream;
import java.util.ArrayList;
import java.util.Calendar;
import java.util.List;
import java.util.Locale;
import java.util.concurrent.Callable;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.concurrent.TimeUnit;

/**
 * FURQON asosiy ekrani. Keng ekran (planshet, telefon yotiq): 3 ustun: chap menyu, markazda shar va suhbat, o'ngda soat,
 * ulangan ilovalar va tezkor amallar. Tor ekran (telefon tik): bitta ustun. Orqa fonda serverdagi neyronlar yonib turadi.
 * Sozlamalar va sinov konsoli: MainActivity.
 */
public class HomeActivity extends Activity {
    private static final int GOLD = Color.parseColor("#F2B84B");
    private static final int GLASS = Color.parseColor("#B3101A33");
    private static final int GLASS_ME = Color.parseColor("#CC2B4C8F");
    private static final int EDGE = Color.parseColor("#33F2B84B");
    private static final int REQ_MIC = 77;
    private static final int MAX_HISTORY = 60;
    private static final String[] DAYS = {"Yakshanba", "Dushanba", "Seshanba", "Chorshanba", "Payshanba", "Juma", "Shanba"};
    private static final String[] MONTHS = {"yanvar", "fevral", "mart", "aprel", "may", "iyun", "iyul", "avgust", "sentabr", "oktabr", "noyabr", "dekabr"};
    private static final String[] QUOTES = {
        "Kichik qadamlar har kuni katta yo'lni tugatadi.", "Bugungi mashq ertangi ishonchdir.",
        "Intizom: xohlamaganingda ham qilish.", "Bilim ibodatdan keyingi eng yaxshi sarmoya.",
        "Mukammallik emas, davomiylik g'alaba keltiradi.", "Eng yaxshi vaqt: hozir.", "Har kuni 1% yaxshiroq bo'l."};

    private final Handler ui = new Handler(Looper.getMainLooper());
    private boolean wide;
    private FrameLayout root;
    private OrbView orb;
    private NeuronView neuron;
    private LinearLayout feed, appsBox;
    private ScrollView scroll;
    private EditText input, search;
    private IconView micIcon, speakIcon;
    private FrameLayout micBtn;
    private TextView planLine, wakeLine, aiBadge, clockText, dateText, wakeChipText;
    private Prefs prefs;
    private SharedPreferences sp;
    private SpeechRecognizer recognizer;
    private VoiceRecorder cloudRec;                    // asosiy ovoz yo'li: yozib olib serverga yuborish
    private boolean cloudBusy = false;
    private long cloudOffUntil = 0;                    // server ovoz tanishi ishlamasa, vaqtincha telefonnikiga o'tamiz
    private TextToSpeech tts;
    private android.media.MediaPlayer player;            // server ovozi (MP3) ijrochisi
    private volatile int speakGen = 0;                   // yangi gapirish/to'xtatishda oshadi: eski oqim to'xtaydi
    private volatile boolean serverSpeaking = false;
    private boolean ttsReady = false, ttsWarned = false, listening = false, busy = false, speakReplies;
    private boolean resumed = false, wakeOn = false, wakeLaunch = false;
    private TextView typingBubble;
    private final List<AppRow> rows = new ArrayList<>();

    private static final class AppRow {
        AppRegistry.Entry e; String sub = ""; boolean ok;
    }

    private final Runnable refresh = new Runnable() {
        @Override public void run() {
            loadHome();
            ui.postDelayed(this, 60_000);
        }
    };
    private final Runnable clock = new Runnable() {
        @Override public void run() {
            Calendar c = Calendar.getInstance();
            if (clockText != null) clockText.setText(String.format(Locale.US, "%02d:%02d", c.get(Calendar.HOUR_OF_DAY), c.get(Calendar.MINUTE)));
            if (dateText != null) dateText.setText(DAYS[c.get(Calendar.DAY_OF_WEEK) - 1] + ", " + c.get(Calendar.DAY_OF_MONTH) + " " + MONTHS[c.get(Calendar.MONTH)]);
            ui.postDelayed(this, 15_000);
        }
    };

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        prefs = Prefs.of(this);
        sp = getSharedPreferences("furqon_chat", Context.MODE_PRIVATE);
        speakReplies = sp.getBoolean("speak", false);
        wakeOn = prefs.wakeEnabled();
        if (!prefs.paired()) {
            startActivity(new Intent(this, MainActivity.class));
            finish();
            return;
        }
        wide = getResources().getConfiguration().screenWidthDp >= 700;
        build();
        restoreHistory();
        initTts();
        handleWakeIntent(getIntent());
    }

    @Override
    protected void onNewIntent(Intent i) {
        super.onNewIntent(i);
        setIntent(i);
        handleWakeIntent(i);
    }

    // ------------------------------------------------------------ qurilish
    private void build() {
        root = new FrameLayout(this);
        root.addView(new SkyView(this), new FrameLayout.LayoutParams(-1, -1));
        neuron = new NeuronView(this);
        root.addView(neuron, new FrameLayout.LayoutParams(-1, -1));

        LinearLayout main = new LinearLayout(this);
        main.setOrientation(wide ? LinearLayout.HORIZONTAL : LinearLayout.VERTICAL);
        int pad = UiKit.dp(this, wide ? 12 : 14);
        main.setPadding(wide ? pad : pad, UiKit.dp(this, wide ? 14 : 34), pad, UiKit.dp(this, 10));
        root.addView(main, new FrameLayout.LayoutParams(-1, -1));

        LinearLayout center = new LinearLayout(this);
        center.setOrientation(LinearLayout.VERTICAL);
        if (wide) {
            main.addView(sidebar(), new LinearLayout.LayoutParams(UiKit.dp(this, 76), -1));
            main.addView(center, new LinearLayout.LayoutParams(0, -1, 1f));
        } else {
            main.addView(center, new LinearLayout.LayoutParams(-1, -1));
        }

        center.addView(topBar(), UiKit.matchWrap(this, 0, 0, 0, 0));

        // shar + nom + shior
        orb = new OrbView(this);
        center.addView(orb, new LinearLayout.LayoutParams(-1, UiKit.dp(this, wide ? 200 : 170)));
        orb.setOnClickListener(v -> toggleListening());
        TextView word = UiKit.text(this, "FURQON", wide ? 30 : 24, GOLD, true);
        word.setLetterSpacing(0.3f);
        word.setGravity(Gravity.CENTER);
        center.addView(word, UiKit.matchWrap(this, 0, 0, 0, 0));
        TextView tag = UiKit.text(this, "Shaxsiy AI yordamchi · sizni tinglaydi, kuzatadi va tahlil qiladi", 12, UiKit.MUTED, false);
        tag.setGravity(Gravity.CENTER);
        center.addView(tag, UiKit.matchWrap(this, 0, 2, 0, 4));
        wakeLine = UiKit.text(this, "", 12, GOLD, false);
        wakeLine.setGravity(Gravity.CENTER);
        center.addView(wakeLine, UiKit.matchWrap(this, 0, 0, 0, 2));

        if (!wide) {
            HorizontalScrollView hs = new HorizontalScrollView(this);
            hs.setHorizontalScrollBarEnabled(false);
            appsBox = new LinearLayout(this);
            appsBox.setOrientation(LinearLayout.HORIZONTAL);
            hs.addView(appsBox);
            center.addView(hs, UiKit.matchWrap(this, 0, 4, 0, 6));
        }

        scroll = new ScrollView(this);
        feed = new LinearLayout(this);
        feed.setOrientation(LinearLayout.VERTICAL);
        scroll.addView(feed, new ViewGroup.LayoutParams(-1, ViewGroup.LayoutParams.WRAP_CONTENT));
        center.addView(scroll, new LinearLayout.LayoutParams(-1, 0, 1f));
        planLine = UiKit.text(this, "", 13, GOLD, false);
        center.addView(planLine, UiKit.matchWrap(this, 6, 4, 0, 4));
        if (sp.getString("hist", "[]").length() <= 2) {
            addBubble(false, ChatLogic.greeting(Calendar.getInstance().get(Calendar.HOUR_OF_DAY)) + "!\n"
                + "Men Furqon. Bugun sizga qanday yordam bera olaman?", false);
        }
        center.addView(chips(), UiKit.matchWrap(this, 0, 4, 0, 8));
        center.addView(inputBar(), UiKit.matchWrap(this, 0, 0, 0, 0));

        if (wide) {
            ScrollView rs = new ScrollView(this);
            rs.setVerticalScrollBarEnabled(false);
            LinearLayout right = new LinearLayout(this);
            right.setOrientation(LinearLayout.VERTICAL);
            right.addView(clockCard(), UiKit.matchWrap(this, 0, 0, 0, 10));
            right.addView(quoteCard(), UiKit.matchWrap(this, 0, 0, 0, 10));
            right.addView(appsCard(), UiKit.matchWrap(this, 0, 0, 0, 10));
            right.addView(quickCard(), UiKit.matchWrap(this, 0, 0, 0, 10));
            rs.addView(right);
            LinearLayout.LayoutParams rp = new LinearLayout.LayoutParams(UiKit.dp(this, 300), -1);
            rp.setMargins(UiKit.dp(this, 12), 0, 0, 0);
            main.addView(rs, rp);
        }
        setContentView(root);
        root.getViewTreeObserver().addOnGlobalLayoutListener(() -> {
            int[] a = new int[2], r = new int[2];
            orb.getLocationInWindow(a);
            root.getLocationInWindow(r);
            if (root.getWidth() > 0 && root.getHeight() > 0)
                neuron.setCenter((a[0] - r[0] + orb.getWidth() / 2f) / root.getWidth(), (a[1] - r[1] + orb.getHeight() / 2f) / root.getHeight());
        });
        updateWakeUi();
    }

    private LinearLayout sidebar() {
        LinearLayout s = new LinearLayout(this);
        s.setOrientation(LinearLayout.VERTICAL);
        s.setGravity(Gravity.CENTER_HORIZONTAL);
        s.setBackground(round(Color.parseColor("#99101A33"), 20, EDGE, 1));
        s.setPadding(0, UiKit.dp(this, 12), 0, UiKit.dp(this, 12));
        TextView logo = UiKit.text(this, "F", 24, GOLD, true);
        logo.setGravity(Gravity.CENTER);
        s.addView(logo, new LinearLayout.LayoutParams(-1, UiKit.dp(this, 44)));
        String[][] nav = {{"home", "Bosh", "home"}, {"chat", "Chat", "chat"}, {"calendar", "Reja", "/kun"}, {"book", "Lug'at", "/vocab"},
            {"brain", "Miya", "/brain"}, {"apps", "Ilovalar", "/usage"}};
        for (String[] n : nav) s.addView(navItem(n[0], n[1], n[2], n[0].equals("home")));
        View sp1 = new View(this);
        s.addView(sp1, new LinearLayout.LayoutParams(1, 0, 1f));
        s.addView(navItem("gear", "Sozlama", "settings", false));
        return s;
    }

    private View navItem(String icon, String label, String action, boolean active) {
        LinearLayout l = new LinearLayout(this);
        l.setOrientation(LinearLayout.VERTICAL);
        l.setGravity(Gravity.CENTER);
        l.setPadding(0, UiKit.dp(this, 8), 0, UiKit.dp(this, 8));
        int col = active ? GOLD : Color.parseColor("#B8C4DD");
        l.addView(new IconView(this, icon, col), new LinearLayout.LayoutParams(UiKit.dp(this, 30), UiKit.dp(this, 30)));
        l.addView(UiKit.text(this, label, 10, col, active));
        if (active) l.setBackground(round(Color.parseColor("#33F2B84B"), 14, 0, 0));
        l.setOnClickListener(v -> {
            if (action.equals("settings")) startActivity(new Intent(this, MainActivity.class));
            else if (action.equals("home")) scroll.fullScroll(View.FOCUS_UP);
            else if (action.equals("chat")) { input.requestFocus(); }
            else send(action);
        });
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(-1, -2);
        lp.setMargins(UiKit.dp(this, 4), UiKit.dp(this, 2), UiKit.dp(this, 4), UiKit.dp(this, 2));
        l.setLayoutParams(lp);
        return l;
    }

    private View topBar() {
        LinearLayout top = new LinearLayout(this);
        top.setOrientation(LinearLayout.HORIZONTAL);
        top.setGravity(Gravity.CENTER_VERTICAL);
        if (wide) {
            LinearLayout box = new LinearLayout(this);
            box.setOrientation(LinearLayout.HORIZONTAL);
            box.setGravity(Gravity.CENTER_VERTICAL);
            box.setBackground(round(Color.parseColor("#99101A33"), 22, EDGE, 1));
            box.setPadding(UiKit.dp(this, 14), 0, UiKit.dp(this, 14), 0);
            box.addView(new IconView(this, "search", UiKit.MUTED), new LinearLayout.LayoutParams(UiKit.dp(this, 26), UiKit.dp(this, 26)));
            search = new EditText(this);
            search.setHint("Suhbatdan qidirish…");
            search.setHintTextColor(UiKit.MUTED);
            search.setTextColor(Color.WHITE);
            search.setTextSize(14);
            search.setBackground(null);
            search.setSingleLine(true);
            search.addTextChangedListener(new TextWatcher() {
                @Override public void beforeTextChanged(CharSequence s, int a, int b, int c) { }
                @Override public void onTextChanged(CharSequence s, int a, int b, int c) { filterFeed(s.toString()); }
                @Override public void afterTextChanged(Editable e) { }
            });
            box.addView(search, new LinearLayout.LayoutParams(0, UiKit.dp(this, 44), 1f));
            top.addView(box, new LinearLayout.LayoutParams(0, UiKit.dp(this, 44), 1f));
        } else {
            TextView name = UiKit.text(this, "FURQON", 20, GOLD, true);
            name.setLetterSpacing(0.12f);
            top.addView(name, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        }
        aiBadge = UiKit.text(this, "● AI: …", 12, UiKit.MUTED, true);
        aiBadge.setBackground(round(Color.parseColor("#99101A33"), 16, EDGE, 1));
        aiBadge.setPadding(UiKit.dp(this, 12), UiKit.dp(this, 7), UiKit.dp(this, 12), UiKit.dp(this, 7));
        LinearLayout.LayoutParams bp = new LinearLayout.LayoutParams(-2, -2);
        bp.setMargins(UiKit.dp(this, 10), 0, UiKit.dp(this, 6), 0);
        top.addView(aiBadge, bp);
        if (!wide) {
            IconView gear = new IconView(this, "gear", Color.WHITE);
            gear.setOnClickListener(v -> startActivity(new Intent(this, MainActivity.class)));
            top.addView(gear, new LinearLayout.LayoutParams(UiKit.dp(this, 34), UiKit.dp(this, 34)));
        }
        return top;
    }

    private LinearLayout glass() {
        LinearLayout l = new LinearLayout(this);
        l.setOrientation(LinearLayout.VERTICAL);
        l.setBackground(round(GLASS, 18, EDGE, 1));
        l.setPadding(UiKit.dp(this, 14), UiKit.dp(this, 12), UiKit.dp(this, 14), UiKit.dp(this, 12));
        return l;
    }

    private View clockCard() {
        LinearLayout c = glass();
        clockText = UiKit.text(this, "--:--", 38, Color.WHITE, true);
        dateText = UiKit.text(this, "", 13, UiKit.MUTED, false);
        c.addView(clockText);
        c.addView(dateText);
        return c;
    }

    private View quoteCard() {
        LinearLayout c = glass();
        c.addView(UiKit.text(this, "Kun hikmati", 12, GOLD, true));
        TextView q = UiKit.text(this, "“" + QUOTES[Calendar.getInstance().get(Calendar.DAY_OF_YEAR) % QUOTES.length] + "”", 14, Color.WHITE, false);
        q.setLineSpacing(0f, 1.15f);
        c.addView(q, UiKit.matchWrap(this, 0, 6, 0, 0));
        return c;
    }

    private View appsCard() {
        LinearLayout c = glass();
        c.addView(UiKit.text(this, "Ulangan / kuzatilayotgan ilovalar", 12, GOLD, true), UiKit.matchWrap(this, 0, 0, 0, 6));
        appsBox = new LinearLayout(this);
        appsBox.setOrientation(LinearLayout.VERTICAL);
        appsBox.addView(UiKit.text(this, "Yuklanmoqda…", 13, UiKit.MUTED, false));
        c.addView(appsBox);
        return c;
    }

    private View quickCard() {
        LinearLayout c = glass();
        c.addView(UiKit.text(this, "Tezkor amallar", 12, GOLD, true), UiKit.matchWrap(this, 0, 0, 0, 8));
        String[][] q = {{"bell", "Eslatma", "/remind "}, {"bolt", "Budilnik", "/alarm "}, {"calendar", "Vazifa", "/task "}, {"book", "So'z", "/addword "}};
        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.HORIZONTAL);
        for (String[] it : q) {
            LinearLayout t = new LinearLayout(this);
            t.setOrientation(LinearLayout.VERTICAL);
            t.setGravity(Gravity.CENTER);
            t.setBackground(round(Color.parseColor("#33243C8C"), 14, 0, 0));
            t.setPadding(0, UiKit.dp(this, 10), 0, UiKit.dp(this, 8));
            t.addView(new IconView(this, it[0], GOLD), new LinearLayout.LayoutParams(UiKit.dp(this, 30), UiKit.dp(this, 30)));
            t.addView(UiKit.text(this, it[1], 10, Color.WHITE, false));
            final String pre = it[2];
            t.setOnClickListener(v -> { input.setText(pre); input.setSelection(pre.length()); input.requestFocus(); });
            LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(0, -2, 1f);
            lp.setMargins(UiKit.dp(this, 3), 0, UiKit.dp(this, 3), 0);
            row.addView(t, lp);
        }
        c.addView(row);
        return c;
    }

    private GradientDrawable round(int color, int radiusDp, int stroke, int strokeDp) {
        GradientDrawable g = UiKit.round(this, color, radiusDp);
        if (stroke != 0) g.setStroke(UiKit.dp(this, strokeDp), stroke);
        return g;
    }

    private FrameLayout circleBtn(IconView icon, int bg, View.OnClickListener l) {
        FrameLayout f = new FrameLayout(this);
        GradientDrawable g = new GradientDrawable();
        g.setShape(GradientDrawable.OVAL);
        g.setColor(bg);
        f.setBackground(g);
        f.addView(icon, new FrameLayout.LayoutParams(-1, -1));
        f.setOnClickListener(l);
        return f;
    }

    private View inputBar() {
        LinearLayout bar = new LinearLayout(this);
        bar.setOrientation(LinearLayout.HORIZONTAL);
        bar.setGravity(Gravity.CENTER_VERTICAL);
        bar.setBackground(round(Color.parseColor("#D9101A33"), 28, GOLD, 1));
        bar.setPadding(UiKit.dp(this, 14), UiKit.dp(this, 4), UiKit.dp(this, 6), UiKit.dp(this, 4));
        input = new EditText(this);
        input.setHint("Xabar yozing yoki «Hey Furqon» deng…");
        input.setHintTextColor(UiKit.MUTED);
        input.setTextColor(Color.WHITE);
        input.setTextSize(15);
        input.setBackground(null);
        input.setMaxLines(4);
        input.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_MULTI_LINE | InputType.TYPE_TEXT_FLAG_CAP_SENTENCES);
        input.setImeOptions(EditorInfo.IME_ACTION_SEND);
        input.setOnEditorActionListener((v, id, e) -> { if (id == EditorInfo.IME_ACTION_SEND) { sendFromInput(); return true; } return false; });
        bar.addView(input, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        speakIcon = new IconView(this, "sound", speakReplies ? GOLD : UiKit.MUTED);
        bar.addView(circleBtn(speakIcon, Color.TRANSPARENT, v -> toggleSpeak()), new LinearLayout.LayoutParams(UiKit.dp(this, 42), UiKit.dp(this, 42)));
        micIcon = new IconView(this, "mic", Color.BLACK);
        micBtn = circleBtn(micIcon, GOLD, v -> toggleListening());
        bar.addView(micBtn, new LinearLayout.LayoutParams(UiKit.dp(this, 46), UiKit.dp(this, 46)));
        LinearLayout.LayoutParams sp2 = new LinearLayout.LayoutParams(UiKit.dp(this, 46), UiKit.dp(this, 46));
        sp2.setMargins(UiKit.dp(this, 6), 0, 0, 0);
        bar.addView(circleBtn(new IconView(this, "send", Color.WHITE), Color.parseColor("#2B4C8F"), v -> sendFromInput()), sp2);
        return bar;
    }

    private View chips() {
        HorizontalScrollView hs = new HorizontalScrollView(this);
        hs.setHorizontalScrollBarEnabled(false);
        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.HORIZONTAL);
        String[][] items = {{"calendar", "Reja", "/kun"}, {"bolt", "Bugun", "/today"}, {"book", "Lug'at", "/vocab"},
            {"brain", "Miya", "/brain"}, {"apps", "Ilovalar", "/usage"}, {"ear", "Hey Furqon", "wake"}};
        for (String[] it : items) {
            LinearLayout c = new LinearLayout(this);
            c.setOrientation(LinearLayout.HORIZONTAL);
            c.setGravity(Gravity.CENTER_VERTICAL);
            c.setBackground(round(GLASS, 16, Color.parseColor("#55F2B84B"), 1));
            c.setPadding(UiKit.dp(this, 10), UiKit.dp(this, 6), UiKit.dp(this, 14), UiKit.dp(this, 6));
            c.addView(new IconView(this, it[0], GOLD), new LinearLayout.LayoutParams(UiKit.dp(this, 26), UiKit.dp(this, 26)));
            TextView t = UiKit.text(this, it[1], 14, Color.WHITE, true);
            c.addView(t);
            if (it[2].equals("wake")) wakeChipText = t;
            final String cmd = it[2];
            c.setOnClickListener(v -> { if (cmd.equals("wake")) toggleWake(); else send(cmd); });
            LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(-2, -2);
            lp.setMargins(0, 0, UiKit.dp(this, 8), 0);
            row.addView(c, lp);
        }
        hs.addView(row);
        return hs;
    }

    // ------------------------------------------------------------ xabarlar
    private void addBubble(boolean mine, String text, boolean save) {
        TextView t = UiKit.text(this, text, 15, Color.WHITE, false);
        t.setTextIsSelectable(true);
        t.setLineSpacing(0f, 1.15f);
        t.setTag("bubble");
        t.setBackground(round(mine ? GLASS_ME : GLASS, 18, mine ? 0 : EDGE, 1));
        t.setPadding(UiKit.dp(this, 14), UiKit.dp(this, 10), UiKit.dp(this, 14), UiKit.dp(this, 10));
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(-2, -2);
        lp.gravity = mine ? Gravity.END : Gravity.START;
        lp.setMargins(mine ? UiKit.dp(this, 48) : 0, UiKit.dp(this, 3), mine ? 0 : UiKit.dp(this, 48), UiKit.dp(this, 3));
        feed.addView(t, lp);
        if (save) saveHistory(mine, text);
        scroll.post(() -> scroll.fullScroll(View.FOCUS_DOWN));
    }

    private void filterFeed(String q) {
        String s = q == null ? "" : q.trim().toLowerCase(Locale.ROOT);
        for (int i = 0; i < feed.getChildCount(); i++) {
            View v = feed.getChildAt(i);
            if ("bubble".equals(v.getTag()) && v instanceof TextView)
                v.setVisibility(s.isEmpty() || ((TextView) v).getText().toString().toLowerCase(Locale.ROOT).contains(s) ? View.VISIBLE : View.GONE);
        }
    }

    private void saveHistory(boolean mine, String text) {
        try {
            JSONArray a = new JSONArray(sp.getString("hist", "[]"));
            a.put(new JSONObject().put("m", mine).put("t", text));
            JSONArray cut = new JSONArray();
            for (int i = Math.max(0, a.length() - MAX_HISTORY); i < a.length(); i++) cut.put(a.get(i));
            sp.edit().putString("hist", cut.toString()).apply();
        } catch (Exception ignored) { /* tarix ixtiyoriy */ }
    }

    private void restoreHistory() {
        try {
            JSONArray a = new JSONArray(sp.getString("hist", "[]"));
            for (int i = 0; i < a.length(); i++) addBubble(a.getJSONObject(i).optBoolean("m"), a.getJSONObject(i).optString("t"), false);
        } catch (Exception ignored) { /* bo'sh tarix */ }
    }

    // ------------------------------------------------------------ yuborish
    private void sendFromInput() {
        String s = input.getText().toString().trim();
        if (s.isEmpty()) return;
        input.setText("");
        send(s);
    }

    private void send(String text) {
        if (busy) { toast("Oldingi javob kelyapti…"); return; }
        busy = true;
        stopWake();
        stopSpeaking();
        addBubble(true, text, true);
        typingBubble = UiKit.text(this, "…", 18, GOLD, true);
        feed.addView(typingBubble, new LinearLayout.LayoutParams(-2, -2));
        orb.setState(OrbView.THINKING);
        new Thread(() -> {
            JSONObject body = new JSONObject();
            Api.Result r;
            try {
                body.put("text", text);
                r = Api.post(prefs, "/api/v1/chat", body);
            } catch (Exception e) {
                r = new Api.Result();
                r.error = String.valueOf(e.getMessage());
            }
            final Api.Result res = r;
            ui.post(() -> onReply(res));
        }, "chat").start();
    }

    private void onReply(Api.Result r) {
        busy = false;
        if (typingBubble != null) { feed.removeView(typingBubble); typingBubble = null; }
        orb.setState(OrbView.IDLE);
        if (!r.ok()) {
            addBubble(false, ChatLogic.errorText(r.code, r.serverError()), false);
            startWakeSoon();
            return;
        }
        StringBuilder spoken = new StringBuilder();
        JSONArray msgs = r.json.optJSONArray("messages");
        for (int i = 0; msgs != null && i < msgs.length(); i++) {
            String m = msgs.optString(i);
            addBubble(false, m, true);
            spoken.append(m).append(". ");
        }
        JSONObject br = r.json.optJSONObject("brain");
        if (br != null) neuron.activate(strings(br.optJSONArray("active")), strings(br.optJSONArray("related")));
        loadHome();
        if (speakReplies) speak(spoken.toString());
        startWakeSoon();
    }

    private static List<String> strings(JSONArray a) {
        List<String> l = new ArrayList<>();
        for (int i = 0; a != null && i < a.length(); i++) l.add(a.optString(i));
        return l;
    }

    // ------------------------------------------------------------ bosh ekran ma'lumoti
    private void loadHome() {
        new Thread(() -> {
            Api.Result reg = Api.get(prefs, "/api/v1/registry");
            Api.Result apps = Api.get(prefs, "/api/v1/apps");
            Api.Result home = Api.get(prefs, "/api/v1/home");
            Api.Result brain = Api.get(prefs, "/api/v1/brain");
            if (reg.ok()) AppRegistry.fetch(this);
            ui.post(() -> {
                if (reg.ok()) renderApps(reg.json.optJSONArray("apps"), apps.ok() ? apps.json.optJSONArray("apps") : null);
                else showAppsError(ChatLogic.errorText(reg.code, reg.serverError()));
                if (brain.ok()) loadBrain(brain.json);
                if (aiBadge != null) {
                    boolean ready = home.ok() && home.json.optBoolean("ai_ready");
                    aiBadge.setText(home.ok() ? (ready ? "● AI: Online" : "● AI: kalit yo'q") : "● Server: yo'q");
                    aiBadge.setTextColor(home.ok() && ready ? UiKit.OK : UiKit.WARN);
                }
                if (home.ok() && planLine != null) {
                    JSONObject plan = home.json.optJSONObject("plan");
                    String s = "";
                    if (plan != null && plan.optInt("total") > 0) {
                        s = "Bugungi reja: " + plan.optInt("done") + "/" + plan.optInt("total");
                        JSONObject nx = plan.optJSONObject("next");
                        if (nx != null) s += (nx.optBoolean("running") ? "  ·  hozir: " : "  ·  keyingi: ") + nx.optString("name") + " " + nx.optString("time");
                    }
                    planLine.setText(s);
                    planLine.setVisibility(s.isEmpty() ? View.GONE : View.VISIBLE);
                }
            });
        }, "home").start();
    }

    private void loadBrain(JSONObject j) {
        JSONArray n = j.optJSONArray("nodes"), l = j.optJSONArray("links");
        if (n == null) return;
        String[] labels = new String[n.length()];
        float[] w = new float[n.length()];
        for (int i = 0; i < n.length(); i++) {
            JSONObject o = n.optJSONObject(i);
            labels[i] = o == null ? "" : o.optString("label");
            w[i] = o == null ? 0f : (float) o.optDouble("w", 0.2);
        }
        int[][] e = new int[l == null ? 0 : l.length()][];
        for (int i = 0; i < e.length; i++) {
            JSONObject o = l.optJSONObject(i);
            e[i] = new int[]{o == null ? 0 : o.optInt("a"), o == null ? 0 : o.optInt("b")};
        }
        neuron.setGraph(labels, w, e);
    }

    private static String minutes(int sec) {
        int m = Math.round(sec / 60f);
        return m < 60 ? m + " daq" : (m / 60) + " soat" + (m % 60 > 0 ? " " + (m % 60) + " daq" : "");
    }

    private void showAppsError(String msg) {
        if (appsBox == null) return;
        appsBox.removeAllViews();
        appsBox.addView(UiKit.text(this, msg, 13, UiKit.MUTED, false));
    }

    private void renderApps(JSONArray reg, JSONArray conn) {
        appsBox.removeAllViews();
        rows.clear();
        if (reg == null || reg.length() == 0) {
            appsBox.addView(UiKit.text(this, "Ro'yxat bo'sh. Botda: /apps add <nom> <paket yoki https-havola>", 13, UiKit.MUTED, false));
            return;
        }
        for (int i = 0; i < reg.length(); i++) {
            JSONObject o = reg.optJSONObject(i);
            if (o == null) continue;
            AppRow r = new AppRow();
            r.e = new AppRegistry.Entry();
            r.e.label = o.optString("label");
            r.e.pkg = o.optString("package");
            r.e.url = o.optString("url");
            r.e.watch = o.optInt("watch", 1) == 1;
            r.e.launch = o.optInt("launch", 1) == 1;
            String line = "";
            boolean linked = false;
            for (int k = 0; conn != null && k < conn.length(); k++) {
                JSONObject c = conn.optJSONObject(k);
                if (c != null && c.optString("label").equalsIgnoreCase(r.e.label) && c.optBoolean("connected")) { line = c.optString("line"); linked = true; }
            }
            int today = o.optInt("today_sec");
            boolean inst = AppRegistry.installed(this, r.e);
            if (today > 0) r.sub = "bugun " + minutes(today) + " · " + o.optInt("today_opens") + " marta";
            else if (!line.isEmpty()) r.sub = line;
            else r.sub = inst ? "o'rnatilgan" : (r.e.url.isEmpty() ? "o'rnatilmagan" : "veb orqali");
            r.ok = linked || inst || !r.e.url.isEmpty();
            rows.add(r);
            appsBox.addView(wide ? appRow(r) : appTile(r));
        }
    }

    private View appIcon(AppRow r, int sizeDp) {
        Drawable d = AppRegistry.icon(this, r.e);
        if (d != null) {
            ImageView iv = new ImageView(this);
            iv.setImageDrawable(d);
            iv.setLayoutParams(new LinearLayout.LayoutParams(UiKit.dp(this, sizeDp), UiKit.dp(this, sizeDp)));
            return iv;
        }
        TextView t = UiKit.text(this, r.e.label.isEmpty() ? "?" : r.e.label.substring(0, 1).toUpperCase(Locale.ROOT), sizeDp / 2, GOLD, true);
        t.setGravity(Gravity.CENTER);
        t.setBackground(round(Color.parseColor("#33F2B84B"), sizeDp / 4, GOLD, 1));
        t.setLayoutParams(new LinearLayout.LayoutParams(UiKit.dp(this, sizeDp), UiKit.dp(this, sizeDp)));
        return t;
    }

    private void openApp(AppRow r) {
        String m = AppRegistry.open(this, r.e);
        if (!m.isEmpty()) toast(m);
    }

    private View appRow(AppRow r) {
        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setGravity(Gravity.CENTER_VERTICAL);
        row.setPadding(0, UiKit.dp(this, 6), 0, UiKit.dp(this, 6));
        View ic = appIcon(r, 40);
        row.addView(ic);
        LinearLayout mid = new LinearLayout(this);
        mid.setOrientation(LinearLayout.VERTICAL);
        mid.setPadding(UiKit.dp(this, 10), 0, UiKit.dp(this, 6), 0);
        mid.addView(UiKit.text(this, r.e.label, 15, Color.WHITE, true));
        mid.addView(UiKit.text(this, r.sub, 12, UiKit.MUTED, false));
        row.addView(mid, new LinearLayout.LayoutParams(0, -2, 1f));
        row.addView(UiKit.text(this, r.e.watch ? (r.ok ? "● kuzatuv" : "○ kuzatuv") : "○", 11, r.ok ? UiKit.OK : UiKit.WARN, true));
        row.setOnClickListener(v -> openApp(r));
        return row;
    }

    private View appTile(AppRow r) {
        LinearLayout t = new LinearLayout(this);
        t.setOrientation(LinearLayout.VERTICAL);
        t.setGravity(Gravity.CENTER_HORIZONTAL);
        t.setBackground(round(GLASS, 16, EDGE, 1));
        t.setPadding(UiKit.dp(this, 12), UiKit.dp(this, 10), UiKit.dp(this, 12), UiKit.dp(this, 8));
        t.addView(appIcon(r, 44));
        TextView n = UiKit.text(this, r.e.label, 12, Color.WHITE, true);
        n.setGravity(Gravity.CENTER);
        t.addView(n, UiKit.matchWrap(this, 0, 4, 0, 0));
        TextView s = UiKit.text(this, r.sub, 10, r.ok ? UiKit.OK : UiKit.MUTED, false);
        s.setGravity(Gravity.CENTER);
        s.setMaxWidth(UiKit.dp(this, 104));
        t.addView(s);
        t.setOnClickListener(v -> openApp(r));
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(-2, -2);
        lp.setMargins(0, 0, UiKit.dp(this, 8), 0);
        t.setLayoutParams(lp);
        return t;
    }

    // ------------------------------------------------------------ ovoz: «Hey Furqon» (fon xizmati)
    private boolean micOk() {
        return checkSelfPermission(Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED;
    }

    /** Bir tugma: yoqish va o'chirish. O'chirilganda xizmat to'xtaydi va mikrofon to'liq bo'shaydi. */
    private void toggleWake() {
        if (wakeOn) { setWake(false); return; }
        if (!micOk()) { requestPermissions(new String[]{Manifest.permission.RECORD_AUDIO}, REQ_MIC + 1); return; }
        String miss = WakeService.missing(this);
        if (!miss.isEmpty()) {
            toast("«Hey Furqon» uchun android/app/src/main/assets/kws/ papkasida yetishmayapti: " + miss);
            return;
        }
        if (Build.VERSION.SDK_INT >= 33 && checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(new String[]{Manifest.permission.POST_NOTIFICATIONS}, REQ_MIC + 2);
            return;
        }
        setWake(true);
    }

    private void setWake(boolean on) {
        wakeOn = on;
        prefs.setWakeEnabled(on);
        if (on) {
            if (WakeService.start(this)) {
                toast("«Hey Furqon» yoqildi: ekran o'chiq bo'lsa ham tinglaydi. O'chirish: shu tugma yoki bildirishnomadagi «O'chirish».");
                askFullScreenIfNeeded();
            } else {
                wakeOn = false;
                prefs.setWakeEnabled(false);
                toast("«Hey Furqon» xizmatini ishga tushirib bo'lmadi.");
            }
        } else {
            WakeService.stop(this);
            toast("«Hey Furqon» o'chirildi. Mikrofon bo'shatildi.");
        }
        updateWakeUi();
    }

    /** Android 14+: ekran o'chiq paytda oyna ochish uchun «to'liq ekran bildirishnomasi» ruxsati kerak bo'lishi mumkin. */
    private void askFullScreenIfNeeded() {
        if (Build.VERSION.SDK_INT < 34) return;
        try {
            if (getSystemService(NotificationManager.class).canUseFullScreenIntent()) return;
            toast("Ekran o'chiq paytda ochilishi uchun FURQON'ga «to'liq ekran bildirishnomalari» ruxsatini bering.");
            startActivity(new Intent(Settings.ACTION_MANAGE_APP_USE_FULL_SCREEN_INTENT, Uri.parse("package:" + getPackageName())));
        } catch (RuntimeException ignored) { }
    }

    private void updateWakeUi() {
        if (wakeChipText != null) wakeChipText.setText(wakeOn ? "Hey Furqon: yoqiq" : "Hey Furqon: o'chiq");
        if (wakeLine != null) wakeLine.setText(wakeOn ? "«Hey Furqon» deb chaqiring (ekran o'chiq bo'lsa ham)" : "");
    }

    private void startWakeSoon() { ui.postDelayed(this::startWake, 700); }

    /** Suhbat tugagach fon xizmatini yana tinglashga qaytaradi (xizmat ishlamayotgan bo'lsa, onResume qayta yoqadi). */
    private void startWake() {
        if (!wakeOn || wakeLaunch || listening || busy || cloudBusy) return;
        if ((tts != null && tts.isSpeaking()) || serverSpeaking) { ui.postDelayed(this::startWake, 1200); return; }
        WakeService.resume(this);
    }

    /** Suhbat paytida (telefon ovoz tanishi mikrofonni ishlatadi) fon tinglashni pauza qiladi. */
    private void stopWake() {
        if (wakeOn) WakeService.pause(this);
        updateWakeUi();
    }

    /** «Hey Furqon» aytilganda xizmat shu oynani ochadi: ekranni yoqamiz va darhol buyruqni tinglaymiz. */
    private void handleWakeIntent(Intent it) {
        if (it == null || !it.getBooleanExtra("wake", false)) return;
        it.removeExtra("wake");
        try { getSystemService(NotificationManager.class).cancel(WakeService.ID_CALL); } catch (RuntimeException ignored) { }
        if (Build.VERSION.SDK_INT >= 27) { setShowWhenLocked(true); setTurnScreenOn(true); }
        wakeLaunch = true;
        ui.postDelayed(() -> {
            wakeLaunch = false;
            if (listening || busy || cloudBusy || !micOk()) { startWake(); return; }
            speakReplies = true;
            if (speakIcon != null) speakIcon.set("sound", GOLD);
            toggleListening();
        }, 400);
    }

    // ------------------------------------------------------------ ovoz: tinglash
    private void toggleListening() {
        if (listening) { stopListening(); return; }
        if (cloudBusy) { toast("Ovoz tanilyapti…"); return; }
        if (!micOk()) {
            requestPermissions(new String[]{Manifest.permission.RECORD_AUDIO}, REQ_MIC);
            return;
        }
        stopWake();
        stopSpeaking();
        if (System.currentTimeMillis() >= cloudOffUntil) startCloudListening();
        else startPhoneListening();
    }

    /** Asosiy yo'l: gapni yozib olib, serverga (Gemini) yuboradi. Telefonning ovoz tanishidan ancha aniq. */
    private void startCloudListening() {
        listening = true;
        micIcon.set("mic", UiKit.BAD);
        orb.setState(OrbView.LISTENING);
        cloudRec = new VoiceRecorder(new VoiceRecorder.Callback() {
            @Override public void onLevel(float amp) { ui.post(() -> orb.setAmplitude(amp)); }

            @Override public void onFinished(short[] pcm, int len) { ui.post(() -> transcribeCloud(pcm, len)); }

            @Override public void onNoSpeech() {
                ui.post(() -> {
                    endListeningUi();
                    toast("Eshitmadim, qayta urinib ko'ring.");
                    startWakeSoon();
                });
            }

            @Override public void onError(String message) {
                ui.post(() -> {
                    endListeningUi();
                    AppLog.add(HomeActivity.this, "Yozib olish xatosi: " + message);
                    cloudOffUntil = System.currentTimeMillis() + 60_000;
                    toast("Mikrofon ochilmadi. Telefonning ovoz tanishiga o'tdim, qayta ayting.");
                    startPhoneListening();
                });
            }
        });
        cloudRec.start();
    }

    private void endListeningUi() {
        listening = false;
        cloudRec = null;
        micIcon.set("mic", Color.BLACK);
        orb.setAmplitude(0f);
        if (!busy && !cloudBusy) orb.setState(OrbView.IDLE);
    }

    private void transcribeCloud(short[] pcm, int len) {
        endListeningUi();
        cloudBusy = true;
        orb.setState(OrbView.THINKING);
        new Thread(() -> {
            Api.Result r;
            try {
                JSONObject body = new JSONObject();
                body.put("audio_b64", Base64.encodeToString(VoiceLogic.toWav(pcm, len, VoiceLogic.RATE), Base64.NO_WRAP));
                body.put("mime", "audio/wav");
                r = Api.post(prefs, "/api/v1/stt", body);
            } catch (Exception e) {
                r = new Api.Result();
                r.error = String.valueOf(e.getMessage());
            }
            final Api.Result res = r;
            ui.post(() -> onTranscribed(res));
        }, "stt").start();
    }

    private void onTranscribed(Api.Result r) {
        cloudBusy = false;
        if (r.ok()) {
            String text = r.json.optString("text", "").trim();
            if (!text.isEmpty()) {
                speakReplies = true;              // ovoz bilan gaplashsa, javob ham ovozda
                speakIcon.set("sound", GOLD);
                send(text);
                return;
            }
            if (!busy) orb.setState(OrbView.IDLE);
            toast("Eshitmadim, qayta urinib ko'ring.");
            startWakeSoon();
            return;
        }
        if (!busy) orb.setState(OrbView.IDLE);
        if (r.code == 401) {
            addBubble(false, ChatLogic.errorText(r.code, r.serverError()), false);
            startWakeSoon();
            return;
        }
        // server ovoz tanishi ishlamadi (kalit yo'q, limit, tarmoq): vaqtincha telefonnikiga o'tamiz
        cloudOffUntil = System.currentTimeMillis() + 120_000;
        AppLog.add(this, "Server ovoz tanishi ishlamadi: " + r.serverError());
        toast("Server ovoz tanishi ishlamadi. Telefonnikiga o'tdim, qayta ayting.");
        startPhoneListening();
    }

    /** Zaxira yo'l: telefonning o'z ovoz tanishi (aniqligi pastroq). */
    private void startPhoneListening() {
        if (!SpeechRecognizer.isRecognitionAvailable(this)) {
            toast("Telefoningizda ovoz tanish xizmati yo'q (Google ilovasi kerak). Matn yozing.");
            startWakeSoon();
            return;
        }
        if (recognizer == null) {
            recognizer = SpeechRecognizer.createSpeechRecognizer(this);
            recognizer.setRecognitionListener(new Listener());
        }
        Intent it = new Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH);
        it.putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM);
        it.putExtra(RecognizerIntent.EXTRA_LANGUAGE, "uz-UZ");
        it.putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, true);
        listening = true;
        micIcon.set("mic", UiKit.BAD);
        orb.setState(OrbView.LISTENING);
        recognizer.startListening(it);
    }

    private void stopListening() {
        if (cloudRec != null) { cloudRec.finishNow(); return; }      // holatni yozuvchi callback yangilaydi
        listening = false;
        micIcon.set("mic", Color.BLACK);
        if (!busy) orb.setState(OrbView.IDLE);
        if (recognizer != null) recognizer.stopListening();
        startWakeSoon();
    }

    @Override
    public void onRequestPermissionsResult(int code, String[] perms, int[] res) {
        super.onRequestPermissionsResult(code, perms, res);
        boolean ok = res.length > 0 && res[0] == PackageManager.PERMISSION_GRANTED;
        if (code == REQ_MIC) {
            if (ok) toggleListening();
            else toast("Mikrofon ruxsatisiz ovozli suhbat ishlamaydi. Matn yozishingiz mumkin.");
        } else if (code == REQ_MIC + 1) {
            if (ok) toggleWake();
            else toast("«Hey Furqon» uchun mikrofon ruxsati kerak.");
        } else if (code == REQ_MIC + 2) {
            if (!ok) toast("Bildirishnoma ruxsatisiz ekran o'chiq paytda oyna ochilmasligi mumkin.");
            setWake(true);
        }
    }

    private final class Listener implements RecognitionListener {
        @Override public void onReadyForSpeech(Bundle p) { }
        @Override public void onBeginningOfSpeech() { }
        @Override public void onRmsChanged(float rms) { orb.setAmplitude(ChatLogic.rmsToAmp(rms)); }
        @Override public void onBufferReceived(byte[] b) { }
        @Override public void onEndOfSpeech() { orb.setAmplitude(0f); }
        @Override public void onEvent(int t, Bundle p) { }

        @Override public void onError(int error) {
            listening = false;
            micIcon.set("mic", Color.BLACK);
            if (!busy) orb.setState(OrbView.IDLE);
            if (error == SpeechRecognizer.ERROR_NO_MATCH || error == SpeechRecognizer.ERROR_SPEECH_TIMEOUT) toast("Eshitmadim, qayta urinib ko'ring.");
            else if (error == SpeechRecognizer.ERROR_NETWORK || error == SpeechRecognizer.ERROR_NETWORK_TIMEOUT) toast("Ovoz tanish uchun internet kerak.");
            else if (error == SpeechRecognizer.ERROR_LANGUAGE_NOT_SUPPORTED || error == SpeechRecognizer.ERROR_LANGUAGE_UNAVAILABLE) toast("Telefon o'zbekcha ovoz tanishni qo'llamaydi. Matn yozing.");
            else if (error != SpeechRecognizer.ERROR_CLIENT) toast("Ovoz tanishda xato (" + error + ")");
            startWakeSoon();
        }

        @Override public void onPartialResults(Bundle b) {
            ArrayList<String> l = b.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION);
            if (l != null && !l.isEmpty()) input.setText(l.get(0));
        }

        @Override public void onResults(Bundle b) {
            listening = false;
            micIcon.set("mic", Color.BLACK);
            ArrayList<String> l = b.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION);
            input.setText("");
            if (l != null && !l.isEmpty() && !l.get(0).trim().isEmpty()) {
                speakReplies = true;          // ovoz bilan gaplashsa, javob ham ovozda
                speakIcon.set("sound", GOLD);
                send(l.get(0).trim());
            } else {
                if (!busy) orb.setState(OrbView.IDLE);
                startWakeSoon();
            }
        }
    }

    // ------------------------------------------------------------ ovoz: gapirish
    private void initTts() {
        tts = new TextToSpeech(this, status -> {
            if (status != TextToSpeech.SUCCESS) return;
            int r = tts.setLanguage(new Locale("uz", "UZ"));
            ttsReady = r != TextToSpeech.LANG_MISSING_DATA && r != TextToSpeech.LANG_NOT_SUPPORTED;
            tts.setOnUtteranceProgressListener(new UtteranceProgressListener() {
                @Override public void onStart(String id) { ui.post(() -> orb.setState(OrbView.SPEAKING)); ui.post(pulse); }
                @Override public void onDone(String id) { ui.post(() -> { if (!tts.isSpeaking()) { orb.setState(OrbView.IDLE); startWakeSoon(); } }); }
                @Override public void onError(String id) { ui.post(() -> orb.setState(OrbView.IDLE)); }
            });
        });
    }

    /** TTS ovoz balandligini bermaydi, shuning uchun gapirayotganda shar «nafas oladi» (sun'iy to'lqin). */
    private final Runnable pulse = new Runnable() {
        @Override public void run() {
            if ((tts != null && tts.isSpeaking()) || serverSpeaking) {
                orb.setAmplitude(0.35f + 0.35f * (float) Math.abs(Math.sin(System.currentTimeMillis() / 140.0)));
                ui.postDelayed(this, 60);
            }
        }
    };

    /** Asosiy yo'l: serverdan o'zbekcha ovoz (MP3) olib ijro etadi. Server ishlamasa telefonning o'z TTS'iga tushadi. */
    private void speak(String text) {
        final List<String> parts = ChatLogic.speechChunks(text, 600);
        if (parts.isEmpty()) return;
        if (tts != null) tts.stop();
        final int gen = ++speakGen;
        stopPlayer();
        serverSpeaking = true;
        orb.setState(OrbView.SPEAKING);
        ui.post(pulse);
        new Thread(() -> {
            ExecutorService ex = Executors.newSingleThreadExecutor();
            int failedAt = -1;
            try {
                Future<File> next = ex.submit((Callable<File>) () -> fetchAudio(parts.get(0)));
                for (int i = 0; i < parts.size() && gen == speakGen; i++) {
                    File cur = next.get();
                    if (i + 1 < parts.size()) {
                        final int j = i + 1;
                        next = ex.submit((Callable<File>) () -> fetchAudio(parts.get(j)));   // keyingisini oldindan tayyorlaydi
                    }
                    if (cur == null) { failedAt = i; break; }
                    playFile(cur, gen);
                    cur.delete();
                }
            } catch (Exception e) {
                failedAt = 0;
            } finally {
                ex.shutdownNow();
            }
            if (gen != speakGen) return;                   // foydalanuvchi to'xtatdi yoki yangi javob keldi
            serverSpeaking = false;
            if (failedAt >= 0) {
                StringBuilder rest = new StringBuilder();
                for (int k = failedAt; k < parts.size(); k++) rest.append(parts.get(k)).append(' ');
                ui.post(() -> speakLocal(rest.toString()));
                return;
            }
            ui.post(() -> { if (tts == null || !tts.isSpeaking()) { orb.setState(OrbView.IDLE); startWakeSoon(); } });
        }).start();
    }

    /** Matnni serverda ovozga aylantirib, vaqtinchalik MP3 fayl qaytaradi (xato bo'lsa null). */
    private File fetchAudio(String text) {
        try {
            Api.Result r = Api.post(prefs, "/api/v1/tts", new JSONObject().put("text", text));
            if (!r.ok()) return null;
            byte[] data = Base64.decode(r.json.optString("audio_b64", ""), Base64.DEFAULT);
            if (data.length == 0) return null;
            File f = File.createTempFile("tts", ".mp3", getCacheDir());
            try (FileOutputStream os = new FileOutputStream(f)) { os.write(data); }
            return f;
        } catch (Exception e) {
            return null;
        }
    }

    /** Orqa oqimda: faylni ijro etib, tugaguncha (yoki gen o'zgarguncha) kutadi. */
    private void playFile(File f, int gen) {
        android.media.MediaPlayer mp = new android.media.MediaPlayer();
        try {
            CountDownLatch done = new CountDownLatch(1);
            mp.setDataSource(f.getPath());
            mp.setOnCompletionListener(m -> done.countDown());
            mp.setOnErrorListener((m, what, extra) -> { done.countDown(); return true; });
            mp.prepare();
            if (gen != speakGen) return;
            player = mp;
            mp.start();
            while (!done.await(200, TimeUnit.MILLISECONDS)) {
                if (gen != speakGen) break;
            }
        } catch (Exception ignored) {
        } finally {
            if (player == mp) player = null;
            try { mp.stop(); } catch (Exception ignored) { }
            try { mp.release(); } catch (Exception ignored) { }
        }
    }

    private void stopPlayer() {
        android.media.MediaPlayer p = player;
        if (p != null) { try { p.stop(); } catch (Exception ignored) { } }
    }

    private void speakLocal(String text) {
        if (!ttsReady) {
            if (!ttsWarned) { ttsWarned = true; toast("Ovoz serveri ishlamadi va telefoningizda o'zbekcha TTS yo'q: javob matn bo'lib qoladi."); }
            return;
        }
        List<String> parts = ChatLogic.speechChunks(text, ChatLogic.TTS_CHUNK);
        for (int i = 0; i < parts.size(); i++) {
            tts.speak(parts.get(i), i == 0 ? TextToSpeech.QUEUE_FLUSH : TextToSpeech.QUEUE_ADD, null, "u" + i);
        }
    }

    private void stopSpeaking() {
        speakGen++;
        serverSpeaking = false;
        stopPlayer();
        if (tts != null) tts.stop();
        orb.setState(busy ? OrbView.THINKING : OrbView.IDLE);
    }

    private void toggleSpeak() {
        speakReplies = !speakReplies;
        sp.edit().putBoolean("speak", speakReplies).apply();
        speakIcon.set("sound", speakReplies ? GOLD : UiKit.MUTED);
        if (!speakReplies) stopSpeaking();
        toast(speakReplies ? "Javoblar ovozda o'qiladi" : "Javoblar faqat matn");
    }

    private void toast(String s) { Toast.makeText(this, s, Toast.LENGTH_LONG).show(); }

    // ------------------------------------------------------------ hayot sikli
    @Override
    protected void onResume() {
        super.onResume();
        resumed = true;
        if (prefs != null && prefs.paired() && feed != null) {
            ui.post(refresh);
            ui.post(clock);
            wakeOn = prefs.wakeEnabled();               // bildirishnomadan o'chirilgan bo'lishi mumkin
            String err = prefs.wakeError();
            if (!err.isEmpty()) {
                prefs.setWakeError("");
                toast("«Hey Furqon» to'xtadi: " + err);
            }
            if (wakeOn && !WakeService.running() && micOk() && !WakeService.start(this)) {
                wakeOn = false;
                prefs.setWakeEnabled(false);
            }
            updateWakeUi();
            startWakeSoon();
        }
    }

    @Override
    protected void onStop() {
        super.onStop();
        if (Build.VERSION.SDK_INT >= 27) setShowWhenLocked(false);     // qulf ustida faqat «Hey Furqon» chaqirganda
    }

    @Override
    protected void onPause() {
        super.onPause();
        resumed = false;
        ui.removeCallbacks(refresh);
        ui.removeCallbacks(clock);
        startWake();                                   // ekran o'chsa ham fon tinglash davom etadi
    }

    @Override
    protected void onDestroy() {
        super.onDestroy();
        ui.removeCallbacksAndMessages(null);
        if (cloudRec != null) { cloudRec.cancel(); cloudRec = null; }
        if (recognizer != null) { recognizer.destroy(); recognizer = null; }
        speakGen++;
        serverSpeaking = false;
        stopPlayer();
        if (tts != null) { tts.stop(); tts.shutdown(); tts = null; }
    }
}
