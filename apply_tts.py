# -*- coding: utf-8 -*-
"""FURQON: serverdan ovoz (TTS) o'zgarishlarini mavjud fayllaringizga QO'SHADI (almashtirmaydi).
Ishlatish (loyiha papkasida):  python apply_tts.py
Har bir fayl avval .bak nusxasiga saqlanadi. Biror joy topilmasa, hech narsa yozilmaydi va qaysi joy topilmagani aytiladi."""
import os, sys

ROOT = os.getcwd()
JAVA = os.path.join(ROOT, "android", "app", "src", "main", "java", "com", "furqon", "app", "HomeActivity.java")
CHAT = os.path.join(ROOT, "furqon", "chat_api.py")
REQ = os.path.join(ROOT, "requirements.txt")
TTS = os.path.join(ROOT, "furqon", "ai", "tts.py")

ROUTE = '    @bp.post("/tts")\n    @auth\n    def tts():\n        d = request.get_json(silent=True)\n        text = str((d or {}).get("text", "")).strip() if isinstance(d, dict) else ""\n        if not text or len(text) > tts_mod.MAX_CHARS:\n            return jsonify({"ok": False, "error": "bad_text"}), 400\n        notify_store.touch_device(g.device["id"])\n        try:\n            audio = tts_mod.synthesize(text)\n        except tts_mod.TtsError as e:\n            code = 400 if e.kind == "bad_text" else 503 if e.kind == "no_tts" else 502\n            return jsonify({"ok": False, "error": e.kind}), code\n        return jsonify({"ok": True, "mime": "audio/mpeg", "audio_b64": base64.b64encode(audio).decode()})\n\n'
SPEAK_BLOCK = '    /** Asosiy yo\'l: serverdan o\'zbekcha ovoz (MP3) olib ijro etadi. Server ishlamasa telefonning o\'z TTS\'iga tushadi. */\n    private void speak(String text) {\n        final List<String> parts = ChatLogic.speechChunks(text, 600);\n        if (parts.isEmpty()) return;\n        if (tts != null) tts.stop();\n        final int gen = ++speakGen;\n        stopPlayer();\n        serverSpeaking = true;\n        orb.setState(OrbView.SPEAKING);\n        ui.post(pulse);\n        new Thread(() -> {\n            ExecutorService ex = Executors.newSingleThreadExecutor();\n            int failedAt = -1;\n            try {\n                Future<File> next = ex.submit((Callable<File>) () -> fetchAudio(parts.get(0)));\n                for (int i = 0; i < parts.size() && gen == speakGen; i++) {\n                    File cur = next.get();\n                    if (i + 1 < parts.size()) {\n                        final int j = i + 1;\n                        next = ex.submit((Callable<File>) () -> fetchAudio(parts.get(j)));   // keyingisini oldindan tayyorlaydi\n                    }\n                    if (cur == null) { failedAt = i; break; }\n                    playFile(cur, gen);\n                    cur.delete();\n                }\n            } catch (Exception e) {\n                failedAt = 0;\n            } finally {\n                ex.shutdownNow();\n            }\n            if (gen != speakGen) return;                   // foydalanuvchi to\'xtatdi yoki yangi javob keldi\n            serverSpeaking = false;\n            if (failedAt >= 0) {\n                StringBuilder rest = new StringBuilder();\n                for (int k = failedAt; k < parts.size(); k++) rest.append(parts.get(k)).append(\' \');\n                ui.post(() -> speakLocal(rest.toString()));\n                return;\n            }\n            ui.post(() -> { if (tts == null || !tts.isSpeaking()) { orb.setState(OrbView.IDLE); startWakeSoon(); } });\n        }).start();\n    }\n\n    /** Matnni serverda ovozga aylantirib, vaqtinchalik MP3 fayl qaytaradi (xato bo\'lsa null). */\n    private File fetchAudio(String text) {\n        try {\n            Api.Result r = Api.post(prefs, "/api/v1/tts", new JSONObject().put("text", text));\n            if (!r.ok()) return null;\n            byte[] data = Base64.decode(r.json.optString("audio_b64", ""), Base64.DEFAULT);\n            if (data.length == 0) return null;\n            File f = File.createTempFile("tts", ".mp3", getCacheDir());\n            try (FileOutputStream os = new FileOutputStream(f)) { os.write(data); }\n            return f;\n        } catch (Exception e) {\n            return null;\n        }\n    }\n\n    /** Orqa oqimda: faylni ijro etib, tugaguncha (yoki gen o\'zgarguncha) kutadi. */\n    private void playFile(File f, int gen) {\n        android.media.MediaPlayer mp = new android.media.MediaPlayer();\n        try {\n            CountDownLatch done = new CountDownLatch(1);\n            mp.setDataSource(f.getPath());\n            mp.setOnCompletionListener(m -> done.countDown());\n            mp.setOnErrorListener((m, what, extra) -> { done.countDown(); return true; });\n            mp.prepare();\n            if (gen != speakGen) return;\n            player = mp;\n            mp.start();\n            while (!done.await(200, TimeUnit.MILLISECONDS)) {\n                if (gen != speakGen) break;\n            }\n        } catch (Exception ignored) {\n        } finally {\n            if (player == mp) player = null;\n            try { mp.stop(); } catch (Exception ignored) { }\n            try { mp.release(); } catch (Exception ignored) { }\n        }\n    }\n\n    private void stopPlayer() {\n        android.media.MediaPlayer p = player;\n        if (p != null) { try { p.stop(); } catch (Exception ignored) { } }\n    }\n\n'

def read(p):
    with open(p, encoding="utf-8", newline="") as f:
        return f.read()

def nl(text, ref):
    """Fayldagi qator oxiri (CRLF/LF) bilan moslaydi."""
    t = text.replace("\r\n", "\n")
    return t.replace("\n", "\r\n") if "\r\n" in ref else t

problems = []
out = {}

def edit(path, label, ops):
    if not os.path.exists(path):
        problems.append(path + ": fayl topilmadi (papka to'g'rimi?)")
        return
    raw = read(path)
    s = raw.replace("\r\n", "\n")
    for name, old, new, marker in ops:
        if marker in s:
            continue                       # allaqachon qo'shilgan
        if s.count(old) != 1:
            problems.append("%s: '%s' uchun mos joy topilmadi (%d ta)" % (label, name, s.count(old)))
            return
        s = s.replace(old, new)
    out[path] = (raw, nl(s, raw))

edit(CHAT, "chat_api.py", [
    ("import", "from .ai import stt as stt_mod\n", "from .ai import stt as stt_mod\nfrom .ai import tts as tts_mod\n", "tts_mod\n\nMAX_TEXT"),
    ("route", '    @bp.get("/brain")', ROUTE + '    @bp.get("/brain")', '@bp.post("/tts")'),
])

edit(JAVA, "HomeActivity.java", [
    ("imports1", "import java.util.ArrayList;\n", "import java.io.File;\nimport java.io.FileOutputStream;\nimport java.util.ArrayList;\n", "import java.io.FileOutputStream;"),
    ("imports2", "import java.util.Locale;\n", "import java.util.Locale;\nimport java.util.concurrent.Callable;\nimport java.util.concurrent.CountDownLatch;\nimport java.util.concurrent.ExecutorService;\nimport java.util.concurrent.Executors;\nimport java.util.concurrent.Future;\nimport java.util.concurrent.TimeUnit;\n", "import java.util.concurrent.Future;"),
    ("fields", "    private TextToSpeech tts;\n", "    private TextToSpeech tts;\n    private android.media.MediaPlayer player;            // server ovozi (MP3) ijrochisi\n    private volatile int speakGen = 0;                   // yangi gapirish/to'xtatishda oshadi: eski oqim to'xtaydi\n    private volatile boolean serverSpeaking = false;\n", "private volatile boolean serverSpeaking"),
    ("startWake", "if (tts != null && tts.isSpeaking()) { ui.postDelayed(this::startWake, 1200); return; }", "if ((tts != null && tts.isSpeaking()) || serverSpeaking) { ui.postDelayed(this::startWake, 1200); return; }", "|| serverSpeaking) { ui.postDelayed"),
    ("pulse", "            if (tts != null && tts.isSpeaking()) {\n                orb.setAmplitude", "            if ((tts != null && tts.isSpeaking()) || serverSpeaking) {\n                orb.setAmplitude", "|| serverSpeaking) {\n                orb.setAmplitude"),
    ("speak", "    private void speak(String text) {\n        if (!ttsReady) {", SPEAK_BLOCK + "    private void speakLocal(String text) {\n        if (!ttsReady) {", "private void speakLocal(String text)"),
    ("toast", "toast(\"Telefoningizda o'zbekcha ovoz (TTS) topilmadi: javoblar matn bo'lib qoladi. Sozlamalar > Matnni ovozga aylantirish.\");", "toast(\"Ovoz serveri ishlamadi va telefoningizda o'zbekcha TTS yo'q: javob matn bo'lib qoladi.\");", "Ovoz serveri ishlamadi"),
    ("stopSpeaking", "    private void stopSpeaking() {\n        if (tts != null) tts.stop();", "    private void stopSpeaking() {\n        speakGen++;\n        serverSpeaking = false;\n        stopPlayer();\n        if (tts != null) tts.stop();", "private void stopSpeaking() {\n        speakGen++;"),
    ("onDestroy", "        if (tts != null) { tts.stop(); tts.shutdown(); tts = null; }\n    }\n}", "        speakGen++;\n        serverSpeaking = false;\n        stopPlayer();\n        if (tts != null) { tts.stop(); tts.shutdown(); tts = null; }\n    }\n}", "speakGen++;\n        serverSpeaking = false;\n        stopPlayer();\n        if (tts != null) { tts.stop(); tts.shutdown()"),
])

if os.path.exists(REQ):
    r = read(REQ)
    if "edge-tts" not in r:
        out[REQ] = (r, r.rstrip("\r\n") + ("\r\n" if "\r\n" in r else "\n") + "edge-tts>=6.1.9" + ("\r\n" if "\r\n" in r else "\n"))
else:
    problems.append("requirements.txt topilmadi")

if not os.path.exists(TTS):
    problems.append("furqon/ai/tts.py yo'q: avval tts.py ni shu papkaga nusxalang")

if problems:
    print("HECH NARSA O'ZGARTIRILMADI. Muammolar:")
    for p in problems:
        print(" -", p)
    sys.exit(1)

for path, (old, new) in out.items():
    if old == new:
        print("allaqachon bor:", os.path.relpath(path, ROOT))
        continue
    with open(path + ".bak", "w", encoding="utf-8", newline="") as f:
        f.write(old)
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(new)
    print("yangilandi:", os.path.relpath(path, ROOT))
print("Tayyor.")
