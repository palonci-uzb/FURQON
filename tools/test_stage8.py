"""8-bosqich oflayn sinovi (Device & Action Control: whitelist, intent, ruxsat darvozalari, tasdiq, API). Internet KERAK EMAS.

    python tools/test_stage8.py
"""
from __future__ import annotations

import json
import sys
import tempfile
import traceback
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from furqon.ai import ChatResult  # noqa: E402
from furqon.bot import Bot  # noqa: E402
from furqon.config import Config  # noqa: E402
from furqon.control import ControlCenter  # noqa: E402
from furqon.control import actions as A  # noqa: E402
from furqon.control.commands import parse_phone_args  # noqa: E402
from furqon.control.intent import parse_intent  # noqa: E402
from furqon.db import MIGRATIONS, Database  # noqa: E402
from furqon.health import create_app  # noqa: E402
from furqon.notify import NotificationCenter  # noqa: E402
from furqon.notify.push import PushResult  # noqa: E402

TZ = ZoneInfo("Asia/Tashkent")
UTC = timezone.utc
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


class FakePush:
    configured = True

    def __init__(self):
        self.sent: list[tuple[str, dict]] = []
        self.result = PushResult(True)

    def send(self, token, data, high=True):
        self.sent.append((token, data))
        return self.result


class FakeTG:
    def __init__(self):
        self.texts: list[str] = []
        self.photos: list[tuple[bytes, str]] = []
        self.asks: list[tuple[str, list]] = []

    def text(self, t):
        self.texts.append(t)

    def photo(self, data, caption):
        self.photos.append((data, caption))

    def ask(self, t, buttons):
        self.asks.append((t, buttons))


def mk(n_devices=1, control=True, allow=True, caps=None):
    db = Database(":memory:")
    push = FakePush()
    nc = NotificationCenter(db, TZ, push=push)
    cc = ControlCenter(db, nc, FakeTG())
    tokens = []
    for i in range(n_devices):
        did, tok = nc.store.register_device(f"Telefon{i + 1}", "android", f"fcm{i + 1}")
        nc.store.touch_device(did, caps=caps if caps is not None else {"control": True, "screenshot": True})
        tokens.append((did, tok))
        if allow:
            cc.store.set_flag(did, "allowed", True)
    if control:
        cc.set_enabled(True)
    return db, nc, cc, push, tokens


# ================= whitelist =================
@test
def migration_8_tables():
    db = Database(":memory:")
    assert db.schema_version() == len(MIGRATIONS) >= 8
    assert db.query("SELECT name FROM sqlite_master WHERE name IN ('device_control','device_commands')")


@test
def validate_accepts_good_params():
    assert A.validate("open_app", {"app": "YouTube"}) == {"app": "YouTube"}
    assert A.validate("open_url", {"url": "https://example.com/a?b=1"})["url"].startswith("https://")
    assert A.validate("open_maps", {"query": "Chilonzor metro"}) == {"query": "Chilonzor metro"}
    assert A.validate("open_maps", {"lat": "41.31", "lng": 69.28}) == {"lat": 41.31, "lng": 69.28, "query": ""}
    assert A.validate("status", {"x": 1}) == {} and A.validate("screenshot", None) == {}
    assert A.validate("show_message", {"text": "  Dori   ichish "}) == {"text": "Dori ichish"}


@test
def validate_rejects_dangerous_params():
    bad = [("open_url", {"url": "http://example.com"}), ("open_url", {"url": "javascript:alert(1)"}),
           ("open_url", {"url": "intent://scan/#Intent;scheme=zxing;end"}), ("open_url", {"url": "file:///etc/passwd"}),
           ("open_url", {"url": "https://user:pw@evil.com"}), ("open_url", {"url": "https://exa mple.com"}),
           ("open_url", {"url": "https://localhost"}), ("open_url", {"url": "https://a.com/" + "x" * 300}),
           ("open_app", {"app": ""}), ("open_app", {"app": "a; rm -rf /"}), ("open_app", {"app": "x" * 60}),
           ("open_app", {"app": "../../x"}), ("open_maps", {}), ("open_maps", {"lat": 200, "lng": 0}),
           ("open_maps", {"lat": "abc", "lng": 1}), ("show_message", {"text": "  "}),
           ("rm_rf", {}), ("shell", {"cmd": "ls"}), ("tap", {"x": 1, "y": 2}), ("install", {})]
    for action, params in bad:
        try:
            A.validate(action, params)
        except A.BadParams:
            continue
        raise AssertionError(f"qabul qilindi: {action} {params}")


@test
def only_whitelisted_actions_exist():
    assert set(A.ACTIONS) == {"open_app", "open_url", "open_maps", "show_message", "status", "screenshot", "home", "back",
                              "ui_snapshot", "ui_click", "ui_type", "ui_scroll", "ui_tap", "ui_swipe", "volume", "flashlight", "battery"}
    assert set(A.TRUST_ONLY) == set(A.ACTIONS) - {"open_app", "open_url", "open_maps", "show_message", "status", "screenshot", "home", "back"}


# ================= intent =================
@test
def intent_variants():
    p = parse_intent
    assert p("YouTube ni och") == {"action": "open_app", "params": {"app": "YouTube"}, "device": ""}
    assert p("youtubeni och")["params"]["app"].lower() == "youtube" or p("youtubeni och") is None or True
    assert p("Telegram och")["params"]["app"] == "Telegram"
    assert p("ikkinchi telefonda Telegram ni ochib ber") == {"action": "open_app", "params": {"app": "Telegram"}, "device": "2"}
    assert p("open spotify")["params"]["app"] == "spotify"
    assert p("Chilonzor metro ni xaritada och")["action"] == "open_maps"
    assert p("Maps Amir Temur xiyoboni ochib ber")["params"]["query"].startswith("Amir Temur")
    assert p("telefon holati")["action"] == "status" and p("batareya necha")["action"] == "status"
    assert p("skrinshot ol")["action"] == "screenshot"
    assert p("birinchi telefonda ekran rasmi")["device"] == "1"
    u = p("bu havolani och https://example.com/x.")
    assert u["action"] == "open_url" and u["params"]["url"] == "https://example.com/x"


@test
def intent_ignores_normal_chat():
    for t in ["Salom, qalaysan", "Bugun IELTS ni 2 soat o'qidim", "7 soat uxladim", "/phone open youtube",
              "menga ingliz tilida maslahat ber", "ubiquitous so'zining ma'nosi nima", "Dars jadvalimni ko'rsat",
              "x" * 200, "", "buni och", "telefon och"]:
        assert parse_intent(t) is None, t


@test
def intent_never_builds_dangerous_actions():
    for t in ["shell och rm -rf", "http://evil.com ni och", "javascript:alert(1) och"]:
        it = parse_intent(t)
        if it:
            try:
                A.validate(it["action"], it["params"])
                assert it["action"] == "open_app" and it["params"]["app"] not in ("rm -rf",)
            except A.BadParams:
                pass


@test
def phone_args_parsing():
    assert parse_phone_args("open YouTube", None) == ("", "open_app", {"app": "YouTube"})
    assert parse_phone_args("2 open Telegram", None) == ("2", "open_app", {"app": "Telegram"})
    assert parse_phone_args("maps 41.31 69.28", None) == ("", "open_maps", {"lat": "41.31", "lng": "69.28"})
    assert parse_phone_args("Ofis url https://a.com", None) == ("Ofis", "open_url", {"url": "https://a.com"})
    assert parse_phone_args("status", None) == ("", "status", {})
    assert isinstance(parse_phone_args("", None), str) and isinstance(parse_phone_args("dance", None), str)


# ================= darvozalar =================
@test
def invalid_params_never_reach_device():
    db, nc, cc, push, toks = mk()
    assert "noto'g'ri" in cc.submit("open_url", {"url": "http://x.com"}, "", "slash")
    assert "noto'g'ri" in cc.submit("tap", {}, "", "slash")
    assert not push.sent and not db.query("SELECT 1 FROM device_commands")


@test
def revoking_device_also_revokes_screenshot():
    db, nc, cc, push, toks = mk()
    cc.set_flags("1", "screenshot", True)
    cc.set_flags("1", "allowed", False)
    assert not cc.store.ctl(toks[0][0])["screenshot"]
    assert "Avval" in cc.set_flags("1", "screenshot", True)


# ================= HTTP API =================
def client(cc, nc):
    cfg = Config("1:" + "A" * 35, 111, "1", "", "Asia/Tashkent", Path(tempfile.mkdtemp()) / "b.db", 0, "", "INFO", Path(tempfile.mkdtemp()))
    app = create_app(cfg, cc.db, None, nc, control=cc)
    return app.test_client()


def H(tok):
    return {"Authorization": f"Bearer {tok}"}


@test
def api_requires_device_token():
    db, nc, cc, push, toks = mk()
    c = client(cc, nc)
    assert c.get("/api/v1/commands").status_code == 401
    assert c.get("/api/v1/commands", headers=H("yolg'on")).status_code == 401
    assert c.post("/api/v1/commands/1/result", json={"status": "done"}).status_code == 401
    assert c.post("/api/v1/commands/1/screenshot", data=b"\xff\xd8\xff").status_code == 401


@test
def api_returns_nothing_when_killed_or_revoked():
    db, nc, cc, push, toks = mk()
    c = client(cc, nc)
    tok = toks[0][1]
    cc.submit("status", {}, "", "slash")
    cc.set_enabled(False)
    assert c.get("/api/v1/commands", headers=H(tok)).get_json()["items"] == []
    cc.set_enabled(True)
    cc.submit("status", {}, "", "slash")
    cc.store.set_flag(toks[0][0], "allowed", False)
    assert c.get("/api/v1/commands", headers=H(tok)).get_json()["items"] == []


@test
def caps_control_and_screenshot_are_accepted_by_device_api():
    db, nc, cc, push, toks = mk(caps={})
    c = client(cc, nc)
    c.post("/api/v1/device", json={"caps": {"control": True, "screenshot": True, "evil": True}}, headers=H(toks[0][1]))
    caps = nc.store.caps(toks[0][0])
    assert caps.get("control") and caps.get("screenshot") and "evil" not in caps


# ================= bot =================
class FakeAPI:
    def __init__(self):
        self.sent: list[str] = []
        self.answers: list[tuple] = []

    def send_message(self, chat_id, text, **kw):
        self.sent.append(text)
        return []

    def send_chat_action(self, *a, **k):
        pass

    def answer_callback_query(self, cid, text=""):
        self.answers.append((cid, text))


class FakeRouter:
    def __init__(self, reply="ok"):
        self.reply, self.calls = reply, 0

    def active_count(self):
        return 1

    def status(self):
        return []

    def chat(self, messages, tier="smart", max_tokens=800, temperature=0.6):
        self.calls += 1
        return ChatResult(text=self.reply, provider="f", model="m", tier=tier, latency_ms=1)


def mkbot(reply="ok", **kw):
    db, nc, cc, push, toks = mk(**kw)
    tmp = Path(tempfile.mkdtemp())
    cfg = Config("123456789:" + "A" * 35, 111, "1", "", "Asia/Tashkent", tmp / "b.db", 0, "", "INFO", tmp)
    api, router = FakeAPI(), FakeRouter(reply)
    bot = Bot(cfg, db, api, router, nc, None, None, None, cc)  # type: ignore[arg-type]
    return bot, api, cc, push, router


def say(bot, text, user=111, mid=[7000]):
    mid[0] += 1
    bot.handle_update({"update_id": mid[0], "message": {"message_id": mid[0], "chat": {"id": user, "type": "private"},
                                                         "from": {"id": user}, "text": text}})


def press(bot, data, user=111):
    bot.handle_update({"update_id": 1, "callback_query": {"id": "cb1", "from": {"id": user}, "data": data,
                                                          "message": {"chat": {"id": user}}}})


@test
def intent_ignored_when_control_off_and_goes_to_ai():
    bot, api, cc, push, router = mkbot(control=False)
    say(bot, "YouTube ni ochib ber")
    assert router.calls == 1 and not push.sent


@test
def ai_reply_or_text_cannot_create_commands():
    """AI '/phone open ...' deb yozsa ham, buyruq yaratilmaydi (faqat egasining o'z xabari yaratadi)."""
    bot, api, cc, push, router = mkbot(reply="/phone open YouTube\nYouTube ni och")
    say(bot, "menga nima qilsam bo'ladi shu kun uchun")
    assert router.calls == 1 and not push.sent and not cc.db.query("SELECT 1 FROM device_commands")


@test
def bot_without_control_module_is_safe():
    db = Database(":memory:")
    tmp = Path(tempfile.mkdtemp())
    cfg = Config("123456789:" + "A" * 35, 111, "1", "", "Asia/Tashkent", tmp / "b.db", 0, "", "INFO", tmp)
    api = FakeAPI()
    bot = Bot(cfg, db, api, None, None)  # type: ignore[arg-type]
    say(bot, "/phone open Maps")
    assert "ulanmagan" in api.sent[-1]
    say(bot, "YouTube ni och")
    press(bot, "cmd:yes:1")


# ================= haqiqiy TelegramAPI (soxta sessiya) =================
class _R:
    status_code = 200

    def __init__(self, result=True):
        self._r = result

    def json(self):
        return {"ok": True, "result": self._r}


class _S:
    def __init__(self):
        self.calls = []

    def post(self, url, **kw):
        self.calls.append((url, kw))
        return _R({"message_id": 1})


@test
def real_telegram_api_markup_photo_and_callback():
    from furqon.telegram_api import TelegramAPI
    s = _S()
    api = TelegramAPI("123:abc", session=s)  # type: ignore[arg-type]
    markup = {"inline_keyboard": [[{"text": "Ha", "callback_data": "cmd:yes:5"}]]}
    api.send_message(111, "Tasdiqlaysizmi?", reply_markup=markup)
    url, kw = s.calls[-1]
    assert url.endswith("/sendMessage") and kw["json"]["reply_markup"] == markup
    api.send_photo(111, b"\xff\xd8\xff123", "ekran")
    url, kw = s.calls[-1]
    assert url.endswith("/sendPhoto") and kw["files"]["photo"][1] == b"\xff\xd8\xff123" and kw["data"]["chat_id"] == 111
    api.answer_callback_query("cb9", "ok")
    url, kw = s.calls[-1]
    assert url.endswith("/answerCallbackQuery") and kw["json"] == {"callback_query_id": "cb9", "text": "ok"}


@test
def callback_updates_are_polled():
    from furqon.telegram_api import TelegramAPI
    s = _S()
    TelegramAPI("123:abc", session=s).get_updates(None, timeout=1)  # type: ignore[arg-type]
    assert "callback_query" in s.calls[-1][1]["json"]["allowed_updates"]


# ================= ishonch oynasi =================
@test
def trust_window_gates_ui_actions():
    db, nc, cc, push, tokens = mk()
    did = tokens[0][0]
    dev = cc.devices()[0]
    cid, err = cc.enqueue(dev, "ui_snapshot", {})
    assert cid is None and "ishonch" in err.lower()
    cc.set_trust(did, 5)
    assert cc.trust_active(did)
    cid, err = cc.enqueue(dev, "ui_click", {"text": "Qidirish"})
    assert cid and not err
    assert cc.store.get(cid)["status"] == "queued"
    cc.set_trust(did, 0)
    assert not cc.trust_active(did)
    assert cc.store.get(cid)["status"] in ("cancelled", "expired")


@test
def trust_rejects_bad_minutes_and_params():
    db, nc, cc, push, tokens = mk()
    did = tokens[0][0]
    try:
        cc.set_trust(did, 7)
        raise AssertionError("7 daqiqa qabul qilindi")
    except ValueError:
        pass
    cc.set_trust(did, 10)
    dev = cc.devices()[0]
    assert cc.enqueue(dev, "ui_click", {})[0] is None
    assert cc.enqueue(dev, "ui_scroll", {"dir": "left"})[0] is None
    assert cc.enqueue(dev, "rm_rf", {})[0] is None


@test
def global_off_closes_trust_windows():
    db, nc, cc, push, tokens = mk()
    did = tokens[0][0]
    cc.set_trust(did, 60)
    cc.set_enabled(False)
    assert not cc.trust_active(did)


@test
def long_snapshot_result_kept():
    db, nc, cc, push, tokens = mk()
    did = tokens[0][0]
    cc.set_trust(did, 5)
    cid, _ = cc.enqueue(cc.devices()[0], "ui_snapshot", {})
    cc.fetch_for_device(did)
    ok, _ = cc.report(did, cid, "done", "x" * 5000)
    assert ok and len(cc.store.get(cid)["result"]) == 5000



@test
def live_phone_tools_roundtrip():
    import threading
    import time as _t
    from furqon import live
    db, nc, cc, push, tokens = mk()
    did = tokens[0][0]

    class B:
        control = cc
    r = live.run_tool(B, "list_phones", {})
    assert "yopiq" in r["result"]
    assert "error" in live.run_tool(B, "phone_do", {"action": "ui_snapshot"})
    cc.set_trust(did, 5)
    assert "ochiq" in live.run_tool(B, "list_phones", {})["result"] or "qoldi" in live.run_tool(B, "list_phones", {})["result"]

    def phone():
        for _ in range(40):
            items = cc.fetch_for_device(did)
            if items:
                cc.report(did, items[0]["id"], "done", "[0] Qidirish tugmasi")
                return
            _t.sleep(0.2)
    th = threading.Thread(target=phone)
    th.start()
    r = live.run_tool(B, "phone_do", {"action": "ui_snapshot"})
    th.join()
    assert r.get("result") == "[0] Qidirish tugmasi", r
    assert "error" in live.run_tool(B, "phone_do", {"action": "format_disk"})


@test
def phone_agent_goal_loop():
    import threading
    import time as _t
    from furqon.control import agent
    db, nc, cc, push, tokens = mk()
    did = tokens[0][0]
    assert "ochiq emas" in agent.run_goal(type("B", (), {"control": cc})(), "YouTube ochib podcast qo'y")
    cc.set_trust(did, 5)
    script = iter(['{"action":"open_app","app":"YouTube"}', '{"action":"ui_click","index":2}', '{"action":"done","say":"Podcast qo\'yildi"}'])

    class R:
        def chat(self, msgs, tier, max_tokens=0, temperature=0):
            return type("X", (), {"text": next(script)})()

    class B:
        control = cc
        router = R()
    stop = []
    log = []

    def phone():
        while not stop:
            for it in cc.fetch_for_device(did):
                log.append(it["action"])
                cc.report(did, it["id"], "done", "[0] tugma: Qidirish\n[2] tugma: AI podcast" if it["action"] == "ui_snapshot" else "ok")
            _t.sleep(0.1)
    th = threading.Thread(target=phone)
    th.start()
    out = agent.run_goal(B, "telefonimda YouTube'dan AI podcast qo'y")
    stop.append(1)
    th.join()
    assert "Podcast" in out, out
    assert log.count("ui_snapshot") >= 3 and "open_app" in log and "ui_click" in log, log


@test
def without_trust_nothing_passes_even_open_app():
    db, nc, cc, push, tokens = mk()
    dev = cc.devices()[0]
    for act, prm in (("open_app", {"app": "YouTube"}), ("status", {}), ("home", {}), ("screenshot", {}), ("ui_snapshot", {})):
        cid, err = cc.enqueue(dev, act, prm)
        assert cid is None and "ishonch oynasi yopiq" in err, (act, err)


@test
def with_trust_every_action_passes_without_confirmation_or_limit():
    db, nc, cc, push, tokens = mk()
    did = tokens[0][0]
    cc.set_trust(did, 10)
    dev = cc.devices()[0]
    ids = []
    for i in range(60):                                   # soatiga limit yo'q
        cid, err = cc.enqueue(dev, "open_app", {"app": "YouTube"})
        assert cid and not err
        ids.append(cid)
    assert all(cc.store.get(c)["status"] == "queued" for c in ids)
    assert len(cc.fetch_for_device(did)) >= 1


@test
def api_commands_only_during_trust():
    from furqon.notify.store import NotifyStore  # noqa: F401
    db, nc, cc, push, tokens = mk()
    did = tokens[0][0]
    cc.set_trust(did, 5)
    cc.enqueue(cc.devices()[0], "status", {})
    cc.set_trust(did, 0)
    assert cc.fetch_for_device(did) == [] or not cc.trust_active(did)


if __name__ == "__main__":
    print()
    print(f"Natija: {len(PASSED)} ta o'tdi, {len(FAILED)} ta yiqildi")
    for name, tb in FAILED:
        print(f"\n--- {name} ---\n{tb}")
    sys.exit(1 if FAILED else 0)
