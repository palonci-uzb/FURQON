package com.furqon.app;

import android.annotation.SuppressLint;
import android.media.AudioFormat;
import android.media.AudioRecord;
import android.media.MediaRecorder;

import java.util.Arrays;

/**
 * Buyruqni mikrofondan yozib oladi: gap boshlanishini kutadi, jimlikda to'xtaydi.
 * Natija (16 kHz mono) serverga yuboriladi. Callback'lar orqa oqimdan chaqiriladi: UI ga ui.post bilan o'ting.
 */
final class VoiceRecorder {
    interface Callback {
        void onLevel(float amp);
        void onFinished(short[] pcm, int len);       // gap tugadi
        void onNoSpeech();                           // hech narsa eshitilmadi
        void onError(String message);
    }

    private final Callback cb;
    private volatile boolean stopNow = false, cancelled = false;
    private Thread thread;

    VoiceRecorder(Callback cb) { this.cb = cb; }

    void start() {
        thread = new Thread(this::run, "furqon-rec");
        thread.start();
    }

    /** Mikrofon tugmasi yana bosildi: gapirgan bo'lsa shu yerigacha yuboradi, aks holda bekor qiladi. */
    void finishNow() { stopNow = true; }

    void cancel() { cancelled = true; }

    @SuppressLint("MissingPermission")
    private AudioRecord open() {
        int min = AudioRecord.getMinBufferSize(VoiceLogic.RATE, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT);
        int size = Math.max(min, VoiceLogic.RATE);
        for (int src : new int[]{MediaRecorder.AudioSource.VOICE_RECOGNITION, MediaRecorder.AudioSource.MIC}) {
            AudioRecord r = new AudioRecord(src, VoiceLogic.RATE, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT, size);
            if (r.getState() == AudioRecord.STATE_INITIALIZED) return r;
            r.release();
        }
        throw new IllegalStateException("Mikrofon ochilmadi");
    }

    private void run() {
        AudioRecord rec = null;
        try {
            rec = open();
            rec.startRecording();
            if (rec.getRecordingState() != AudioRecord.RECORDSTATE_RECORDING) {
                throw new IllegalStateException("Mikrofon band");
            }
            VoiceLogic.Vad vad = new VoiceLogic.Vad();
            short[] frame = new short[VoiceLogic.FRAME];
            short[] all = new short[VoiceLogic.RATE * 22];         // eng ko'pi ~22 soniya
            int len = 0;
            int verdict = VoiceLogic.WAIT;
            while (!cancelled) {
                int got = 0;
                while (got < frame.length && !cancelled) {
                    int n = rec.read(frame, got, frame.length - got);
                    if (n < 0) throw new IllegalStateException("Mikrofon xatosi: " + n);
                    got += n;
                }
                if (cancelled) break;
                if (len + got > all.length) { verdict = VoiceLogic.TOO_LONG; break; }
                System.arraycopy(frame, 0, all, len, got);
                len += got;
                int st = vad.accept(frame, got);
                cb.onLevel(VoiceLogic.amp(vad.level()));
                if (st == VoiceLogic.END || st == VoiceLogic.TOO_LONG || st == VoiceLogic.NO_SPEECH) { verdict = st; break; }
                if (stopNow) { verdict = vad.started() ? VoiceLogic.END : VoiceLogic.NO_SPEECH; break; }
            }
            if (cancelled) return;
            if (verdict == VoiceLogic.NO_SPEECH || !vad.started()) {
                cb.onNoSpeech();
                return;
            }
            int from = Math.max(0, vad.startSample() - VoiceLogic.PREROLL_FRAMES * VoiceLogic.FRAME);
            cb.onFinished(Arrays.copyOfRange(all, from, len), len - from);
        } catch (Throwable t) {
            if (!cancelled) cb.onError(t.getMessage() == null ? t.getClass().getSimpleName() : t.getMessage());
        } finally {
            if (rec != null) {
                try { rec.stop(); } catch (Throwable ignored) { }
                try { rec.release(); } catch (Throwable ignored) { }
            }
        }
    }
}
