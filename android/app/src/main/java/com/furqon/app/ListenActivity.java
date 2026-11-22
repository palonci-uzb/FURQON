package com.furqon.app;

import android.Manifest;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.os.Bundle;
import android.speech.RecognitionListener;
import android.speech.RecognizerIntent;
import android.speech.SpeechRecognizer;
import android.view.Gravity;
import android.view.View;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.TextView;

import java.util.ArrayList;

/** «Hi FURQON» ekrani: tinglayapman holati, ovoz to'lqini, to'xtatish va qayta yoqish. Natija Chat ekraniga o'tadi. */
public class ListenActivity extends Screen {
    private static final int REQ_MIC = 92;
    private OrbView orb;
    private WaveView wave;
    private TextView title, sub, retry;
    private SpeechRecognizer rec;
    private boolean active = false;

    @Override int navIndex() { return -1; }

    @Override boolean horizon() { return true; }

    @Override
    void build(LinearLayout body) {
        LinearLayout col = new LinearLayout(this);
        col.setOrientation(LinearLayout.VERTICAL);
        col.setGravity(Gravity.CENTER_HORIZONTAL);
        col.setPadding(Fx.dp(this, 20), Fx.dp(this, 10), Fx.dp(this, 20), Fx.dp(this, 24));

        LinearLayout top = new LinearLayout(this);
        top.setGravity(Gravity.CENTER_VERTICAL);
        IconView x = new IconView(this, "close", Fx.TEXT);
        x.setOnClickListener(v -> finish());
        top.addView(x, new LinearLayout.LayoutParams(Fx.dp(this, 38), Fx.dp(this, 38)));
        col.addView(top, new LinearLayout.LayoutParams(-1, -2));

        col.addView(new LogoView(this), new LinearLayout.LayoutParams(Fx.dp(this, 70), Fx.dp(this, 70)));
        TextView w = label("FURQON", 22, Fx.GOLD, true);
        w.setLetterSpacing(0.25f);
        col.addView(w);

        orb = new OrbView(this);
        col.addView(orb, new LinearLayout.LayoutParams(Fx.dp(this, 260), Fx.dp(this, 260)));
        title = label("Tinglayapman…", 24, Fx.TEXT, true);
        title.setGravity(Gravity.CENTER);
        col.addView(title, lp(0, 0, 0, 0));
        sub = label("«Hi FURQON»", 15, Fx.MUTED, false);
        sub.setGravity(Gravity.CENTER);
        sub.setMaxLines(3);
        col.addView(sub, lp(16, 6, 16, 0));

        wave = new WaveView(this);
        col.addView(wave, new LinearLayout.LayoutParams(-1, Fx.dp(this, 90)));

        FrameLayout stop = new FrameLayout(this);
        stop.setBackground(Fx.outline(this, 0x33132466, 0x88FFFFFF, 26, 1));
        LinearLayout in = new LinearLayout(this);
        in.setGravity(Gravity.CENTER);
        in.setPadding(Fx.dp(this, 26), Fx.dp(this, 12), Fx.dp(this, 26), Fx.dp(this, 12));
        in.addView(new IconView(this, "close", Fx.TEXT), new LinearLayout.LayoutParams(Fx.dp(this, 22), Fx.dp(this, 22)));
        TextView st = label("To'xtatish", 15, Fx.TEXT, false);
        st.setPadding(Fx.dp(this, 8), 0, 0, 0);
        in.addView(st);
        stop.addView(in);
        stop.setOnClickListener(v -> { if (active) stop(); else finish(); });
        col.addView(stop, new LinearLayout.LayoutParams(-2, -2));

        retry = goldButton("Qayta tinglash", v -> start());
        retry.setVisibility(View.GONE);
        col.addView(retry, lp(40, 12, 40, 0));

        String bg = !wakePref() ? "Fon rejimi: o'chiq. Sozlamalarda «Hi FURQON» ni yoqsangiz, bosh sahifa va suhbat ochiq paytda tinglanadi."
            : "«Hi FURQON» ekran ochiq paytda tinglanadi. Ekran o'chiq yoki ilova yopiq bo'lsa tinglamaydi.";
        TextView note = label(bg, 11, Fx.MUTED, false);
        note.setGravity(Gravity.CENTER);
        col.addView(note, lp(10, 14, 10, 0));
        body.addView(col, new LinearLayout.LayoutParams(-1, -1));
    }

    @Override
    protected void onResume() {
        super.onResume();
        if (!active && retry.getVisibility() != View.VISIBLE) start();
    }

    private void start() {
        if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(new String[]{Manifest.permission.RECORD_AUDIO}, REQ_MIC);
            return;
        }
        if (!SpeechRecognizer.isRecognitionAvailable(this)) { fail("Telefonda ovoz tanish xizmati yo'q (Google ilovasi kerak)."); return; }
        retry.setVisibility(View.GONE);
        title.setText("Tinglayapman…");
        sub.setText("«Hi FURQON»");
        orb.setState(OrbView.LISTENING);
        if (rec == null) {
            rec = SpeechRecognizer.createSpeechRecognizer(this);
            rec.setRecognitionListener(new Listener());
        }
        Intent it = new Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH);
        it.putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM);
        it.putExtra(RecognizerIntent.EXTRA_LANGUAGE, "uz-UZ");
        it.putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, true);
        active = true;
        rec.startListening(it);
    }

    private void stop() {
        active = false;
        if (rec != null) rec.cancel();
        orb.setState(OrbView.IDLE);
        wave.setAmplitude(0f);
        title.setText("To'xtatildi");
        sub.setText("Qayta yoqish uchun tugmani bosing");
        retry.setVisibility(View.VISIBLE);
    }

    private void fail(String msg) {
        active = false;
        orb.setState(OrbView.IDLE);
        wave.setAmplitude(0f);
        title.setText("Eshitolmadim");
        sub.setText(msg);
        retry.setVisibility(View.VISIBLE);
    }

    @Override
    public void onRequestPermissionsResult(int code, String[] perms, int[] res) {
        super.onRequestPermissionsResult(code, perms, res);
        if (code != REQ_MIC) return;
        if (res.length > 0 && res[0] == PackageManager.PERMISSION_GRANTED) start();
        else fail("Mikrofon ruxsati berilmagan. Sozlamalar > Maxfiylik va ruxsatlar.");
    }

    private final class Listener implements RecognitionListener {
        @Override public void onReadyForSpeech(Bundle p) { }
        @Override public void onBeginningOfSpeech() { }
        @Override public void onRmsChanged(float rms) { float a = ChatLogic.rmsToAmp(rms); orb.setAmplitude(a); wave.setAmplitude(a); }
        @Override public void onBufferReceived(byte[] b) { }
        @Override public void onEndOfSpeech() { title.setText("Iltimos, kuting…"); orb.setState(OrbView.THINKING); wave.setAmplitude(0f); }
        @Override public void onEvent(int t, Bundle p) { }

        @Override public void onError(int error) {
            if (!active) return;
            if (error == SpeechRecognizer.ERROR_NO_MATCH || error == SpeechRecognizer.ERROR_SPEECH_TIMEOUT) fail("Hech narsa eshitilmadi.");
            else if (error == SpeechRecognizer.ERROR_NETWORK || error == SpeechRecognizer.ERROR_NETWORK_TIMEOUT) fail("Ovoz tanish uchun internet kerak.");
            else if (error == SpeechRecognizer.ERROR_LANGUAGE_NOT_SUPPORTED || error == SpeechRecognizer.ERROR_LANGUAGE_UNAVAILABLE) fail("Telefon o'zbekcha ovoz tanishni qo'llamaydi.");
            else fail("Ovoz tanishda xato (" + error + ")");
        }

        @Override public void onPartialResults(Bundle b) {
            ArrayList<String> l = b.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION);
            if (l != null && !l.isEmpty()) sub.setText("“" + l.get(0) + "”");
        }

        @Override public void onResults(Bundle b) {
            active = false;
            ArrayList<String> l = b.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION);
            String text = l == null || l.isEmpty() ? "" : l.get(0).trim();
            if (text.isEmpty()) { fail("Hech narsa eshitilmadi."); return; }
            String rest = WakeLogic.afterWake(text);             // «Hi FURQON, bugungi reja» desa, faqat buyruq qismi
            if (rest != null) {
                if (rest.isEmpty()) { start(); return; }         // faqat chaqirdi: davom etib tinglaymiz
                text = rest;
            }
            startActivity(new Intent(ListenActivity.this, ChatActivity.class).putExtra("text", text).putExtra("speak", true));
            finish();
        }
    }

    @Override
    protected void onPause() {
        super.onPause();
        if (rec != null) rec.cancel();
        active = false;
    }

    @Override
    protected void onDestroy() {
        if (rec != null) { rec.destroy(); rec = null; }
        super.onDestroy();
    }
}
