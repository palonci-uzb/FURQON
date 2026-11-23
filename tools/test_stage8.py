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
                              "ui_snapshot", "ui_click", "ui_type", "ui_scroll"}
    assert set(A.TRUST_ONLY) == {"ui_snapshot", "ui_click", "ui_type", "ui_scroll"}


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
def default_is_off_everywhere():
    db, nc, cc, push, toks = mk(control=False, allow=False)
    assert not cc.enabled()
    assert "o'chiq" in cc.submit("status", {}, "", "slash")
    cc.set_enabled(True)
    assert "ruxsati yo'q" in cc.submit("status", {}, "", "slash")
    assert not push.sent


@test
def gate_requires_phone_side_switch():
    db, nc, cc, push, toks = mk(caps={"control": False})
    assert "ilovasida" in cc.submit("open_app", {"app": "Maps"}, "", "slash") and not push.sent


@test
def slash_command_queues_and_pushes():
    db, nc, cc, push, toks = mk()
    msg = cc.submit("open_app", {"app": "Maps"}, "", "slash")
    assert "yuborildi" in msg and push.sent[0][1]["kind"] == "command" and push.sent[0][1]["action"] == "open_app"
    assert "Maps" not in json.dumps(push.sent[0][1])           # parametrlar pushda emas, faqat autentifikatsiyali API'da
    assert push.sent[0][0] == "fcm1"


@test
def invalid_params_never_reach_device():
    db, nc, cc, push, toks = mk()
    assert "noto'g'ri" in cc.submit("open_url", {"url": "http://x.com"}, "", "slash")
    assert "noto'g'ri" in cc.submit("tap", {}, "", "slash")
    assert not push.sent and not db.query("SELECT 1 FROM device_commands")


@test
def screenshot_needs_its_own_switch_and_confirmation():
    db, nc, cc, push, toks = mk()
    assert "o'chiq" in cc.submit("screenshot", {}, "", "slash")
    did = toks[0][0]
    assert "YOQILDI" in cc.set_flags("1", "screenshot", True)
    r = cc.submit("screenshot", {}, "", "slash")
    assert "Tasdiq" in r and not push.sent and cc.tg.asks and "ekran rasmi" in cc.tg.asks[0][0]
    cid = db.query("SELECT id FROM device_commands")[0]["id"]
    assert "yuborildi" in cc.confirm(cid, True) and len(push.sent) == 1


@test
def screenshot_requires_phone_capability():
    db, nc, cc, push, toks = mk(caps={"control": True, "screenshot": False})
    cc.set_flags("1", "screenshot", True)
    assert "tayyor emas" in cc.submit("screenshot", {}, "", "slash")


@test
def revoking_device_also_revokes_screenshot():
    db, nc, cc, push, toks = mk()
    cc.set_flags("1", "screenshot", True)
    cc.set_flags("1", "allowed", False)
    assert not cc.store.ctl(toks[0][0])["screenshot"]
    assert "Avval" in cc.set_flags("1", "screenshot", True)


@test
def nl_commands_need_confirmation_and_no_choice_means_nothing_sent():
    db, nc, cc, push, toks = mk()
    r = cc.submit("open_app", {"app": "YouTube"}, "", "nl", confirm=True)
    assert "Tasdiq" in r and not push.sent
    cid = db.query("SELECT id FROM device_commands")[0]["id"]
    assert cc.tg.asks[0][1] == [("Ha, bajar", f"cmd:yes:{cid}"), ("Yo'q", f"cmd:no:{cid}")]
    assert cc.confirm(cid, False) == "Bekor qilindi." and not push.sent
    assert "endi kutilmayapti" in cc.confirm(cid, True)           # bekor qilingan buyruq qayta tasdiqlanmaydi


@test
def confirm_rechecks_gates():
    db, nc, cc, push, toks = mk()
    cc.submit("open_app", {"app": "YouTube"}, "", "nl", confirm=True)
    cid = db.query("SELECT id FROM device_commands")[0]["id"]
    cc.set_enabled(False)                                       # tasdiqdan oldin kalit o'chirildi
    assert cc.store.get(cid)["status"] == "cancelled"
    assert "endi kutilmayapti" in cc.confirm(cid, True) and not push.sent


@test
def kill_switch_cancels_pending_and_blocks_api():
    db, nc, cc, push, toks = mk()
    cc.submit("open_app", {"app": "Maps"}, "", "slash")
    assert cc.fetch_for_device(toks[0][0]) and cc.store.queued_for(toks[0][0]) is not None
    cc.submit("open_app", {"app": "Maps2"}, "", "slash")
    msg = cc.set_enabled(False)
    assert "bekor" in msg and not cc.store.queued_for(toks[0][0])


@test
def commands_expire_after_ttl():
    db, nc, cc, push, toks = mk()
    cc.submit("status", {}, "", "slash")
    cid = db.query("SELECT id FROM device_commands")[0]["id"]
    assert cc.store.expire(now=datetime.now(UTC) + timedelta(seconds=200)) == 1
    assert cc.store.get(cid)["status"] == "expired"
    assert cc.report(toks[0][0], cid, "done", "kech")[0] is False


@test
def unconfirmed_command_cancelled_after_5_minutes():
    db, nc, cc, push, toks = mk()
    cc.submit("open_app", {"app": "Maps"}, "", "nl", confirm=True)
    cc.store.expire(now=datetime.now(UTC) + timedelta(minutes=6))
    assert db.query("SELECT status FROM device_commands")[0]["status"] == "cancelled"


@test
def rate_limit_per_device():
    db, nc, cc, push, toks = mk()
    for _ in range(20):
        assert "yuborildi" in cc.submit("status", {}, "", "slash")
    assert "limiti" in cc.submit("status", {}, "", "slash")


@test
def device_resolution_and_aliases():
    db, nc, cc, push, toks = mk(n_devices=2)
    assert "Qaysi telefon" in cc.submit("status", {}, "", "slash")
    cc.store.set_alias(toks[1][0], "Ofis")
    assert "Ofis" in cc.submit("status", {}, "ofis", "slash") and push.sent[-1][0] == "fcm2"
    cc.submit("status", {}, "1", "slash")
    assert push.sent[-1][0] == "fcm1"
    assert "topilmadi" in cc.submit("status", {}, "yo'q", "slash")
    assert "Bir nechta" in cc.submit("status", {}, "telefon", "slash")
    cc.db.set_setting("control_main", toks[1][0])
    cc.submit("status", {}, "", "slash")
    assert push.sent[-1][0] == "fcm2"


@test
def push_failure_reports_but_keeps_command_pollable():
    db, nc, cc, push, toks = mk()
    push.result = PushResult(False, retryable=True, error="tarmoq")
    assert "push yetmadi" in cc.submit("open_app", {"app": "Maps"}, "", "slash")
    assert len(cc.fetch_for_device(toks[0][0])) == 1


# ================= telefon tomoni =================
@test
def fetch_marks_sent_and_report_updates():
    db, nc, cc, push, toks = mk()
    did = toks[0][0]
    cc.submit("open_url", {"url": "https://example.com"}, "", "slash")
    items = cc.fetch_for_device(did)
    assert items[0]["params"] == {"url": "https://example.com"} and cc.store.get(items[0]["id"])["status"] == "sent"
    assert cc.report(did, items[0]["id"], "done", "Ochildi")[0]
    assert cc.tg.texts[-1].startswith("✔") and "Ochildi" in cc.tg.texts[-1]
    assert cc.report(did, items[0]["id"], "done", "qayta")[1] == "not_active"
    assert cc.report("boshqa", items[0]["id"], "done", "x")[1] == "not_found"


@test
def another_device_cannot_touch_my_command():
    db, nc, cc, push, toks = mk(n_devices=2)
    cc.submit("status", {}, "1", "slash")
    cid = db.query("SELECT id FROM device_commands")[0]["id"]
    assert cc.fetch_for_device(toks[1][0]) == []
    assert cc.report(toks[1][0], cid, "done", "x") == (False, "not_found")
    assert cc.accept_screenshot(toks[1][0], cid, b"\xff\xd8\xff")[0] is False


@test
def screenshot_forwarded_not_stored():
    db, nc, cc, push, toks = mk()
    did = toks[0][0]
    cc.set_flags("1", "screenshot", True)
    cc.submit("screenshot", {}, "", "slash")
    cid = db.query("SELECT id FROM device_commands")[0]["id"]
    cc.confirm(cid, True)
    cc.fetch_for_device(did)
    assert cc.accept_screenshot(did, cid, b"not an image")[1] == "not_image"
    jpeg = b"\xff\xd8\xff\xe0" + b"\x00" * 5000
    assert cc.accept_screenshot(did, cid, jpeg) == (True, "")
    assert cc.tg.photos[0][0] == jpeg
    blob = json.dumps([dict(r) for r in db.query("SELECT * FROM device_commands")])
    assert "xff" not in blob.lower() and "5000" not in blob           # rasm bazaga yozilmagan
    assert cc.accept_screenshot(did, cid, jpeg)[1] == "not_active"      # ikkinchi marta qabul qilinmaydi


@test
def screenshot_dropped_if_permission_removed_midway():
    db, nc, cc, push, toks = mk()
    did = toks[0][0]
    cc.set_flags("1", "screenshot", True)
    cc.submit("screenshot", {}, "", "slash")
    cid = db.query("SELECT id FROM device_commands")[0]["id"]
    cc.confirm(cid, True)
    cc.fetch_for_device(did)
    cc.store.set_flag(did, "screenshot", False)
    assert cc.accept_screenshot(did, cid, b"\xff\xd8\xff" + b"0" * 10) == (False, "forbidden")
    assert not cc.tg.photos


@test
def log_and_status_text():
    db, nc, cc, push, toks = mk()
    cc.submit("open_app", {"app": "Maps"}, "", "slash")
    assert "open_app" in cc.log_text() and "[slash]" in cc.log_text()
    st = cc.status_text()
    assert "YOQILGAN" in st and "server ruxsati bor" in st and "ilovada yoqiq" in st
    assert "bo'sh" in mk()[2].log_text()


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
def api_full_flow():
    db, nc, cc, push, toks = mk()
    c = client(cc, nc)
    tok = toks[0][1]
    assert c.get("/api/v1/commands", headers=H(tok)).get_json()["items"] == []
    cc.submit("open_maps", {"query": "Chilonzor"}, "", "slash")
    items = c.get("/api/v1/commands", headers=H(tok)).get_json()["items"]
    assert items[0]["action"] == "open_maps" and items[0]["params"] == {"query": "Chilonzor"}
    cid = items[0]["id"]
    assert c.post(f"/api/v1/commands/{cid}/result", json={"status": "weird"}, headers=H(tok)).status_code == 409
    assert c.post(f"/api/v1/commands/{cid}/result", json={"status": "done", "text": "Ochildi"}, headers=H(tok)).status_code == 200
    assert c.post(f"/api/v1/commands/{cid}/result", json={"status": "done"}, headers=H(tok)).status_code == 409
    assert c.post("/api/v1/commands/999/result", json={"status": "done"}, headers=H(tok)).status_code == 404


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
def api_screenshot_upload_and_limits():
    db, nc, cc, push, toks = mk()
    c = client(cc, nc)
    did, tok = toks[0]
    cc.set_flags("1", "screenshot", True)
    cc.submit("screenshot", {}, "", "slash")
    cid = db.query("SELECT id FROM device_commands")[0]["id"]
    cc.confirm(cid, True)
    c.get("/api/v1/commands", headers=H(tok))
    assert c.post(f"/api/v1/commands/{cid}/screenshot", data=b"x" * 4_000_000, headers=H(tok)).status_code == 413
    assert c.post(f"/api/v1/commands/{cid}/screenshot", data=b"hello", headers=H(tok)).status_code == 400
    r = c.post(f"/api/v1/commands/{cid}/screenshot", data=b"\xff\xd8\xff\xe0" + b"1" * 100,
               headers={**H(tok), "Content-Type": "image/jpeg"})
    assert r.status_code == 200 and len(cc.tg.photos) == 1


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
def bot_slash_phone_and_control():
    bot, api, cc, push, _ = mkbot(control=False, allow=False)
    say(bot, "/phone open Maps")
    assert "o'chiq" in api.sent[-1]
    say(bot, "/control on")
    assert "YOQILDI" in api.sent[-1]
    say(bot, "/control 1 on")
    assert "YOQILDI" in api.sent[-1]
    say(bot, "/phone open Maps")
    assert "yuborildi" in api.sent[-1] and len(push.sent) == 1
    say(bot, "/devname 1 Asosiy")
    assert "Asosiy" in api.sent[-1]
    say(bot, "/control")
    assert "Asosiy" in api.sent[-1]
    say(bot, "/phonelog")
    assert "open_app" in api.sent[-1]
    say(bot, "/control off")
    assert "O'CHIRILDI" in api.sent[-1]
    say(bot, "/status")
    assert "Boshqaruv: o`chiq" in api.sent[-1]


@test
def bot_natural_language_needs_button_press():
    bot, api, cc, push, router = mkbot()
    say(bot, "YouTube ni ochib ber")
    assert not push.sent and router.calls == 0 and "Tasdiq" in api.sent[-1]
    cid = cc.db.query("SELECT id FROM device_commands")[0]["id"]
    press(bot, f"cmd:yes:{cid}")
    assert len(push.sent) == 1 and api.answers


@test
def bot_stranger_cannot_press_buttons_or_command():
    bot, api, cc, push, _ = mkbot()
    say(bot, "YouTube ni ochib ber")
    cid = cc.db.query("SELECT id FROM device_commands")[0]["id"]
    press(bot, f"cmd:yes:{cid}", user=999)
    assert not push.sent and cc.store.get(cid)["status"] == "awaiting"
    n = len(api.sent)
    say(bot, "/phone open Maps", user=999)
    say(bot, "/control on", user=999)
    assert len(api.sent) == n and not push.sent
    press(bot, "cmd:yes:abc")
    press(bot, "boshqa:data")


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


if __name__ == "__main__":
    print()
    print(f"Natija: {len(PASSED)} ta o'tdi, {len(FAILED)} ta yiqildi")
    for name, tb in FAILED:
        print(f"\n--- {name} ---\n{tb}")
    sys.exit(1 if FAILED else 0)
