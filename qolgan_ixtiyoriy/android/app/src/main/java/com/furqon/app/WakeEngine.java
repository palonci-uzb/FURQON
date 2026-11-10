package com.furqon.app;

import android.Manifest;
import android.app.Activity;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.speech.RecognitionListener;
import android.speech.RecognizerIntent;
import android.speech.SpeechRecognizer;

import java.util.ArrayList;

/**
 * «Hi/Hey Furqon» uyg'otish: ekran ochiq turganda telefonning ovoz tanishini siklda tinglaydi.
 * Sherpa-ONNX emas: fon rejimi (ekran o'chiq) yo'q. Internet kerak (Google ovoz tanishi).
 */
final class WakeEngine {
    interface Callback {
        /** rest: uyg'otish iborasidan keyingi gap (bo'sh bo'lishi mumkin). */
        void onWake(String rest);

        void onGaveUp(int error);
    }

    private final Activity a;
    private final Callback cb;
    private final Handler ui = new Handler(Looper.getMainLooper());
    private SpeechRecognizer rec;
    private boolean running = false, wanted = false;
    private int errors = 0;

    WakeEngine(Activity a, Callback cb) {
        this.a = a;
        this.cb = cb;
    }

    boolean isRunning() { return running; }

    static boolean micOk(Activity a) {
        return a.checkSelfPermission(Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED;
    }

    void start() {
        wanted = true;
        errors = 0;
        begin();
    }

    void stop() {
        wanted = false;
        running = false;
        ui.removeCallbacksAndMessages(null);
        if (rec != null) { try { rec.cancel(); } catch (RuntimeException ignored) { } }
    }

    void destroy() {
        stop();
        if (rec != null) { rec.destroy(); rec = null; }
    }

    private void again(long ms) {
        ui.postDelayed(this::begin, ms);
    }

    private void begin() {
        if (!wanted || running || !micOk(a)) return;
        if (!SpeechRecognizer.isRecognitionAvailable(a)) { wanted = false; cb.onGaveUp(-1); return; }
        if (rec == null) {
            rec = SpeechRecognizer.createSpeechRecognizer(a);
            rec.setRecognitionListener(new RecognitionListener() {
                @Override public void onReadyForSpeech(Bundle p) { }
                @Override public void onBeginningOfSpeech() { }
                @Override public void onRmsChanged(float v) { }
                @Override public void onBufferReceived(byte[] b) { }
                @Override public void onEndOfSpeech() { }
                @Override public void onEvent(int t, Bundle p) { }
                @Override public void onPartialResults(Bundle b) { }

                @Override public void onError(int error) {
                    running = false;
                    if (!wanted || error == SpeechRecognizer.ERROR_CLIENT) return;
                    if (error == SpeechRecognizer.ERROR_NO_MATCH || error == SpeechRecognizer.ERROR_SPEECH_TIMEOUT) { errors = 0; again(300); return; }
                    errors++;
                    if (errors >= 5) { wanted = false; cb.onGaveUp(error); return; }
                    again(1500L * errors);
                }

                @Override public void onResults(Bundle b) {
                    running = false;
                    errors = 0;
                    ArrayList<String> l = b.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION);
                    String rest = null;
                    for (int i = 0; l != null && i < l.size() && rest == null; i++) rest = WakeLogic.afterWake(l.get(i));
                    if (rest == null) { again(200); return; }
                    wanted = false;
                    cb.onWake(rest);
                }
            });
        }
        Intent it = new Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH);
        it.putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM);
        it.putExtra(RecognizerIntent.EXTRA_LANGUAGE, "uz-UZ");
        it.putExtra(RecognizerIntent.EXTRA_MAX_RESULTS, 5);
        running = true;
        try { rec.startListening(it); } catch (RuntimeException e) { running = false; again(2000); }
    }
}
