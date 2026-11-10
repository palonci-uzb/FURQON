"""9.1 oflayn sinovi: kun rejasi (daftar rasmi misoli), AI amallari, Discipline tahriri. Internet KERAK EMAS.

    python tools/test_stage9b.py
"""
from __future__ import annotations

import json
import sys
import tempfile
import traceback
from pathlib import Path
from types import SimpleNamespace
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from furqon.ai import ChatResult  # noqa: E402
from furqon.bot import Bot  # noqa: E402
from furqon.config import Config  # noqa: E402
from furqon.db import Database  # noqa: E402
from furqon.mind import MindCenter  # noqa: E402
from furqon.health import create_app  # noqa: E402
from furqon.plan import PlanCenter
from datetime import datetime as _dt


class NoonPlan(PlanCenter):
    """Sinov soatga bog'liq bo'lmasin: kechqurun reja «ertaga» ga yoziladi (bu to'g'ri xulq), shuning uchun vaqt kunduzga qotiriladi."""
    def now(self):
        return _dt.now(self.tz).replace(hour=12, minute=0, second=0, microsecond=0)
  # noqa: E402
from furqon.plan import engine as E  # noqa: E402

TZ = ZoneInfo("Asia/Tashkent")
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


# Egasi daftaridagi haqiqiy reja (rasmdan ko'chirilgan): faqat Namoz qatorida hisob xato (5x20 daq = 1 s 40 daq, 1 s yozilgan)
NOTEBOOK = [
    {"name": "Uyqu", "minutes": 360, "count": 1}, {"name": "Kunduzgi uyqu", "minutes": 60, "count": 1, "stated_after": 1020},
    {"name": "Namoz", "minutes": 20, "count": 5, "stated_after": 960}, {"name": "Tahorat", "minutes": 10, "count": 5},
    {"name": "Zikr", "minutes": 10, "count": 3, "stated_after": 880}, {"name": "Choy", "minutes": 20, "count": 3, "stated_after": 820},
    {"name": "Gym", "minutes": 60, "count": 2, "stated_after": 700}, {"name": "Qur'on", "minutes": 60, "count": 2, "stated_after": 580},
    {"name": "Reading", "minutes": 120, "count": 1}, {"name": "Listening", "minutes": 120, "count": 1},
    {"name": "Writing/Speaking", "minutes": 180, "count": 1, "stated_after": 160},
    {"name": "Suhbat", "minutes": 40, "count": 1, "stated_after": 120},
]


# ================= engine =================
@test
def arithmetic_finds_only_the_real_mistake():
    issues, free = E.check_arithmetic(E.normalize(NOTEBOOK))
    assert len(issues) == 1 and "Namoz" in issues[0] and "1 soat 40 daqiqa" in issues[0] and "1 soat ayirilgan" in issues[0]
    assert free == 80


@test
def arithmetic_clean_plan_has_no_issues():
    items = E.normalize([{"name": "A", "minutes": 60, "count": 2, "stated_after": 1320}, {"name": "B", "minutes": 30, "count": 1, "stated_after": 1290}])
    assert E.check_arithmetic(items) == ([], 1290)


@test
def overbooked_day_is_negative_free():
    issues, free = E.check_arithmetic(E.normalize([{"name": "X", "minutes": 900, "count": 2}]))
    assert free < 0


@test
def normalize_rejects_garbage():
    bad = [{"name": "", "minutes": 5}, {"name": "x", "minutes": 0}, {"name": "y", "minutes": 5000}, {"name": "z", "minutes": "abc"},
           {"name": "w", "minutes": 10, "count": 99}, "str", None, {"name": "ok", "minutes": 10, "times": ["25:00"], "count": 1}]
    out = E.normalize(bad)
    assert [i["name"] for i in out] == ["ok"] and out[0]["times"] is None
    assert len(E.normalize([{"name": f"n{i}", "minutes": 5} for i in range(60)])) == 30


@test
def repeated_items_without_times_need_times():
    names = [i["name"] for i in E.needs_times(E.normalize(NOTEBOOK))]
    assert names == ["Namoz", "Tahorat", "Zikr", "Choy", "Gym", "Qur'on"]


@test
def timeline_places_fixed_and_fills_flexible():
    items = E.normalize([{"name": "Namoz", "minutes": 20, "count": 2, "times": ["05:00", "12:30"]},
                         {"name": "Reading", "minutes": 120, "count": 1}, {"name": "Gym", "minutes": 60, "count": 1, "at": "07:00"}])
    tl = E.build_timeline(items, "04:30", "22:00")
    by = {b["name"]: b for b in tl["blocks"]}
    assert E.hhmm(by["Gym"]["start"]) == "07:00" and by["Gym"]["fixed"] == 1
    assert by["Reading"]["fixed"] == 0 and not tl["conflicts"] and not tl["overflow"]
    starts = [b["start"] for b in tl["blocks"]]
    assert starts == sorted(starts)
    assert all(not (a["start"] + a["dur"] > b["start"]) for a, b in zip(tl["blocks"], tl["blocks"][1:]))


@test
def timeline_detects_conflict_and_overflow():
    items = E.normalize([{"name": "A", "minutes": 60, "count": 1, "at": "08:00"}, {"name": "B", "minutes": 60, "count": 1, "at": "08:30"},
                         {"name": "Katta", "minutes": 900, "count": 1}])
    tl = E.build_timeline(items, "06:00", "22:00")
    assert tl["conflicts"] and tl["overflow"]


@test
def timeline_after_midnight_uses_absolute_minutes():
    tl = E.build_timeline(E.normalize([{"name": "Kech", "minutes": 30, "count": 1, "at": "00:15"}]), "07:00", "01:00")
    assert tl["blocks"][0]["start"] == 24 * 60 + 15


@test
def shift_moves_flexible_keeps_fixed():
    rows = [{"name": "A", "start_min": 360, "dur_min": 60, "fixed": 0, "status": "running"},
            {"name": "B", "start_min": 420, "dur_min": 30, "fixed": 0, "status": "planned"},
            {"name": "Namoz", "start_min": 450, "dur_min": 20, "fixed": 1, "status": "planned"},
            {"name": "C", "start_min": 470, "dur_min": 60, "fixed": 0, "status": "planned"}]
    out = E.shift_after(rows, 0, 440)
    assert out[1]["start_min"] == 440 and out[1].get("moved")
    assert out[2]["start_min"] == 450 and out[2].get("clash") == 1          # B 440+30=470 > 450
    assert out[3]["start_min"] == 470


# ================= PlanCenter =================
class FakeDisc:
    configured = True

    def __init__(self, fail=False):
        self.calls, self.fail, self.n = [], fail, 0

    def call(self, action, payload):
        self.calls.append((action, payload))
        if self.fail:
            return SimpleNamespace(ok=False, retryable=True, data={}, error="uxlayapti")
        if action == "task.add":
            self.n += 1
            return SimpleNamespace(ok=True, retryable=False, data={"task": {"id": 100 + self.n}}, error="")
        return SimpleNamespace(ok=True, retryable=False, data={"reward": {"gained": 15}}, error="")


class FakeConnectors:
    def __init__(self, disc):
        self.disc, self.queued = disc, []

    def get(self, name):
        return self.disc if name == "discipline" else None

    def queue_task(self, **kw):
        self.queued.append(kw)
        return True


class ScriptRouter:
    """Tier/xabar mazmuniga qarab JSON qaytaradi."""

    def __init__(self, extract=None, answer=None, chat="javob"):
        self.extract, self.answer, self.chat_text, self.calls = extract, answer, chat, []

    def active_count(self):
        return 1

    def status(self):
        return []

    def chat(self, messages, tier="smart", max_tokens=800, temperature=0.6):
        self.calls.append(tier)
        c = messages[-1]["content"]
        txt = c if isinstance(c, str) else c[0]["text"]
        if "kunlik reja, jadval" in txt and self.extract is not None:
            out = json.dumps(self.extract)
        elif "kun rejasi bo'yicha savollarga" in txt and self.answer is not None:
            out = json.dumps(self.answer)
        else:
            out = self.chat_text
        return ChatResult(text=out, provider="f", model="m", tier=tier, latency_ms=1)


EXTRACT = {"is_schedule": True, "items": NOTEBOOK, "wake": None, "sleep": None}


def mkplan(router=None, disc=None):
    db = Database(":memory:")
    cc = FakeConnectors(disc or FakeDisc())
    return NoonPlan(db, TZ, cc, router), db, cc


@test
def photo_becomes_draft_with_questions_and_the_mistake_called_out():
    p, db, cc = mkplan(ScriptRouter(EXTRACT))
    msg = p.from_image("data:image/jpeg;base64,AAAA", "")
    assert "Namoz" in msg and "1 soat 40 daqiqa" in msg
    assert "Qaysi payt turasan" in msg and "Qaysi payt uxlaysan" in msg and "aniq vaqtini yoz" in msg
    assert p.has_draft() and "Hisob to'g'ri" not in msg


@test
def non_schedule_photo_returns_none():
    p, db, cc = mkplan(ScriptRouter({"is_schedule": False, "items": []}))
    assert p.from_image("data:x", "") is None and not p.has_draft()


@test
def ai_failure_or_garbage_is_safe():
    p, db, cc = mkplan(ScriptRouter(chat="bu JSON emas"))
    assert p.from_image("data:x", "") is None
    p2 = NoonPlan(Database(":memory:"), TZ, None, None)
    assert p2.from_image("data:x") is None and p2.answer("salom") is None


def _answers(p):
    assert "aniq vaqtini yoz" in p.answer("soat 04:30 da turaman, 22:00 da uxlayman")
    p.answer("Namoz: 05:10, 12:30, 16:00, 18:30, 20:00")
    p.answer("Tahorat: 05:00, 12:20, 15:50, 18:20, 19:50")
    p.answer("Zikr: 05:30, 13:00, 20:30")
    p.answer("Choy: 08:00, 15:00, 17:00")
    p.answer("Gym: 06:00, 17:30")
    return p.answer("Qur'on: 04:40, 21:00")


@test
def answers_fill_in_until_proposal():
    p, db, cc = mkplan(None)                 # AI yo'q: faqat regex yo'li
    p.from_image  # noqa: B018
    p._begin(EXTRACT)
    out = _answers(p)
    d = p.draft()
    assert d["state"] == "proposed" and d["wake"] == "04:30" and d["sleep"] == "22:00"
    assert out is not None and "Shunday qo'yaymi" in out or "Buni shunday qoldirib bo'lmaydi" in out


@test
def unrelated_chat_during_draft_is_not_swallowed():
    p, db, cc = mkplan(None)
    p._begin(EXTRACT)
    assert p.answer("bugun ob-havo qanday?") is None and p.answer("Listening 6.5 chiqdi") is None


@test
def ai_answer_parsing_is_used_and_validated():
    ans = {"wake": "05:00", "sleep": "23:30", "times": {"Namoz": ["05:10", "12:30"]}, "day": "tomorrow", "confirm": None}
    p, db, cc = mkplan(ScriptRouter(EXTRACT, ans))
    p._begin(EXTRACT)
    p.answer("men aytdim")
    d = p.draft()
    assert d["wake"] == "05:00" and d["sleep"] == "23:30" and d["day"] == "tomorrow"
    assert not [i for i in d["items"] if i["name"] == "Namoz" and i["times"]]       # 5 ta kerak, 2 ta berildi: rad


SIMPLE = {"is_schedule": True, "wake": "05:00", "sleep": "22:00", "items": [
    {"name": "Gym", "minutes": 60, "count": 1, "at": "06:00"}, {"name": "Reading", "minutes": 120, "count": 1},
    {"name": "Qur'on", "minutes": 30, "count": 1}]}


def _confirmed(disc=None):
    p, db, cc = mkplan(None, disc)
    out = p._begin(SIMPLE)
    assert "Shunday qo'yaymi" in out, out
    return p, db, cc, p.answer("ha")


@test
def confirm_saves_blocks_and_pushes_to_discipline():
    disc = FakeDisc()
    p, db, cc, msg = _confirmed(disc)
    rows = p._rows()
    assert len(rows) == 3 and all(r["remote_id"] for r in rows) and "3 ta vazifa" in msg
    adds = [c for c in disc.calls if c[0] == "task.add"]
    assert len(adds) == 3 and {a[1]["title"] for a in adds} == {"Gym", "Reading", "Qur'on"}
    assert not p.has_draft()


@test
def discipline_asleep_queues_instead_of_losing():
    disc = FakeDisc(fail=True)
    p, db, cc, msg = _confirmed(disc)
    assert "navbatga" in msg and len(cc.queued) == 3 and len(disc.calls) == 1          # birinchisi yiqildi, qolganlari navbatga


@test
def no_discipline_is_honest():
    p, db, cc = mkplan(None)
    cc.disc = None
    p._begin(SIMPLE)
    assert "Discipline ulanmagan" in p.answer("ha")


@test
def decline_returns_to_collecting():
    p, db, cc = mkplan(None)
    p._begin(SIMPLE)
    assert "Nimani o'zgartiramiz" in p.answer("yo'q") and p.draft()["state"] == "collecting"


@test
def conflicting_plan_cannot_be_confirmed():
    p, db, cc = mkplan(None)
    p._begin({"is_schedule": True, "wake": "05:00", "sleep": "22:00", "items": [
        {"name": "A", "minutes": 60, "count": 1, "at": "08:00"}, {"name": "B", "minutes": 60, "count": 1, "at": "08:30"}]})
    out = p.draft() and p._propose(p.draft())
    assert "ustma-ust" in out and "Shunday qo'yaymi" not in out
    assert "Avval" in p.confirm(True) and not p._rows()


@test
def start_late_shifts_following_and_patches_discipline():
    disc = FakeDisc()
    p, db, cc, _ = _confirmed(disc)
    rows = {r["name"]: r for r in p._rows()}
    p.now_min = lambda: rows["Gym"]["start_min"] + 20          # 20 daqiqa kech
    out = p.start("Gym")
    assert "20 daqiqa kech" in out
    upd = [c for c in disc.calls if c[0] == "task.update"]
    assert upd and all(c[1]["id"] for c in upd)
    after = {r["name"]: r for r in p._rows()}
    assert after["Gym"]["status"] == "running"


@test
def finish_marks_done_completes_in_discipline_and_suggests_next():
    disc = FakeDisc()
    p, db, cc, _ = _confirmed(disc)
    g = [r for r in p._rows() if r["name"] == "Gym"][0]
    p.now_min = lambda: g["start_min"] + 30
    p.start("Gym")
    p.now_min = lambda: g["start_min"] + 45               # 15 daqiqa oldin
    out = p.finish("Gym")
    assert "Gym tugadi" in out and "+15 XP" in out and "oldin tugatdingiz" in out and "Keyingisi:" in out
    assert any(c[0] == "task.complete" for c in disc.calls)


@test
def try_report_understands_plain_speech_without_ai():
    p, db, cc, _ = _confirmed()
    g = [r for r in p._rows() if r["name"] == "Gym"][0]
    p.now_min = lambda: g["start_min"]
    assert "Gym boshlandi" in p.try_report("Gym boshladim")
    assert "Gym tugadi" in p.try_report("gym tugatdim")
    assert p.try_report("bugun ob-havo yaxshi") is None
    assert p.try_report("Yoga boshladim") is None                 # rejada yo'q
    assert p.try_report("x" * 100 + " boshladim") is None


@test
def skip_and_text_and_clear():
    p, db, cc, _ = _confirmed()
    assert "o'tkazib" in p.skip("Reading") and "⏭" in p.text()
    assert "tozalandi" in p.clear_today() and "reja yo'q" in p.text()


@test
def context_mentions_draft_and_next_block():
    p, db, cc = mkplan(None)
    p._begin(SIMPLE)
    assert "qoralamasi" in p.context()
    p2, *_ = _confirmed()
    assert "Keyingi" in p2.context() or "Hozir" in p2.context()


# ================= bot integratsiyasi =================
class FakeAPI:
    def __init__(self):
        self.sent = []

    def send_message(self, chat_id, text, **kw):
        self.sent.append((text, kw))
        return []

    def send_chat_action(self, *a, **k):
        pass

    def answer_callback_query(self, *a, **k):
        pass

    def download_file(self, file_id, max_bytes=0):
        return b"\xff\xd8\xff" + b"0" * 100

    @property
    def texts(self):
        return [t for t, _ in self.sent]


def mkbot(router, disc=None):
    db = Database(":memory:")
    tmp = Path(tempfile.mkdtemp())
    cfg = Config("123456789:" + "A" * 35, 111, "1", "", "Asia/Tashkent", tmp / "b.db", 0, "", "INFO", tmp)
    api = FakeAPI()
    mind = MindCenter(db, TZ, router=router)
    plan = NoonPlan(db, TZ, FakeConnectors(disc or FakeDisc()), router)
    return Bot(cfg, db, api, router, None, None, None, None, None, mind, plan), api, plan


def say(bot, text, mid=[500]):
    mid[0] += 1
    bot.handle_update({"update_id": mid[0], "message": {"message_id": mid[0], "chat": {"id": 111, "type": "private"},
                                                         "from": {"id": 111}, "text": text}})


def photo(bot, caption="", mid=[900]):
    mid[0] += 1
    bot.handle_update({"update_id": mid[0], "message": {"message_id": mid[0], "chat": {"id": 111, "type": "private"},
                                                         "from": {"id": 111}, "caption": caption,
                                                         "photo": [{"file_id": "P", "width": 100, "height": 100, "file_size": 1000}]}})


@test
def bot_photo_of_notebook_starts_conversation_not_generic_ocr():
    router = ScriptRouter(EXTRACT)
    bot, api, plan = mkbot(router)
    photo(bot)
    out = api.texts[-1]
    assert "Namoz" in out and "Qaysi payt turasan" in out and plan.has_draft()
    assert router.calls == ["vision"]                                   # bitta chaqiruv: alohida umumiy tahlil yo'q


@test
def bot_regular_photo_still_gets_normal_vision_answer():
    router = ScriptRouter({"is_schedule": False, "items": []}, chat="Bu mushuk rasmi")
    bot, api, plan = mkbot(router)
    photo(bot)
    assert "mushuk" in api.texts[-1] and not plan.has_draft()


@test
def bot_full_flow_photo_to_discipline_and_report():
    disc = FakeDisc()
    router = ScriptRouter({"is_schedule": True, "wake": None, "sleep": None, "items": SIMPLE["items"]})
    bot, api, plan = mkbot(router, disc)
    photo(bot)
    say(bot, "05:00 da turaman, 22:00 da uxlayman")
    assert "Shunday qo'yaymi" in api.texts[-1]
    say(bot, "ha")
    assert "3 ta vazifa" in api.texts[-1] and len([c for c in disc.calls if c[0] == "task.add"]) == 3
    g = [r for r in plan._rows() if r["name"] == "Gym"][0]
    plan.now_min = lambda: g["start_min"]
    say(bot, "Gym boshladim")
    assert "Gym boshlandi" in api.texts[-1]


@test
def bot_reply_from_ai_action_kun_works():
    router = ScriptRouter(chat="Zo'r!\n[[amal: /kun]]")
    bot, api, plan = mkbot(router)
    say(bot, "rejam qanday?")
    assert "⚙️" in api.texts[-1] and "reja yo'q" in api.texts[-1].lower()


@test
def bot_stranger_cannot_trigger_plan():
    bot, api, plan = mkbot(ScriptRouter(EXTRACT))
    bot.handle_update({"update_id": 1, "message": {"message_id": 1, "chat": {"id": 999, "type": "private"}, "from": {"id": 999},
                                                    "photo": [{"file_id": "P", "width": 1, "height": 1}]}})
    say_ = bot.handle_update({"update_id": 2, "message": {"message_id": 2, "chat": {"id": 999, "type": "private"}, "from": {"id": 999}, "text": "/kun"}})
    assert api.sent == [] and not plan.has_draft()


@test
def bot_kun_command_variants():
    bot, api, plan = mkbot(ScriptRouter(EXTRACT))
    say(bot, "/kun")
    assert "reja yo'q" in api.texts[-1].lower()
    say(bot, "/kun boshla")
    assert "reja yo'q" in api.texts[-1].lower()
    say(bot, "/kun reja")
    assert "matnini" in api.texts[-1]
    say(bot, "/kun reja 24h - 7h uyqu ... (daftar matni)")
    assert "Qaysi payt turasan" in api.texts[-1]
    say(bot, "/kun bekor")
    assert not plan.has_draft()


# ================= ilova chat API =================
def api_env(reply="Salom, do'stim 😎", disc=None):
    router = ScriptRouter(chat=reply)
    bot, api, plan = mkbot(router, disc)
    tmp = Path(tempfile.mkdtemp())
    cfg = Config("123456789:" + "A" * 35, 111, "1", "", "Asia/Tashkent", tmp / "b.db", 0, "", "INFO", tmp)
    return bot, api, plan, cfg


@test
def chat_api_auth_and_flow():
    from furqon.notify.store import NotifyStore
    bot, api, plan, cfg = api_env()
    store = NotifyStore(bot.db)
    center = SimpleNamespace(store=store, dispatcher=SimpleNamespace(tick=lambda: {}))
    app = create_app(cfg, bot.db, bot.router, center)
    app.config["FURQON_BOT"] = bot
    c = app.test_client()
    assert c.post("/api/v1/chat", json={"text": "salom"}).status_code == 401
    assert c.get("/api/v1/home").status_code == 401
    _, tok = store.register_device("Test", "android", None)
    H = {"Authorization": f"Bearer {tok}"}
    r = c.post("/api/v1/chat", json={"text": "brooo salom"}, headers=H).get_json()
    assert r["ok"] and "do'stim" in r["messages"][0]
    assert api.sent == []                                           # Telegramga hech narsa ketmadi
    assert c.post("/api/v1/chat", json={"text": ""}, headers=H).status_code == 400
    assert c.post("/api/v1/chat", json={"text": "x" * 5000}, headers=H).status_code == 400
    r = c.post("/api/v1/chat", json={"text": "/kun"}, headers=H).get_json()
    assert "reja yo'q" in r["messages"][0].lower()
    h = c.get("/api/v1/home", headers=H).get_json()
    assert h["ok"] and h["plan"]["total"] == 0 and h["ai_ready"] is True
    assert c.get("/api/v1/apps", headers=H).get_json()["apps"] == []


@test
def chat_api_shares_brain_with_telegram():
    from furqon.notify.store import NotifyStore
    bot, api, plan, cfg = api_env()
    store = NotifyStore(bot.db)
    center = SimpleNamespace(store=store, dispatcher=SimpleNamespace(tick=lambda: {}))
    app = create_app(cfg, bot.db, bot.router, center)
    app.config["FURQON_BOT"] = bot
    _, tok = store.register_device("T", "android", None)
    app.test_client().post("/api/v1/chat", json={"text": "men Furqon"}, headers={"Authorization": f"Bearer {tok}"})
    assert any("men Furqon" in m["content"] for m in bot.db.conv_recent(111, 12))   # bir xil suhbat tarixi


@test
def apps_endpoint_lists_connected_apps_with_grow_up_label():
    from furqon.notify.store import NotifyStore
    bot, api, plan, cfg = api_env()
    c1 = SimpleNamespace(configured=True, project=SimpleNamespace(label="AIOS"))
    c2 = SimpleNamespace(configured=False, project=SimpleNamespace(label="Discipline"))
    bot.connectors = SimpleNamespace(connectors={"aios": c1, "discipline": c2}, sync_on=lambda n: True,
                                     summary_data=lambda n: {"words_total": 120, "due": 7, "streak": 4})
    store = NotifyStore(bot.db)
    center = SimpleNamespace(store=store, dispatcher=SimpleNamespace(tick=lambda: {}))
    app = create_app(cfg, bot.db, bot.router, center)
    app.config["FURQON_BOT"] = bot
    _, tok = store.register_device("T", "android", None)
    r = app.test_client().get("/api/v1/apps", headers={"Authorization": f"Bearer {tok}"}).get_json()["apps"]
    assert r[0]["label"] == "Grow Up" and r[0]["connected"] and "120" in r[0]["line"]
    assert r[1]["label"] == "Discipline" and not r[1]["connected"] and r[1]["line"] == "ulanmagan"


def main() -> int:
    print(f"\nNatija: {len(PASSED)} ta o'tdi, {len(FAILED)} ta yiqildi")
    for n, tb in FAILED:
        print(f"\n--- {n}\n{tb}")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
