package com.furqon.app;

import com.k2fsa.sherpa.onnx.KeywordSpotter;
import com.k2fsa.sherpa.onnx.KeywordSpotterConfig;
import com.k2fsa.sherpa.onnx.OnlineStream;

import android.Manifest;
import android.annotation.SuppressLint;
import android.app.Notification;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.content.pm.ServiceInfo;
import android.media.AudioFormat;
import android.media.AudioRecord;
import android.media.MediaRecorder;
import android.os.Build;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;
import android.os.VibrationEffect;
import android.os.Vibrator;

import java.io.IOException;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import java.util.concurrent.atomic.AtomicBoolean;

/**
 * «Hey Furqon» fon xizmati: ekran o'chiq yoki qulflangan bo'lsa ham mikrofonni tinglaydi.
 * Aniqlash telefonning o'zida (sherpa-onnx kalit so'z aniqlagichi, internet va akkaunt kerak emas).
 * So'z aniqlansa mikrofon bo'shatiladi, ekran yoqiladi va HomeActivity buyruqni tinglaydi.
 * To'liq o'chirish: stop() yoki bildirishnomadagi «O'chirish».
 */
public class WakeService extends Service {
    /** Model fayllari papkasi: android/app/src/main/assets/kws/ (encoder, decoder, joiner, tokens.txt, keywords.txt) */
    static final String DIR = "kws";
    private static final int SAMPLE_RATE = 16000;
    /** Sozlash: aniqlamasa THRESHOLD'ni kamaytiring (0.15), tez-tez xato ishga tushsa oshiring (0.35). */
    private static final float KEYWORDS_SCORE = 1.5f;
    private static final float KEYWORDS_THRESHOLD = 0.25f;
    static final int ID_FG = 7101;
    static final int ID_CALL = 7102;
    private static final long PAUSE_MAX_MS = 45_000;     // pauza hech qachon abadiy qolib ketmasin

    private static WakeService inst;                       // bitta jarayon ichida

    private final Handler h = new Handler(Looper.getMainLooper());
    private final Runnable autoResume = this::startDetect;
    private final Object lock = new Object();             // bir vaqtda faqat bitta tinglovchi oqim
    private KeywordSpotter spotter;                        // model bir marta yuklanadi (lock ichida)
    private Thread worker;
    private AtomicBoolean workerStop;
    private boolean detecting = false;

    // ------------------------------------------------------------ tashqi boshqaruv
    static boolean running() { return inst != null; }

    static boolean micOk(Context c) {
        return c.checkSelfPermission(Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED;
    }

    /** Bo'sh qator: hammasi joyida. Aks holda assets/kws/ ichida yetishmayotgan fayllar ro'yxati. */
    static String missing(Context c) {
        String[] names;
        try { names = c.getAssets().list(DIR); } catch (IOException e) { names = null; }
        if (names == null || names.length == 0) return "assets/kws papkasi bo'sh yoki yo'q";
        List<String> miss = new ArrayList<>();
        if (pick(names, "encoder", true) == null) miss.add("encoder…onnx");
        if (pick(names, "decoder", false) == null) miss.add("decoder…onnx");
        if (pick(names, "joiner", true) == null) miss.add("joiner…onnx");
        if (!Arrays.asList(names).contains("tokens.txt")) miss.add("tokens.txt");
        if (!Arrays.asList(names).contains("keywords.txt")) miss.add("keywords.txt");
        return String.join(", ", miss);
    }

    private static String pick(String[] names, String prefix, boolean preferInt8) {
        String fp32 = null, int8 = null;
        for (String n : names) {
            if (!n.startsWith(prefix) || !n.endsWith(".onnx")) continue;
            if (n.endsWith(".int8.onnx")) int8 = n; else fp32 = n;
        }
        if (preferInt8) return int8 != null ? int8 : fp32;
        return fp32 != null ? fp32 : int8;
    }

    /** Faqat ilova ekranda turganda chaqiring (Android 14+ mikrofon xizmatini fondan boshlashga ruxsat bermaydi). */
    static boolean start(Context c) {
        try {
            Intent i = new Intent(c, WakeService.class);
            if (Build.VERSION.SDK_INT >= 26) c.startForegroundService(i); else c.startService(i);
            return true;
        } catch (RuntimeException e) {
            AppLog.add(c, "Hey Furqon xizmati boshlanmadi: " + e.getMessage());
            return false;
        }
    }

    static void stop(Context c) {
        c.stopService(new Intent(c, WakeService.class));
    }

    /** Suhbat paytida (SpeechRecognizer mikrofonni ishlatganda) tinglashni to'xtatib turadi. */
    static void pause(Context c) {
        final WakeService s = inst;
        if (s != null) s.h.post(s::pauseNow);
    }

    static void resume(Context c) {
        final WakeService s = inst;
        if (s != null) s.h.post(s::resumeNow);
    }

    // ------------------------------------------------------------ hayot sikli
    @Override
    public void onCreate() {
        super.onCreate();
        inst = this;
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        inst = this;
        try {
            Notification n = ongoing("Ishga tushmoqda…");
            if (Build.VERSION.SDK_INT >= 29) startForeground(ID_FG, n, ServiceInfo.FOREGROUND_SERVICE_TYPE_MICROPHONE);
            else startForeground(ID_FG, n);
        } catch (RuntimeException e) {
            fail(e);
            return START_NOT_STICKY;
        }
        if (!Prefs.of(this).wakeEnabled() || !micOk(this)) {
            stopSelf();
            return START_NOT_STICKY;
        }
        startDetect();
        return START_NOT_STICKY;
    }

    @Override
    public IBinder onBind(Intent intent) { return null; }

    @Override
    public void onDestroy() {
        h.removeCallbacksAndMessages(null);
        stopDetect();
        new Thread(() -> {                                  // modelni bo'shatish asosiy oqimni to'xtatmasin
            synchronized (lock) {
                if (spotter != null) {
                    try { spotter.release(); } catch (Throwable ignored) { }
                    spotter = null;
                }
            }
        }, "furqon-kws-free").start();
        try { getSystemService(NotificationManager.class).cancel(ID_CALL); } catch (RuntimeException ignored) { }
        if (inst == this) inst = null;
        super.onDestroy();
    }

    // ------------------------------------------------------------ aniqlash
    private void startDetect() {
        h.removeCallbacks(autoResume);
        if (detecting) return;
        if (!Prefs.of(this).wakeEnabled()) { stopSelf(); return; }
        detecting = true;
        final AtomicBoolean stop = new AtomicBoolean(false);
        workerStop = stop;
        worker = new Thread(() -> runWorker(stop), "furqon-kws");
        worker.start();
        updateNotif("«Hey Furqon» deb chaqiring");
    }

    private void stopDetect() {
        detecting = false;
        if (workerStop != null) workerStop.set(true);
        Thread t = worker;
        worker = null;
        workerStop = null;
        if (t != null && t != Thread.currentThread()) {
            try { t.join(1000); } catch (InterruptedException e) { Thread.currentThread().interrupt(); }
        }
    }

    /** Mikrofondan 100 ms'lik bo'laklarni olib, kalit so'z aniqlagichga beradi. */
    private void runWorker(AtomicBoolean stop) {
        synchronized (lock) {
            AudioRecord rec = null;
            OnlineStream stream = null;
            try {
                if (stop.get()) return;
                if (spotter == null) spotter = buildSpotter();
                if (stop.get()) return;
                stream = spotter.createStream("");
                rec = openMic();
                if (stop.get()) return;
                rec.startRecording();
                if (rec.getRecordingState() != AudioRecord.RECORDSTATE_RECORDING) {
                    throw new IllegalStateException("Mikrofon band (boshqa ilova ishlatyapti)");
                }
                short[] pcm = new short[SAMPLE_RATE / 10];
                float[] buf = new float[pcm.length];
                while (!stop.get()) {
                    int n = rec.read(pcm, 0, pcm.length);
                    if (n < 0) throw new IllegalStateException("Mikrofon xatosi: " + n);
                    if (n == 0) continue;
                    for (int i = 0; i < n; i++) buf[i] = pcm[i] / 32768f;
                    stream.acceptWaveform(n == buf.length ? buf : Arrays.copyOf(buf, n), SAMPLE_RATE);
                    while (spotter.isReady(stream)) spotter.decode(stream);
                    String kw = spotter.getResult(stream).getKeyword();
                    if (kw != null && !kw.isEmpty()) {
                        spotter.reset(stream);
                        if (!stop.get()) h.post(this::onWakeWord);
                        break;
                    }
                }
            } catch (Throwable t) {
                if (!stop.get()) {
                    final String m = t.getMessage() == null ? t.getClass().getSimpleName() : t.getMessage();
                    h.post(() -> fail(new IllegalStateException(m)));
                }
            } finally {
                if (rec != null) {
                    try { rec.stop(); } catch (Throwable ignored) { }
                    try { rec.release(); } catch (Throwable ignored) { }
                }
                if (stream != null) {
                    try { stream.release(); } catch (Throwable ignored) { }
                }
            }
        }
    }

    @SuppressLint("MissingPermission")
    private AudioRecord openMic() {
        int minBuf = AudioRecord.getMinBufferSize(SAMPLE_RATE, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT);
        int size = Math.max(minBuf, SAMPLE_RATE);
        int[] sources = {MediaRecorder.AudioSource.VOICE_RECOGNITION, MediaRecorder.AudioSource.MIC};
        for (int src : sources) {
            AudioRecord r = new AudioRecord(src, SAMPLE_RATE, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT, size);
            if (r.getState() == AudioRecord.STATE_INITIALIZED) return r;
            r.release();
        }
        throw new IllegalStateException("Mikrofon ochilmadi");
    }

    /** Fayl nomlari modelning versiyasiga qarab farq qilishi mumkin, shuning uchun papkadan qidiramiz. */
    private KeywordSpotter buildSpotter() throws IOException {
        String[] names = getAssets().list(DIR);
        String miss = missing(this);
        if (names == null || !miss.isEmpty()) throw new IllegalStateException("kws papkasida yetishmayapti: " + miss);
        KeywordSpotterConfig cfg = new KeywordSpotterConfig();
        cfg.getModelConfig().getTransducer().setEncoder(DIR + "/" + pick(names, "encoder", true));
        cfg.getModelConfig().getTransducer().setDecoder(DIR + "/" + pick(names, "decoder", false));
        cfg.getModelConfig().getTransducer().setJoiner(DIR + "/" + pick(names, "joiner", true));
        cfg.getModelConfig().setTokens(DIR + "/tokens.txt");
        cfg.getModelConfig().setNumThreads(1);
        cfg.setKeywordsFile(DIR + "/keywords.txt");
        cfg.setKeywordsScore(KEYWORDS_SCORE);
        cfg.setKeywordsThreshold(KEYWORDS_THRESHOLD);
        return new KeywordSpotter(getAssets(), cfg);
    }

    private void pauseNow() {
        if (inst != this) return;
        stopDetect();
        h.removeCallbacks(autoResume);
        h.postDelayed(autoResume, PAUSE_MAX_MS);
    }

    private void resumeNow() {
        if (inst != this) return;
        startDetect();
    }

    private void onWakeWord() {
        if (!detecting) return;
        stopDetect();                                     // mikrofon HomeActivity uchun bo'shaydi
        h.removeCallbacks(autoResume);
        h.postDelayed(autoResume, PAUSE_MAX_MS);
        updateNotif("Buyruqni tinglayapman…");
        buzz();
        launchUi();
    }

    private void launchUi() {
        Intent i = new Intent(this, HomeActivity.class).putExtra("wake", true)
            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_SINGLE_TOP | Intent.FLAG_ACTIVITY_CLEAR_TOP);
        PendingIntent pi = PendingIntent.getActivity(this, 7104, i,
            PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT);
        if (NotificationHelper.enabled(this)) {
            Notification n = new Notification.Builder(this, NotificationHelper.CH_WAKE_CALL)
                .setSmallIcon(R.drawable.ic_stat)
                .setContentTitle("FURQON")
                .setContentText("Tinglayapman…")
                .setAutoCancel(true)
                .setTimeoutAfter(15_000)
                .setContentIntent(pi)
                .setFullScreenIntent(pi, true)
                .build();
            getSystemService(NotificationManager.class).notify(ID_CALL, n);
        }
        try { startActivity(i); } catch (RuntimeException ignored) { }   // ruxsat bo'lsa darhol ochiladi
    }

    private void buzz() {
        try {
            Vibrator v = (Vibrator) getSystemService(Context.VIBRATOR_SERVICE);
            if (v != null && v.hasVibrator()) v.vibrate(VibrationEffect.createOneShot(50, VibrationEffect.DEFAULT_AMPLITUDE));
        } catch (RuntimeException ignored) { }
    }

    // ------------------------------------------------------------ bildirishnoma va xato
    private Notification ongoing(String text) {
        PendingIntent off = PendingIntent.getBroadcast(this, 7103,
            new Intent(this, ActionReceiver.class).setAction(ActionReceiver.ACTION_STOP_WAKE),
            PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT);
        return new Notification.Builder(this, NotificationHelper.CH_WAKE)
            .setSmallIcon(R.drawable.ic_stat)
            .setContentTitle("FURQON tinglayapti")
            .setContentText(text)
            .setOngoing(true)
            .setOnlyAlertOnce(true)
            .setCategory(Notification.CATEGORY_SERVICE)
            .setContentIntent(NotificationHelper.openApp(this))
            .addAction(0, "O'chirish", off)
            .build();
    }

    private void updateNotif(String text) {
        try { getSystemService(NotificationManager.class).notify(ID_FG, ongoing(text)); } catch (RuntimeException ignored) { }
    }

    private void fail(Exception e) {
        String msg = e.getMessage() == null ? e.getClass().getSimpleName() : e.getMessage();
        AppLog.add(this, "Hey Furqon xato: " + msg);
        Prefs p = Prefs.of(this);
        p.setWakeEnabled(false);
        p.setWakeError(msg);
        stopDetect();
        if (NotificationHelper.enabled(this)) {
            Notification n = new Notification.Builder(this, NotificationHelper.CH_INFO)
                .setSmallIcon(R.drawable.ic_stat)
                .setContentTitle("«Hey Furqon» to'xtadi")
                .setContentText(msg)
                .setStyle(new Notification.BigTextStyle().bigText(msg))
                .setAutoCancel(true)
                .setContentIntent(NotificationHelper.openApp(this))
                .build();
            try { getSystemService(NotificationManager.class).notify(NotificationHelper.idFor("wake-fail"), n); } catch (RuntimeException ignored) { }
        }
        stopSelf();
    }
}
