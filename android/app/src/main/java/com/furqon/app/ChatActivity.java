package com.furqon.app;

import android.Manifest;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.os.Bundle;
import android.speech.RecognitionListener;
import android.speech.RecognizerIntent;
import android.speech.SpeechRecognizer;
import android.speech.tts.TextToSpeech;
import android.speech.tts.UtteranceProgressListener;
import android.text.InputType;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.inputmethod.EditorInfo;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.HorizontalScrollView;
import android.widget.LinearLayout;
import android.widget.PopupMenu;
import android.widget.ScrollView;
import android.widget.TextView;

import org.json.JSONArray;
import org.json.JSONObject;

import java.text.SimpleDateFormat;
import java.util.ArrayList;
import java.util.Date;
import java.util.List;
import java.util.Locale;

/** Suhbat: AI va foydalanuvchi xabarlari, ovozli kiritish, javobni ovozda o'qish. Mantiq oldingi bosh ekrandan ko'chirilgan. */
public class ChatActivity extends Screen {
    private static final int REQ_MIC = 91, MAX_HISTORY = 60;
    private static final int USER_BUBBLE = Color.parseColor("#2557D6");

    private LinearLayout feed;
    private ScrollView scroll;
    private EditText input;
    private IconView micIcon, speakIcon;
    private WaveView wave;
    private SharedPreferences sp;
    private SpeechRecognizer recognizer;
    private TextToSpeech tts;
    private View typing;
    private boolean busy = false, listening = false, speakReplies, ttsReady = false, ttsWarned = false;

    @Override int navIndex() { return 1; }

    @Override boolean listensForWake() { return true; }

    @Override
    void build(LinearLayout body) {
        sp = getSharedPreferences("furqon_chat", Context.MODE_PRIVATE);
        speakReplies = sp.getBoolean("speak", false);

        // sarlavha
        LinearLayout head = new LinearLayout(this);
        head.setOrientation(LinearLayout.HORIZONTAL);
        head.setGravity(Gravity.CENTER_VERTICAL);
        head.setPadding(Fx.dp(this, 16), Fx.dp(this, 8), Fx.dp(this, 10), Fx.dp(this, 8));
        head.addView(new LogoView(this), new LinearLayout.LayoutParams(Fx.dp(this, 40), Fx.dp(this, 40)));
        LinearLayout names = new LinearLayout(this);
        names.setOrientation(LinearLayout.VERTICAL);
        names.setPadding(Fx.dp(this, 10), 0, 0, 0);
        TextView nm = label("FURQON", 18, Fx.GOLD, true);
        nm.setLetterSpacing(0.15f);
        names.addView(nm);
        names.addView(label("Shaxsiy AI yordamchi", 11, Fx.MUTED, false));
        head.addView(names, new LinearLayout.LayoutParams(0, -2, 1f));
        IconView more = new IconView(this, "more", Fx.TEXT);
        more.setOnClickListener(this::menu);
        head.addView(more, new LinearLayout.LayoutParams(Fx.dp(this, 40), Fx.dp(this, 40)));
        body.addView(head, new LinearLayout.LayoutParams(-1, -2));

        scroll = new ScrollView(this);
        scroll.setVerticalScrollBarEnabled(false);
        feed = new LinearLayout(this);
        feed.setOrientation(LinearLayout.VERTICAL);
        feed.setPadding(Fx.dp(this, 12), Fx.dp(this, 4), Fx.dp(this, 12), Fx.dp(this, 8));
        scroll.addView(feed, new ViewGroup.LayoutParams(-1, ViewGroup.LayoutParams.WRAP_CONTENT));
        body.addView(scroll, new LinearLayout.LayoutParams(-1, 0, 1f));

        wave = new WaveView(this);
        wave.setMinLevel(0.04f);
        wave.setVisibility(View.GONE);
        body.addView(wave, new LinearLayout.LayoutParams(-1, Fx.dp(this, 44)));

        body.addView(chips(), lp(10, 2, 10, 6));
        body.addView(inputBar(), lp(12, 0, 12, 4));

        restoreHistory();
        if (feed.getChildCount() == 0) {
            addBubble(false, ChatLogic.greeting(java.util.Calendar.getInstance().get(java.util.Calendar.HOUR_OF_DAY))
                + "! Men FURQON, sizning AI yordamchingiz. Bugun sizga qanday yordam bera olaman?", false);
        }
        initTts();
        handleIntent(getIntent());
    }

    @Override
    protected void onNewIntent(Intent i) {
        super.onNewIntent(i);
        setIntent(i);
        handleIntent(i);
    }

    private void handleIntent(Intent i) {
        if (i == null) return;
        String pre = i.getStringExtra("prefill");
        if (pre != null) { input.setText(pre); input.setSelection(pre.length()); input.requestFocus(); i.removeExtra("prefill"); }
        String text = i.getStringExtra("text");
        if (text != null && !text.isEmpty()) {
            if (i.getBooleanExtra("speak", false)) { speakReplies = true; speakIcon.set("sound", Fx.GOLD); }
            i.removeExtra("text");
            ui.postDelayed(() -> send(text), 250);
        }
    }

    private void menu(View anchor) {
        PopupMenu m = new PopupMenu(this, anchor);
        m.getMenu().add(0, 1, 0, speakReplies ? "Ovozli javobni o'chirish" : "Javobni ovozda o'qish");
        m.getMenu().add(0, 2, 1, "Tarixni tozalash");
        m.setOnMenuItemClickListener(it -> {
            if (it.getItemId() == 1) toggleSpeak();
            else { sp.edit().putString("hist", "[]").apply(); feed.removeAllViews(); }
            return true;
        });
        m.show();
    }

    private View chips() {
        HorizontalScrollView hs = new HorizontalScrollView(this);
        hs.setHorizontalScrollBarEnabled(false);
        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.HORIZONTAL);
        String[][] items = {{"calendar", "Reja", "/kun"}, {"bolt", "Bugun", "/today"}, {"book", "Lug'at", "/vocab"},
            {"brain", "Miya", "/brain"}, {"apps", "Ilovalar", "/usage"}};
        for (String[] it : items) {
            LinearLayout c = new LinearLayout(this);
            c.setGravity(Gravity.CENTER_VERTICAL);
            c.setBackground(Fx.outline(this, 0x66132466, 0x66F2B84B, 16, 1));
            c.setPadding(Fx.dp(this, 10), Fx.dp(this, 6), Fx.dp(this, 14), Fx.dp(this, 6));
            c.addView(new IconView(this, it[0], Fx.GOLD), new LinearLayout.LayoutParams(Fx.dp(this, 24), Fx.dp(this, 24)));
            c.addView(label(it[1], 13, Fx.TEXT, true));
            final String cmd = it[2];
            c.setOnClickListener(v -> send(cmd));
            LinearLayout.LayoutParams p = new LinearLayout.LayoutParams(-2, -2);
            p.setMargins(0, 0, Fx.dp(this, 8), 0);
            row.addView(c, p);
        }
        hs.addView(row);
        return hs;
    }

    private View inputBar() {
        LinearLayout bar = new LinearLayout(this);
        bar.setOrientation(LinearLayout.HORIZONTAL);
        bar.setGravity(Gravity.CENTER_VERTICAL);
        bar.setBackground(Fx.outline(this, 0xE60A1546, Fx.GOLD, 28, 1.2f));
        bar.setPadding(Fx.dp(this, 16), Fx.dp(this, 3), Fx.dp(this, 5), Fx.dp(this, 3));
        input = new EditText(this);
        input.setHint("Xabar yozing…");
        input.setHintTextColor(Fx.MUTED);
        input.setTextColor(Fx.TEXT);
        input.setTextSize(15);
        input.setBackground(null);
        input.setMaxLines(4);
        input.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_MULTI_LINE | InputType.TYPE_TEXT_FLAG_CAP_SENTENCES);
        input.setImeOptions(EditorInfo.IME_ACTION_SEND);
        input.setOnEditorActionListener((v, id, e) -> { if (id == EditorInfo.IME_ACTION_SEND) { sendFromInput(); return true; } return false; });
        bar.addView(input, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        speakIcon = new IconView(this, "sound", speakReplies ? Fx.GOLD : Fx.MUTED);
        speakIcon.setOnClickListener(v -> toggleSpeak());
        bar.addView(speakIcon, new LinearLayout.LayoutParams(Fx.dp(this, 40), Fx.dp(this, 40)));
        micIcon = new IconView(this, "mic", Fx.GOLD);
        micIcon.setOnClickListener(v -> toggleListening());
        bar.addView(micIcon, new LinearLayout.LayoutParams(Fx.dp(this, 42), Fx.dp(this, 42)));
        FrameLayout send = new FrameLayout(this);
        send.setBackground(Fx.oval(Fx.BLUE));
        send.addView(new IconView(this, "send", Color.WHITE), new FrameLayout.LayoutParams(-1, -1));
        send.setOnClickListener(v -> sendFromInput());
        LinearLayout.LayoutParams sp2 = new LinearLayout.LayoutParams(Fx.dp(this, 44), Fx.dp(this, 44));
        sp2.setMargins(Fx.dp(this, 4), 0, 0, 0);
        bar.addView(send, sp2);
        return bar;
    }

    // ------------------------------------------------------------ xabarlar
    private static String hhmm() { return new SimpleDateFormat("HH:mm", Locale.US).format(new Date()); }

    private void addBubble(boolean mine, String text, boolean save) {
        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setGravity(mine ? Gravity.END : Gravity.START);
        if (!mine) {
            FrameLayout av = new FrameLayout(this);
            av.setBackground(Fx.outline(this, 0x33132466, Fx.GOLD, 18, 1));
            av.addView(new IconView(this, "star", Fx.GOLD), new FrameLayout.LayoutParams(-1, -1));
            LinearLayout.LayoutParams ap = new LinearLayout.LayoutParams(Fx.dp(this, 36), Fx.dp(this, 36));
            ap.setMargins(0, Fx.dp(this, 2), Fx.dp(this, 8), 0);
            row.addView(av, ap);
        }
        LinearLayout b = new LinearLayout(this);
        b.setOrientation(LinearLayout.VERTICAL);
        b.setBackground(mine ? Fx.fill(this, USER_BUBBLE, 18) : Fx.glass(this, 18, Fx.EDGE));
        b.setPadding(Fx.dp(this, 14), Fx.dp(this, 10), Fx.dp(this, 14), Fx.dp(this, 7));
        TextView t = label(text, 15, Fx.TEXT, false);
        t.setTextIsSelectable(true);
        t.setLineSpacing(0f, 1.15f);
        b.addView(t);
        TextView time = label(hhmm() + (mine ? "  ✓✓" : ""), 10, mine ? 0xB3FFFFFF : Fx.MUTED, false);
        time.setGravity(Gravity.END);
        b.addView(time, new LinearLayout.LayoutParams(-1, -2));
        LinearLayout.LayoutParams bp = new LinearLayout.LayoutParams(-2, -2);
        if (mine) bp.setMargins(Fx.dp(this, 56), 0, 0, 0); else bp.setMargins(0, 0, Fx.dp(this, 40), 0);
        row.addView(b, bp);
        LinearLayout.LayoutParams rp = new LinearLayout.LayoutParams(-1, -2);
        rp.setMargins(0, Fx.dp(this, 4), 0, Fx.dp(this, 4));
        feed.addView(row, rp);
        row.setAlpha(0f);
        row.setTranslationY(Fx.dp(this, 8));
        row.animate().alpha(1f).translationY(0f).setDuration(220).start();
        if (save) saveHistory(mine, text);
        scroll.post(() -> scroll.fullScroll(View.FOCUS_DOWN));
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
        wakePause();
        stopSpeaking();
        addBubble(true, text, true);
        LinearLayout tr = new LinearLayout(this);
        tr.setGravity(Gravity.CENTER_VERTICAL);
        tr.setBackground(Fx.glass(this, 16, Fx.EDGE));
        tr.setPadding(Fx.dp(this, 14), Fx.dp(this, 8), Fx.dp(this, 14), Fx.dp(this, 8));
        tr.addView(new TypingView(this));
        FrameLayout wrap = new FrameLayout(this);
        wrap.addView(tr, new FrameLayout.LayoutParams(-2, -2));
        typing = wrap;
        LinearLayout.LayoutParams tp = new LinearLayout.LayoutParams(-2, -2);
        tp.setMargins(Fx.dp(this, 44), Fx.dp(this, 2), 0, Fx.dp(this, 4));
        feed.addView(wrap, tp);
        scroll.post(() -> scroll.fullScroll(View.FOCUS_DOWN));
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
        if (isFinishing()) return;
        if (typing != null) { feed.removeView(typing); typing = null; }
        if (!r.ok()) {
            addBubble(false, ChatLogic.errorText(r.code, r.serverError()), false);
            wakeResume();
            return;
        }
        StringBuilder spoken = new StringBuilder();
        JSONArray msgs = r.json.optJSONArray("messages");
        for (int i = 0; msgs != null && i < msgs.length(); i++) {
            String m = msgs.optString(i);
            addBubble(false, m, true);
            spoken.append(m).append(". ");
        }
        if (speakReplies) speak(spoken.toString()); else wakeResume();
    }

    // ------------------------------------------------------------ ovoz: tinglash
    private boolean micOk() {
        return checkSelfPermission(Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED;
    }

    private void toggleListening() {
        if (listening) { stopListening(); return; }
        if (!micOk()) { requestPermissions(new String[]{Manifest.permission.RECORD_AUDIO}, REQ_MIC); return; }
        if (!SpeechRecognizer.isRecognitionAvailable(this)) {
            toast("Telefoningizda ovoz tanish xizmati yo'q (Google ilovasi kerak). Matn yozing.");
            return;
        }
        wakePause();
        stopSpeaking();
        if (recognizer == null) {
            recognizer = SpeechRecognizer.createSpeechRecognizer(this);
            recognizer.setRecognitionListener(new Listener());
        }
        Intent it = new Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH);
        it.putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM);
        it.putExtra(RecognizerIntent.EXTRA_LANGUAGE, "uz-UZ");
        it.putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, true);
        listening = true;
        micIcon.set("mic", Fx.BAD);
        wave.setVisibility(View.VISIBLE);
        recognizer.startListening(it);
    }

    private void stopListening() {
        listening = false;
        micIcon.set("mic", Fx.GOLD);
        wave.setVisibility(View.GONE);
        if (recognizer != null) recognizer.stopListening();
        wakeResume();
    }

    @Override
    public void onRequestPermissionsResult(int code, String[] perms, int[] res) {
        super.onRequestPermissionsResult(code, perms, res);
        if (code != REQ_MIC) return;
        if (res.length > 0 && res[0] == PackageManager.PERMISSION_GRANTED) toggleListening();
        else toast("Mikrofon ruxsatisiz ovozli suhbat ishlamaydi. Matn yozishingiz mumkin.");
    }

    private final class Listener implements RecognitionListener {
        @Override public void onReadyForSpeech(Bundle p) { }
        @Override public void onBeginningOfSpeech() { }
        @Override public void onRmsChanged(float rms) { wave.setAmplitude(ChatLogic.rmsToAmp(rms)); }
        @Override public void onBufferReceived(byte[] b) { }
        @Override public void onEndOfSpeech() { wave.setAmplitude(0f); }
        @Override public void onEvent(int t, Bundle p) { }

        @Override public void onError(int error) {
            listening = false;
            micIcon.set("mic", Fx.GOLD);
            wave.setVisibility(View.GONE);
            if (error == SpeechRecognizer.ERROR_NO_MATCH || error == SpeechRecognizer.ERROR_SPEECH_TIMEOUT) toast("Eshitmadim, qayta urinib ko'ring.");
            else if (error == SpeechRecognizer.ERROR_NETWORK || error == SpeechRecognizer.ERROR_NETWORK_TIMEOUT) toast("Ovoz tanish uchun internet kerak.");
            else if (error == SpeechRecognizer.ERROR_LANGUAGE_NOT_SUPPORTED || error == SpeechRecognizer.ERROR_LANGUAGE_UNAVAILABLE) toast("Telefon o'zbekcha ovoz tanishni qo'llamaydi. Matn yozing.");
            else if (error != SpeechRecognizer.ERROR_CLIENT) toast("Ovoz tanishda xato (" + error + ")");
            wakeResume();
        }

        @Override public void onPartialResults(Bundle b) {
            ArrayList<String> l = b.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION);
            if (l != null && !l.isEmpty()) input.setText(l.get(0));
        }

        @Override public void onResults(Bundle b) {
            listening = false;
            micIcon.set("mic", Fx.GOLD);
            wave.setVisibility(View.GONE);
            ArrayList<String> l = b.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION);
            input.setText("");
            if (l != null && !l.isEmpty() && !l.get(0).trim().isEmpty()) {
                speakReplies = true;          // ovoz bilan gaplashsa, javob ham ovozda
                speakIcon.set("sound", Fx.GOLD);
                send(l.get(0).trim());
            } else wakeResume();
        }
    }

    // ------------------------------------------------------------ ovoz: gapirish
    private void initTts() {
        tts = new TextToSpeech(this, status -> {
            if (status != TextToSpeech.SUCCESS) return;
            int r = tts.setLanguage(new Locale("uz", "UZ"));
            ttsReady = r != TextToSpeech.LANG_MISSING_DATA && r != TextToSpeech.LANG_NOT_SUPPORTED;
            tts.setOnUtteranceProgressListener(new UtteranceProgressListener() {
                @Override public void onStart(String id) { ui.post(() -> wave.setVisibility(View.VISIBLE)); ui.post(pulse); }
                @Override public void onDone(String id) { ui.post(() -> { if (tts != null && !tts.isSpeaking()) { wave.setVisibility(View.GONE); wakeResume(); } }); }
                @Override public void onError(String id) { ui.post(() -> { wave.setVisibility(View.GONE); wakeResume(); }); }
            });
        });
    }

    /** TTS ovoz balandligini bermaydi: gapirayotganda to'lqin sun'iy «nafas» bilan harakatlanadi. */
    private final Runnable pulse = new Runnable() {
        @Override public void run() {
            if (tts != null && tts.isSpeaking()) {
                wave.setAmplitude(0.3f + 0.35f * (float) Math.abs(Math.sin(System.currentTimeMillis() / 140.0)));
                ui.postDelayed(this, 60);
            }
        }
    };

    private void speak(String text) {
        if (!ttsReady) {
            if (!ttsWarned) { ttsWarned = true; toast("Telefoningizda o'zbekcha ovoz (TTS) topilmadi: javoblar matn bo'lib qoladi. Sozlamalar > Matnni ovozga aylantirish."); }
            wakeResume();
            return;
        }
        List<String> parts = ChatLogic.speechChunks(text, ChatLogic.TTS_CHUNK);
        for (int i = 0; i < parts.size(); i++) {
            tts.speak(parts.get(i), i == 0 ? TextToSpeech.QUEUE_FLUSH : TextToSpeech.QUEUE_ADD, null, "u" + i);
        }
    }

    private void stopSpeaking() {
        if (tts != null) tts.stop();
        if (wave != null && !listening) wave.setVisibility(View.GONE);
    }

    private void toggleSpeak() {
        speakReplies = !speakReplies;
        sp.edit().putBoolean("speak", speakReplies).apply();
        speakIcon.set("sound", speakReplies ? Fx.GOLD : Fx.MUTED);
        if (!speakReplies) stopSpeaking();
        toast(speakReplies ? "Javoblar ovozda o'qiladi" : "Javoblar faqat matn");
    }

    @Override
    protected void onDestroy() {
        if (recognizer != null) { recognizer.destroy(); recognizer = null; }
        if (tts != null) { tts.stop(); tts.shutdown(); tts = null; }
        super.onDestroy();
    }
}
