"""Ovozni matnga aylantirish (Gemini audio) oflayn sinovi. Internet KERAK EMAS.

    python tools/test_stt.py
"""
from __future__ import annotations

import base64
import sys
import tempfile
import traceback
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import requests  # noqa: E402

from furqon.ai import Provider  # noqa: E402
from furqon.ai import stt  # noqa: E402
from furqon.config import Config  # noqa: E402
from furqon.control.intent import parse_intent  # noqa: E402
from furqon.db import Database  # noqa: E402
from furqon.health import create_app  # noqa: E402

PASSED: list[str] = []
FAILED: list[tuple[str, str]] = []


def test(fn):
    try:
        fn()
        PASSED.append(fn.__name__)
        print(f"  OK     {fn.__name__}")
    except Exception:  # noqa: BLE001
        FAILED.append((fn.__name__, traceback.format_exc()))
        print(f"  XATO   {fn.__name__}")
    return fn


class Resp:
    def __init__(self, status=200, text="", parts=None):
        self.status_code = status
        self._parts = parts if parts is not None else [{"text": text}]

    def json(self):
        return {"candidates": [{"content": {"parts": self._parts}}]}


class Sess:
    def __init__(self, steps):
        self.steps = list(steps)
        self.calls = []

    def post(self, url, json=None, headers=None, timeout=None):
        self.calls.append((url, json, headers))
        step = self.steps[min(len(self.calls) - 1, len(self.steps) - 1)]
        if isinstance(step, Exception):
            raise step
        return step


def gem(key="K", models=None):
    return Provider(name="gemini", base_url="https://generativelanguage.googleapis.com/v1beta/openai", key=key,
                    models=models or {"fast": "g-fast", "smart": "g-smart", "stt": "g-stt"}, key_env="GEMINI_API_KEY")


AUDIO = b"RIFF" + b"\x00" * 100


@test
def prompt_has_hints_once_and_rules():
    p = stt.build_prompt(["Telegram", "YouTube", "Telegram", "  "])
    assert p.count("Telegram") == 1 and "YouTube" in p
    assert "o'zbek" in p and "bo'sh javob" in p


@test
def clean_removes_noise():
    assert stt.clean('  "Telegramni och."  ') == "Telegramni och"
    assert stt.clean("Transkripsiya: salom, qalaysan?") == "salom, qalaysan"
    assert stt.clean("\n«YouTube och»!\n") == "YouTube och"
    assert stt.clean("") == "" and stt.clean(None) == ""


@test
def native_url_from_compat_url():
    u = stt.native_url("https://generativelanguage.googleapis.com/v1beta/openai/", "gemini-3.8-flash")
    assert u == "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.8-flash:generateContent"


@test
def transcribe_success_sends_audio_and_key_header():
    s = Sess([Resp(text="Telegramni och.")])
    text, model = stt.transcribe([gem()], AUDIO, "audio/wav", ["Telegram"], session=s)
    assert text == "Telegramni och" and model == "g-stt"
    url, body, headers = s.calls[0]
    assert url.endswith("/models/g-stt:generateContent") and headers["x-goog-api-key"] == "K"
    part = body["contents"][0]["parts"][1]["inline_data"]
    assert part["mime_type"] == "audio/wav" and base64.b64decode(part["data"]) == AUDIO
    assert "Telegram" in body["contents"][0]["parts"][0]["text"]
    assert "key=" not in url                                          # kalit manzilda emas, sarlavhada


@test
def transcribe_ignores_thought_parts_and_empty():
    s = Sess([Resp(parts=[{"text": "o'ylayapman", "thought": True}, {"text": "salom"}])])
    assert stt.transcribe([gem()], AUDIO, session=s)[0] == "salom"
    s = Sess([Resp(text="  ")])
    assert stt.transcribe([gem()], AUDIO, session=s)[0] == ""


@test
def transcribe_falls_back_to_next_model_on_404():
    s = Sess([Resp(status=404), Resp(text="salom")])
    text, model = stt.transcribe([gem()], AUDIO, session=s)
    assert text == "salom" and model == "g-smart" and len(s.calls) == 2


@test
def transcribe_errors():
    def kind(provs, audio=AUDIO, sess=None):
        try:
            stt.transcribe(provs, audio, session=sess or Sess([Resp()]))
        except stt.SttError as e:
            return e.kind
        return "yo'q"
    assert kind([gem(key="")]) == "no_stt"
    assert kind([]) == "no_stt"
    assert kind([gem()], audio=b"") == "bad_audio"
    assert kind([gem()], audio=b"x" * (stt.MAX_AUDIO_BYTES + 1)) == "bad_audio"
    assert kind([gem()], sess=Sess([Resp(status=401)])) == "key"
    assert kind([gem()], sess=Sess([Resp(status=429)])) == "rate_limit"
    assert kind([gem()], sess=Sess([requests.ConnectionError("x")])) == "network"
    assert kind([gem()], sess=Sess([Resp(status=500)])) == "server"


@test
def intent_survives_voice_punctuation():
    for t in ("Telegramni och.", "  Telegramni ochib ber!  ", "YouTube och,", "«Instagram och»"):
        r = parse_intent(t)
        assert r and r["action"] == "open_app", t
    assert parse_intent("Telegramni och.")["params"]["app"].lower() == "telegram"
    assert parse_intent("Yo‘lTop och")["params"]["app"].replace("'", "") .lower() == "yoltop"


@test
def stt_endpoint_auth_validation_and_flow():
    from furqon.notify.store import NotifyStore
    tmp = Path(tempfile.mkdtemp())
    cfg = Config("123456789:" + "A" * 35, 111, "1", "", "Asia/Tashkent", tmp / "b.db", 0, "", "INFO", tmp)
    db = Database(cfg.db_path)
    store = NotifyStore(db)
    fake_bot = SimpleNamespace(owner_id=111, apps=None, router=SimpleNamespace(providers=[gem()], active_count=lambda: 1))
    center = SimpleNamespace(store=store, dispatcher=SimpleNamespace(tick=lambda: {}))
    app = create_app(cfg, db, fake_bot.router, center)
    app.config["FURQON_BOT"] = fake_bot
    c = app.test_client()
    good = {"audio_b64": base64.b64encode(AUDIO).decode(), "mime": "audio/wav"}
    assert c.post("/api/v1/stt", json=good).status_code == 401
    _, tok = store.register_device("T", "android", None)
    H = {"Authorization": f"Bearer {tok}"}
    assert c.post("/api/v1/stt", json={}, headers=H).status_code == 400
    assert c.post("/api/v1/stt", json={"audio_b64": "!!!"}, headers=H).status_code == 400
    sess = Sess([Resp(text="Telegramni och.")])
    orig = stt.requests.Session
    stt.requests.Session = lambda: sess                                # type: ignore[assignment]
    try:
        r = c.post("/api/v1/stt", json=good, headers=H)
    finally:
        stt.requests.Session = orig                                    # type: ignore[assignment]
    j = r.get_json()
    assert r.status_code == 200 and j["ok"] and j["text"] == "Telegramni och" and j["model"] == "g-stt"
    assert "Telegram" in sess.calls[0][1]["contents"][0]["parts"][0]["text"]      # standart ilovalar so'rovga qo'shildi
    fake_bot.router.providers = [gem(key="")]
    assert c.post("/api/v1/stt", json=good, headers=H).status_code == 503


if __name__ == "__main__":
    print()
    print(f"Natija: {len(PASSED)} ta o'tdi, {len(FAILED)} ta yiqildi")
    for name, tb in FAILED:
        print(f"\n--- {name} ---\n{tb}")
    sys.exit(1 if FAILED else 0)
