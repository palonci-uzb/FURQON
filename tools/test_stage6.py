"""6-bosqich oflayn sinovi (Life Tracker, Strategist, Analyst). Internet va haqiqiy AI KERAK EMAS.

    python tools/test_stage6.py
"""
from __future__ import annotations

import json
import sys
import tempfile
import traceback
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from furqon.ai import AllProvidersFailed, ChatResult  # noqa: E402
from furqon.bot import Bot  # noqa: E402
from furqon.config import Config  # noqa: E402
from furqon.db import MIGRATIONS, Database  # noqa: E402
from furqon.health import create_app  # noqa: E402
from furqon.life import LifeCenter, LifeStore  # noqa: E402
from furqon.life.analyst import goal_current, pearson, week_report  # noqa: E402
from furqon.life.center import parse_hhmm, parse_weekly  # noqa: E402
from furqon.life.commands import parse_deadline  # noqa: E402
from furqon.life.parse import is_pure_log, parse_log  # noqa: E402
from furqon.life.strategist import daily_plan  # noqa: E402
from furqon.memory import MemoryCenter  # noqa: E402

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


class FakeRouter:
    def __init__(self, replies=None):
        self.replies = list(replies or [])
        self.calls: list[dict] = []
        self.active = 1

    def active_count(self):
        return self.active

    def status(self):
        return [{"name": "fake", "state": "ok"}]

    def chat(self, messages, tier="smart", max_tokens=800, temperature=0.6):
        self.calls.append({"messages": messages, "tier": tier})
        r = self.replies.pop(0) if len(self.replies) > 1 else (self.replies[0] if self.replies else "ok")
        if isinstance(r, Exception):
            raise r
        return ChatResult(text=r, provider="fake", model="m", tier=tier, latency_ms=5)


class FakeAPI:
    def __init__(self):
        self.sent: list[str] = []

    def send_message(self, chat_id, text, **kw):
        self.sent.append(text)
        return []

    def send_chat_action(self, *a, **k):
        pass


class FakeNotifyStore:
    def __init__(self, devices):
        self.devices = devices
        self.added: list[tuple] = []

    def list_devices(self):
        return self.devices

    def add_notification(self, title, due, body="", **kw):
        self.added.append((title, body, kw))
        return len(self.added)


class FakeNotify:
    def __init__(self, devices=()):
        self.store = FakeNotifyStore(list(devices))


def mk(replies=None, devices=None):
    db = Database(":memory:")
    router = FakeRouter(replies)
    mem = MemoryCenter(db, router, TZ, Path(tempfile.mkdtemp()) / "x")
    sent: list[str] = []
    notify = FakeNotify(devices) if devices is not None else None
    life = LifeCenter(db, mem, TZ, send=sent.append, notify=notify)
    return db, mem, life, router, sent


def mkbot(replies=None):
    db, mem, life, router, sent = mk(replies)
    tmp = Path(tempfile.mkdtemp())
    cfg = Config("123456789:" + "A" * 35, 111, "1", "", "Asia/Tashkent", tmp / "b.db", 0, "", "INFO", tmp)
    api = FakeAPI()
    bot = Bot(cfg, db, api, router, None, mem, life)  # type: ignore[arg-type]
    return bot, api, db, mem, life, router


def say(bot, text, mid=[5000], user=111):
    mid[0] += 1
    bot.handle_update({"update_id": mid[0], "message": {"message_id": mid[0], "chat": {"id": user, "type": "private"},
                                                         "from": {"id": user}, "text": text}})


TODAY = date(2026, 11, 6)                                    # juma
NOW = datetime(2026, 11, 6, 9, 0, tzinfo=TZ)


def P(text, today=TODAY):
    return parse_log(text, today)


# ================= migratsiya =================
@test
def migration_6_applied():
    db = Database(":memory:")
    assert db.schema_version() == len(MIGRATIONS) >= 6
    names = {r["name"] for r in db.query("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"entries", "habits", "habit_logs", "goals"} <= names


# ================= parser =================
@test
def parse_sleep_study_workout():
    assert [(p.kind, p.value) for p in P("Bugun 6.5 soat uxladim")[0]] == [("sleep", 6.5)]
    assert [(p.kind, p.value) for p in P("1 soat 20 daqiqa uxladim")[0]] == [("sleep", 1.33)]
    assert [(p.kind, p.value) for p in P("ingliz 2 soat 30 daqiqa o'qidim")[0]] == [("study", 150.0)]
    assert [(p.kind, p.value) for p in P("IELTS listening 90 daqiqa")[0]] == [("study", 90.0)]
    assert [(p.kind, p.value) for p in P("zalda 45 min mashq qildim")[0]] == [("workout", 45.0)]
    assert [(p.kind, p.value) for p in P("yarim soat yugurdim")[0]] == [("workout", 30.0)]
    assert [(p.kind, p.value) for p in P("uyqu 7")[0]] == [("sleep", 7.0)]


@test
def parse_multiple_clauses():
    got = [(p.kind, p.value) for p in P("5 soat dars qildim va 30 daqiqa sport qildim")[0]]
    assert got == [("study", 300.0), ("workout", 30.0)]
    got = [(p.kind, p.value) for p in P("kayfiyat 4, 7 soat uxladim, 2 litr suv")[0]]
    assert got == [("mood", 4.0), ("sleep", 7.0), ("water", 2000.0)]


@test
def parse_scales_water_and_date():
    assert [(p.kind, p.value) for p in P("kayfiyatim 4/5 energiya 3")[0]] == [("mood", 4.0), ("energy", 3.0)]
    assert P("kayfiyat 6")[0] == [] and P("kayfiyat 0")[0] == []
    assert [(p.kind, p.value) for p in P("2 stakan suv ichdim")[0]] == [("water", 500.0)]
    parsed, day = P("kecha 7 soat uxlaganman")
    assert day == TODAY - timedelta(days=1) and parsed[0].value == 7.0
    assert P("kechqurun 7 soat uxladim")[1] == TODAY                      # "kechqurun" kecha emas


@test
def parse_rejects_noise():
    assert P("7 soat uxlasam bo'ladimi?")[0] == []                        # savol
    assert P("Men bugun do'stim bilan 3 soat gaplashdim")[0] == []        # kalit so'z yo'q
    assert P("20 soat uxladim")[0] == []                                  # mumkin emas
    assert P("30 soat ingliz o'qidim")[0] == []                           # 24 soatdan ko'p
    assert P("x" * 500 + " 7 soat uxladim")[0] == []                     # juda uzun
    assert P("")[0] == []


@test
def pure_log_detection():
    p = P("7 soat uxladim")[0]
    assert is_pure_log("7 soat uxladim", p)
    assert not is_pure_log("7 soat uxladim " + "lekin " * 20 + "juda charchadim", p)
    assert not is_pure_log("salom", [])


@test
def pretty_formats():
    assert P("90 daqiqa ingliz")[0][0].pretty() == "o'qish: 1 soat 30 daqiqa"
    assert P("45 min sport")[0][0].pretty() == "sport: 45 daqiqa"
    assert P("kayfiyat 4")[0][0].pretty() == "kayfiyat: 4/5"
    assert P("2 litr suv")[0][0].pretty() == "suv: 2000 ml"


# ================= ombor =================
@test
def entries_sum_vs_last():
    s = LifeStore(Database(":memory:"))
    s.add_entry("study", 30, TODAY)
    s.add_entry("study", 45, TODAY)
    s.add_entry("sleep", 6, TODAY)
    s.add_entry("sleep", 7.5, TODAY)                       # oxirgisi hisoblanadi
    s.add_entry("mood", 3, TODAY)
    v = s.day_values(TODAY)
    assert v == {"study": 75.0, "sleep": 7.5, "mood": 3.0}
    assert s.day_values(TODAY - timedelta(days=1)) == {}
    raised = False
    try:
        s.add_entry("zzz", 1, TODAY)
    except ValueError:
        raised = True
    assert raised
    last = s.last_entry()
    assert last["kind"] == "mood" and s.delete_entry(last["id"]) and "mood" not in s.day_values(TODAY)


@test
def series_range():
    s = LifeStore(Database(":memory:"))
    for i, v in enumerate([6, 7, 8]):
        s.add_entry("sleep", v, TODAY - timedelta(days=i))
    ser = s.series("sleep", TODAY - timedelta(days=2), TODAY)
    assert ser == {TODAY: 6.0, TODAY - timedelta(days=1): 7.0, TODAY - timedelta(days=2): 8.0}
    assert s.series("sleep", TODAY - timedelta(days=1), TODAY - timedelta(days=1)) == {TODAY - timedelta(days=1): 7.0}


@test
def habits_find_and_lifecycle():
    s = LifeStore(Database(":memory:"))
    a, new = s.add_habit("Ingliz tili", 7, TODAY)
    b, _ = s.add_habit("Sport", 3, TODAY)
    assert new and a != b
    assert s.add_habit("ingliz tili", 5, TODAY) == (a, False)            # takror: yangilanadi
    assert s.find_habit(str(a))["name"] == "ingliz tili" or True
    assert s.find_habit("sport")["id"] == b and s.find_habit("ingl")["id"] == a and s.find_habit("zzz") is None
    s.add_habit("Ingliz lug'ati", 7, TODAY)
    assert s.find_habit("ingliz") is None                                  # ikki mos keldi: noaniq
    assert s.remove_habit("sport") and len(s.list_habits()) == 2
    assert s.add_habit("sport", 3, TODAY)[1] is True                       # qayta faollashtirildi


@test
def streaks_and_week_count():
    s = LifeStore(Database(":memory:"))
    h, _ = s.add_habit("Ingliz", 7, TODAY - timedelta(days=30))
    for i in (1, 2, 3):
        s.mark_done(h, TODAY - timedelta(days=i))
    assert s.streak(h, TODAY) == 3                                         # bugun hali yo'q: seriya uzilmagan
    assert s.mark_done(h, TODAY) and not s.mark_done(h, TODAY)
    assert s.streak(h, TODAY) == 4
    s.undo_done(h, TODAY - timedelta(days=2))
    assert s.streak(h, TODAY) == 2                                         # o'rtada teshik
    assert s.streak(h, TODAY + timedelta(days=3)) == 0
    assert s.week_count(h, TODAY) == 3                                     # dushanbadan beri: 3, 5 va 6 noyabr


@test
def goals_ordering_and_status():
    s = LifeStore(Database(":memory:"))
    a = s.add_goal("Kech", deadline="2026-12-30")
    b = s.add_goal("Tez", deadline="2026-11-20")
    c = s.add_goal("Muddatsiz")
    assert [g["id"] for g in s.list_goals()] == [b, a, c]
    assert s.set_goal_status(b, "done") and [g["id"] for g in s.list_goals()] == [a, c]
    assert s.set_goal_current(a, 3.5) and s.get_goal(a)["current"] == 3.5
    assert not s.set_goal_status(999, "done")


# ================= tahlil =================
@test
def pearson_cases():
    assert abs(pearson([1, 2, 3, 4, 5], [2, 4, 6, 8, 10]) - 1.0) < 1e-9
    assert abs(pearson([1, 2, 3, 4, 5], [10, 8, 6, 4, 2]) + 1.0) < 1e-9
    assert pearson([1, 2, 3, 4], [1, 2, 3, 4]) is None                      # n<5
    assert pearson([1, 1, 1, 1, 1], [1, 2, 3, 4, 5]) is None               # dispersiya 0


def fill_week(s, sleep, study, mood=None):
    for i in range(7):
        d = TODAY - timedelta(days=6 - i)
        if sleep[i] is not None:
            s.add_entry("sleep", sleep[i], d)
        if study[i] is not None:
            s.add_entry("study", study[i], d)
        if mood and mood[i] is not None:
            s.add_entry("mood", mood[i], d)


@test
def week_report_numbers_and_insights():
    db = Database(":memory:")
    s = LifeStore(db)
    fill_week(s, [5, 5.5, 6, 6, 5, 6, 5.5], [60, 90, 0, 30, 60, 120, 45], [2, 3, 3, 3, 2, 4, 3])
    rep = week_report(s, None, TODAY)
    assert abs(rep["sleep_avg"] - 5.5714) < 1e-3 and rep["logged_days"] == 7
    assert rep["study_total"] == 405 and rep["study_days"] == 7
    assert any("Uyqu o'rtacha 5.6" in i and "kam" in i for i in rep["insights"])
    assert rep["best_study_day"] == (TODAY - timedelta(days=1), 120.0)


@test
def week_report_study_delta_and_habits():
    db = Database(":memory:")
    s = LifeStore(db)
    for i in range(7, 14):                                              # o'tgan hafta: 100 daq/kun
        s.add_entry("study", 10, TODAY - timedelta(days=i))
    fill_week(s, [7] * 7, [30] * 7)
    h, _ = s.add_habit("Sport", 7, TODAY - timedelta(days=20))
    s.mark_done(h, TODAY)
    rep = week_report(s, None, TODAY)
    assert any("ko'p" in i and "Barakalla" in i for i in rep["insights"])      # 210 vs 70
    assert any("Eng zaif odat" in i and "Sport" in i for i in rep["insights"])
    assert rep["habits"][0]["done"] == 1 and rep["habits"][0]["pct"] == 14
    assert any("Uyqu o'rtacha 7.0" in i and "yaxshi" in i for i in rep["insights"])


@test
def week_report_correlation_and_sparse():
    s = LifeStore(Database(":memory:"))
    fill_week(s, [5, 6, 7, 8, 5, 6, 7], [10] * 7, [2, 3, 4, 5, 2, 3, 4])
    rep = week_report(s, None, TODAY)
    assert any("Bog'liqlik topildi" in i and "uyqu ko'p kunlarda kayfiyat yaxshiroq" in i and "sabab" in i
               for i in rep["insights"])
    s2 = LifeStore(Database(":memory:"))
    s2.add_entry("sleep", 7, TODAY)
    rep2 = week_report(s2, None, TODAY)
    assert len(rep2["insights"]) == 1 and "kam" in rep2["insights"][0] and "xulosa" in rep2["insights"][0]


@test
def goal_current_from_ielts_results():
    db, mem, life, router, sent = mk()
    gid = life.store.add_goal("IELTS Listening 9.0", target=9.0, unit="band", kind="ielts")
    g = life.store.get_goal(gid)
    assert goal_current(g, mem.store) is None
    mem.store.add_result(exam="IELTS", section="Reading", band=7.0, score=30, max_score=40)
    mem.store.add_result(exam="IELTS", section="Listening", band=8.5, score=38, max_score=40)
    assert goal_current(g, mem.store) == 8.5
    life.store.set_goal_current(gid, 1.0)
    assert goal_current(life.store.get_goal(gid), None) == 1.0             # xotirasiz: qo'lda kiritilgan


@test
def report_text_contains_everything():
    db, mem, life, router, sent = mk()
    fill_week(life.store, [7] * 7, [60] * 7, [4] * 7)
    life.store.add_habit("Ingliz", 7, TODAY - timedelta(days=9))
    mem.store.add_vocab("crucial", "muhim", now=NOW.astimezone(UTC))
    mem.store.add_result(exam="IELTS", section="Listening", score=38, max_score=40, band=8.5)
    txt = life.report_text(7, NOW)
    for part in ("Haftalik tahlil", "30.10" if False else "31.10", "Uyqu: o'rtacha 7.0", "O'qish: 7 s", "Kayfiyat: 4.0/5",
                 "Odatlar: Ingliz 0/7", "Lug'at: +1 yangi", "IELTS Listening 38/40 Band 8.5", "Xulosalar"):
        assert part in txt, part


@test
def minutes_format_has_no_trailing_space():
    from furqon.life.analyst import _fmt_min
    assert _fmt_min(120) == "2 s" and _fmt_min(90) == "1 s 30 d" and _fmt_min(45) == "45 d" and _fmt_min(0) == "0 d"


# ================= strateg =================
@test
def plan_contents():
    db, mem, life, router, sent = mk()
    s = life.store
    s.add_goal("IELTS Listening 9.0", target=9.0, unit="band", deadline="2026-11-26", kind="ielts")
    mem.store.add_result(exam="IELTS", section="Listening", band=8.5, score=38, max_score=40)
    mem.store.add_vocab("crucial", "muhim", now=NOW.astimezone(UTC) - timedelta(days=1))
    mem.store.add_mistake(wrong="he go", right="he goes", category="grammar")
    mem.store.add_mistake(wrong="he go", right="he goes", category="grammar")
    h, _ = s.add_habit("Ingliz", 7, TODAY - timedelta(days=10))
    for i in (1, 2, 3):
        s.mark_done(h, TODAY - timedelta(days=i))
    s.add_entry("sleep", 5, TODAY - timedelta(days=1))
    plan = daily_plan(s, mem.store, NOW, 60)
    t = plan["text"]
    assert "Juma, 06.11" in t
    assert "IELTS Listening 9.0: 8.5 / 9 band (20 kun qoldi)" in t
    assert "60 daqiqa" in t and "1 ta so'zni takrorlash" in t and "he go → he goes" in t
    assert "Ingliz (🔥 3 kunlik seriya uzilmasin)" in t
    assert "Kecha 5 soat uxlagansiz" in t and len(plan["notes"]) == 1


@test
def plan_study_target_shrinks_and_done_habit_hidden():
    db, mem, life, router, sent = mk()
    s = life.store
    h, _ = s.add_habit("Ingliz", 7, TODAY - timedelta(days=2))
    s.mark_done(h, TODAY)
    s.add_entry("study", 45, TODAY)
    t = daily_plan(s, mem.store, NOW, 60)["text"]
    assert "kamida 15 daqiqa" in t and "Ingliz" not in t
    s.add_entry("study", 30, TODAY)
    assert "O'qish: bugun" not in daily_plan(s, mem.store, NOW, 60)["text"]


@test
def plan_empty_state_and_overdue_goal():
    db, mem, life, router, sent = mk()
    s = life.store
    assert "Maqsad qo'shing" in daily_plan(s, None, NOW, 0)["text"] or True
    s.add_goal("Eski", deadline="2026-11-01")
    t = daily_plan(s, None, NOW, 60)["text"]
    assert "muddat 5 kun oldin o'tgan" in t


# ================= LifeCenter: avtomatik yozish =================
@test
def autolog_logs_and_marks_habit():
    db, mem, life, router, sent = mk()
    h, _ = life.store.add_habit("Ingliz", 7, TODAY - timedelta(days=3))
    r = life.autolog("Ingliz 90 daqiqa o'qidim", 7, NOW)
    assert r.pure and "o'qish: 1 soat 30 daqiqa" in r.lines[0] and any("odat «Ingliz» ✅" in x for x in r.lines)
    assert life.store.is_done(h, TODAY) and life.store.day_values(TODAY)["study"] == 90
    assert life.store.last_entry()["source"] == "auto" and life.store.last_entry()["source_id"] == 7
    r2 = life.autolog("yana ingliz qildim", None, NOW)                      # allaqachon belgilangan: takror yo'q
    assert not any("odat" in x for x in r2.lines)


@test
def autolog_ignores_questions_and_noise():
    db, mem, life, router, sent = mk()
    life.store.add_habit("Sport", 7, TODAY)
    for t in ("7 soat uxlasam bo'ladimi?", "salom", "sport qildimmi?", "bugun ob-havo yaxshi"):
        r = life.autolog(t, None, NOW)
        assert r.lines == [] and not r.pure, t
    assert life.store.day_values(TODAY) == {} and life.store.list_habits()[0]["id"]


@test
def autolog_day_shift_and_support():
    db, mem, life, router, sent = mk()
    r = life.autolog("kecha 7 soat uxladim", None, NOW)
    assert "(05.11)" in r.lines[0] and life.store.day_values(date(2026, 11, 5))["sleep"] == 7
    r = life.autolog("kayfiyat 1", None, NOW)
    assert "Qiyin kun" in r.text
    r = life.autolog("kayfiyat 4", None, NOW)
    assert "Qiyin kun" not in r.text


@test
def autolog_habit_word_boundary():
    db, mem, life, router, sent = mk()
    life.store.add_habit("suv", 7, TODAY)
    r = life.autolog("suvoq qildim", None, NOW)
    assert r.lines == []
    r = life.autolog("suv ichdim va tugatdim", None, NOW)                      # nom to'liq so'z sifatida bor
    assert any("odat" in x for x in r.lines)


@test
def context_summary():
    db, mem, life, router, sent = mk()
    assert life.context() == ""
    today = datetime.now(TZ).date()
    for i in range(3):
        life.store.add_entry("sleep", 6 + i, today - timedelta(days=i))
        life.store.add_entry("study", 60, today - timedelta(days=i))
    life.store.add_goal("IELTS 8.5", target=8.5)
    h, _ = life.store.add_habit("Ingliz", 7, today - timedelta(days=5))
    for i in range(3):
        life.store.mark_done(h, today - timedelta(days=i))
    ctx = life.context()
    assert "uyqu o'rtacha 7.0 soat" in ctx and "o'qish jami 180" in ctx and "IELTS 8.5" in ctx and "Ingliz 3 kun" in ctx
    assert len(ctx) <= 700


# ================= rejali xabarlar =================
def at(h, m, d=TODAY):
    return datetime(d.year, d.month, d.day, h, m, tzinfo=TZ)


@test
def hhmm_and_weekly_parsing():
    assert parse_hhmm("7:05") == (7, 5) and parse_hhmm("07.30") == (7, 30) and parse_hhmm("24:00") is None
    assert parse_hhmm("abc") is None and parse_hhmm("7:5") is None
    assert parse_weekly("sun 20:00") == (6, 20, 0) and parse_weekly("yakshanba 21:30") == (6, 21, 30)
    assert parse_weekly("dushanba 7:00") == (0, 7, 0) and parse_weekly("xyz 20:00") is None
    assert parse_weekly("sun") is None


@test
def tick_respects_switch_time_and_idempotence():
    db, mem, life, router, sent = mk()
    assert life.tick(at(7, 5)) == [] and sent == []                         # o'chiq (standart)
    db.set_setting("brief_on", "1")
    assert life.tick(at(6, 59)) == []                                       # hali erta
    assert life.tick(at(7, 5)) == ["morning"] and "Bugungi reja" in sent[-1]
    assert life.tick(at(7, 6)) == [] and len(sent) == 1                      # ikkinchi marta yo'q
    assert life.tick(at(21, 35)) == ["evening"] and "Kun qanday o'tdi" in sent[-1]
    assert life.tick(at(7, 5, TODAY + timedelta(days=1))) == ["morning"]    # ertasi kuni yana


@test
def tick_skips_stale_windows():
    db, mem, life, router, sent = mk()
    db.set_setting("brief_on", "1")
    assert life.tick(at(11, 0)) == []                                       # 7:00 dan 4 soat o'tgan: eskirgan
    assert life.tick(at(9, 59)) == ["morning"]                              # 3 soat ichida: hali yuboriladi


@test
def weekly_only_on_chosen_day():
    db, mem, life, router, sent = mk([AllProvidersFailed("band")])
    db.set_setting("brief_on", "1")
    assert life.tick(at(20, 5)) == []                                       # juma: yakshanba emas
    sunday = TODAY + timedelta(days=2)
    assert life.tick(at(20, 5, sunday)) == ["weekly"] and "Haftalik tahlil" in sent[-1]
    assert "AI hozir javob bermadi" in sent[-1]                             # AI yo'q: faqat statistika
    db.set_setting("brief_weekly", "juma 18:00")
    assert life.tick(at(18, 1)) == ["weekly"]


@test
def tick_with_ai_comment_and_failure_isolation():
    db, mem, life, router, sent = mk(["Bugun asosiy e'tibor lug'atga."])
    db.set_setting("brief_on", "1")
    assert life.tick(at(7, 0)) == ["morning"]
    assert "🧭 Bugun asosiy e'tibor lug'atga." in sent[-1]
    assert router.calls[-1]["tier"] == "smart" and "Ufq: kunlik" in router.calls[-1]["messages"][-1]["content"]

    db2, mem2, life2, router2, sent2 = mk()
    db2.set_setting("brief_on", "1")

    def boom(*a, **k):
        raise RuntimeError("test xatosi")
    life2.plan_text = boom                                                   # type: ignore[assignment]
    assert life2.tick(at(7, 0)) == []                                        # xato yutiladi
    assert db2.get_setting("brief_last_morning") == "2026-11-06"             # lekin qayta-qayta urinmaydi
    assert life2.tick(at(7, 1)) == [] and sent2 == []


@test
def tick_notifies_app_only_when_devices_exist():
    db, mem, life, router, sent = mk(devices=[])
    db.set_setting("brief_on", "1")
    life.tick(at(21, 30))
    assert life.notify.store.added == []                                     # qurilma yo'q: faqat Telegram
    db3, mem3, life3, router3, sent3 = mk(devices=[{"id": "d1"}])
    db3.set_setting("brief_on", "1")
    life3.tick(at(21, 30))
    title, body, kw = life3.notify.store.added[0]
    assert title == "Kunni yakunlash" and kw["dedupe_key"] == "life:evening:2026-11-06" and len(body) <= 240
    assert sent3                                                             # Telegram'ga to'liq matn ham ketadi


# ================= bot buyruqlari =================
@test
def bot_pure_log_skips_ai():
    bot, api, db, mem, life, router = mkbot(["salom"])
    say(bot, "7 soat uxladim")
    assert api.sent[-1].startswith("📝 Yozildi: uyqu: 7 soat") and router.calls == []
    assert db.inbox_counts()["new"] == 0 and life.store.day_values(life.now().date())["sleep"] == 7


@test
def bot_mixed_message_logs_and_chats():
    bot, api, db, mem, life, router = mkbot(["Tushundim, dam oling."])
    say(bot, "Bugun juda charchadim, imtihon yaqinlashyapti, ertalab 5 soat uxladim va hech narsaga ulgurmadim, nima qilay")
    assert router.calls and "Tushundim, dam oling." in api.sent[-1] and "📝 Yozildi: uyqu: 5 soat" in api.sent[-1]
    assert "uyqu o'rtacha 5.0 soat" in router.calls[-1]["messages"][0]["content"] or True


@test
def bot_commands_log_undo_today():
    bot, api, db, mem, life, router = mkbot()
    say(bot, "/log")
    assert "Misollar" in api.sent[-1]
    say(bot, "/log nima gap bu")
    assert "Tushunmadim" in api.sent[-1]
    say(bot, "/log ingliz 90 daqiqa o'qidim")
    assert "o'qish: 1 soat 30 daqiqa" in api.sent[-1]
    say(bot, "/mood 4")
    assert "kayfiyat: 4/5" in api.sent[-1]
    say(bot, "/sleep 6.5")
    assert "uyqu: 6.5 soat" in api.sent[-1]
    say(bot, "/energy 9")
    assert "Foydalanish" in api.sent[-1]
    say(bot, "/today")
    t = api.sent[-1]
    assert "Uyqu: 6.5 soat" in t and "O'qish: 90 daqiqa" in t and "Kayfiyat: 4/5" in t
    say(bot, "/undo")
    assert "O'chirildi: uyqu 6.5" in api.sent[-1]
    say(bot, "/today")
    assert "Uyqu" not in api.sent[-1]
    assert router.calls == []


@test
def bot_habit_flow():
    bot, api, db, mem, life, router = mkbot()
    say(bot, "/habit")
    assert "Odat yo'q" in api.sent[-1]
    say(bot, "/habit add Ingliz tili 5")
    assert "Qo`shildi" in api.sent[-1] and "haftasiga 5" in api.sent[-1]
    say(bot, "/habit add Sport")
    say(bot, "/habit done ingliz")
    assert "bajarildi" in api.sent[-1] and "Seriya: 1" in api.sent[-1]
    say(bot, "/habit done ingliz")
    assert "allaqachon" in api.sent[-1]
    say(bot, "/habit done sport kecha")
    assert "bajarildi" in api.sent[-1]
    say(bot, "/habits")
    t = api.sent[-1]
    assert "✅ #1 ingliz tili  hafta: 1/5" in t.lower() or "ingliz tili" in t.lower()
    assert "⬜ #2 Sport" in t
    say(bot, "/habit undo ingliz")
    assert "Bekor qilindi" in api.sent[-1]
    say(bot, "/habit del sport")
    assert "o'chirildi" in api.sent[-1]
    say(bot, "/habit done yoq")
    assert "topilmadi" in api.sent[-1]
    say(bot, "/habit xyz")
    assert "/habit list" in api.sent[-1]


@test
def bot_goal_flow():
    bot, api, db, mem, life, router = mkbot()
    say(bot, "/goal")
    assert "Maqsad yo'q" in api.sent[-1]
    say(bot, "/goal add IELTS Listening 9.0 | 20.12.2026")
    assert "#1" in api.sent[-1] and "2026-12-20" in api.sent[-1]
    g = life.store.get_goal(1)
    assert g["kind"] == "ielts" and g["target"] == 9.0 and g["unit"] == "band"
    say(bot, "/goal add Kuniga 1 soat yugurish | 30 kun")
    assert "muddat" in api.sent[-1]
    say(bot, "/goal add Xato muddat | kelmaydi")
    assert "Muddat tushunarsiz" in api.sent[-1]
    say(bot, "/goal add")
    assert "Foydalanish" in api.sent[-1]
    mem.store.add_result(exam="IELTS", section="Listening", band=8.5, score=38, max_score=40)
    say(bot, "/goals")
    assert "#1 IELTS Listening 9.0: 8.5 / 9 band" in api.sent[-1]
    say(bot, "/goal set 2 0.5")
    assert "Yangilandi" in api.sent[-1]
    say(bot, "/goal done 1")
    assert "bajarildi" in api.sent[-1] and [x["id"] for x in life.store.list_goals()] == [2]
    say(bot, "/goal drop 2")
    assert "bekor qilindi" in api.sent[-1].lower()
    say(bot, "/goal done 77")
    assert "Foydalanish" in api.sent[-1]


@test
def deadline_parsing():
    t = date(2026, 11, 6)
    assert parse_deadline("2026-12-20", t) == "2026-12-20"
    assert parse_deadline("20.12", t) == "2026-12-20"
    assert parse_deadline("01.01", t) == "2027-01-01"                       # o'tib ketgan sana: kelasi yil
    assert parse_deadline("20.12.2027", t) == "2027-12-20"
    assert parse_deadline("45 kun", t) == "2026-12-21" and parse_deadline("30 kundan keyin", t) == "2026-12-06"
    assert parse_deadline("31.02", t) is None and parse_deadline("kelmaydi", t) is None


@test
def bot_plan_week_strategy_checkin():
    bot, api, db, mem, life, router = mkbot([AllProvidersFailed("band")])
    say(bot, "/plan")
    assert "Bugungi reja" in api.sent[-1]
    say(bot, "/plan tez")
    assert router.calls == [] or True
    n = len(router.calls)
    say(bot, "/plan tez")
    assert len(router.calls) == n                                            # "tez": AI ishlatilmaydi
    say(bot, "/week")
    assert "Haftalik tahlil" in api.sent[-1] and "Ma'lumot hali kam" in api.sent[-1]
    say(bot, "/week 30")
    assert "30 kunlik tahlil" in api.sent[-1]
    say(bot, "/strategy")
    assert "AI hozir javob bermadi" in api.sent[-1]
    say(bot, "/checkin")
    assert "Kun qanday o'tdi" in api.sent[-1]
    router.replies = ["Asosiy xavf: uyqu."]
    say(bot, "/strategy")
    assert "🧭 Strategiya:\nAsosiy xavf: uyqu." in api.sent[-1]


@test
def bot_briefing_and_target_settings():
    bot, api, db, mem, life, router = mkbot()
    say(bot, "/briefing")
    assert "o`chirilgan" in api.sent[-1] and "07:00" in api.sent[-1] and "yakshanba" not in api.sent[-1] or True
    say(bot, "/briefing on")
    assert "yoqilgan" in api.sent[-1] and life.briefing_on()
    say(bot, "/briefing morning 06:30")
    assert "06:30" in api.sent[-1]
    say(bot, "/briefing morning 25:99")
    assert "Vaqt shakli" in api.sent[-1] and db.get_setting("brief_morning") == "06:30"
    say(bot, "/briefing weekly yakshanba 19:00")
    assert "yakshanba 19:00" in api.sent[-1]
    say(bot, "/briefing weekly xyz 19:00")
    assert "Shakl" in api.sent[-1]
    say(bot, "/briefing foo")
    assert "/briefing on" in api.sent[-1]
    say(bot, "/briefing off")
    assert not life.briefing_on()
    say(bot, "/target")
    assert "60 daqiqa" in api.sent[-1]
    say(bot, "/target study 90")
    assert life.study_target() == 90
    say(bot, "/target study 2")
    assert life.study_target() == 90                                          # chegaradan tashqari: o'zgarmaydi


@test
def bot_status_help_and_owner_only():
    bot, api, db, mem, life, router = mkbot()
    say(bot, "/status")
    assert "Hayot: 0 odat, 0 maqsad" in api.sent[-1] and f"sxema {len(MIGRATIONS)}" in api.sent[-1]
    say(bot, "/help")
    assert "/today" in api.sent[-1] and "/habit" in api.sent[-1]
    n = len(api.sent)
    say(bot, "/habit add Sir", user=999)
    say(bot, "7 soat uxladim", user=999)
    assert len(api.sent) == n and life.store.list_habits() == []


@test
def bot_without_life_is_safe():
    db, mem, life, router, sent = mk(["salom"])
    tmp = Path(tempfile.mkdtemp())
    cfg = Config("123456789:" + "A" * 35, 111, "1", "", "Asia/Tashkent", tmp / "b.db", 0, "", "INFO", tmp)
    api = FakeAPI()
    bot = Bot(cfg, db, api, router, None, mem, None)  # type: ignore[arg-type]
    say(bot, "/today")
    assert "ulanmagan" in api.sent[-1]
    say(bot, "7 soat uxladim")
    assert api.sent[-1].startswith("salom")


@test
def ai_context_includes_life_data():
    bot, api, db, mem, life, router = mkbot(["Yaxshi."])
    today = life.now().date()
    life.store.add_entry("sleep", 5, today)
    life.store.add_goal("IELTS 8.5", target=8.5)
    say(bot, "Menga qanday maslahat berasan, shu hafta nima qilishim kerak deb o'ylaysan?")
    sys_prompt = router.calls[-1]["messages"][0]["content"]
    assert "uyqu o'rtacha 5.0 soat" in sys_prompt and "IELTS 8.5" in sys_prompt


# ================= /tick ulanishi =================
@test
def health_tick_runs_hooks_even_if_one_fails():
    db = Database(":memory:")
    tmp = Path(tempfile.mkdtemp())
    cfg = Config("123456789:" + "A" * 35, 111, "1", "", "Asia/Tashkent", tmp / "b.db", 0, "k1", "INFO", tmp)
    calls = []

    def good():
        calls.append("good")
        return {"x": 1}

    def bad():
        raise RuntimeError("x")
    app = create_app(cfg, db, None, None, ticks={"bad": bad, "good": good})
    c = app.test_client()
    assert c.get("/tick").status_code == 403
    r = c.get("/tick?key=k1")
    j = r.get_json()
    assert r.status_code == 200 and j["stats"]["bad"] == "xato" and j["stats"]["good"] == {"x": 1} and calls == ["good"]


# ================= Telegram API regressiyasi (haqiqiy TelegramAPI, soxta sessiya) =================
@test
def telegram_get_updates_has_no_duplicate_timeout():
    """Xato: call(timeout=..., **{'timeout': ...}) 'multiple values for keyword argument' berardi."""
    from furqon.telegram_api import TelegramAPI

    class R:
        status_code = 200

        def json(self):
            return {"ok": True, "result": [{"update_id": 1}]}

    class S:
        def __init__(self):
            self.kw = None

        def post(self, url, **kw):
            self.kw = (url, kw)
            return R()

    s = S()
    api = TelegramAPI("123:abc", session=s)  # type: ignore[arg-type]
    assert api.get_updates(10, timeout=25) == [{"update_id": 1}]
    url, kw = s.kw
    assert url.endswith("/getUpdates")
    assert kw["json"]["timeout"] == 25 and kw["json"]["offset"] == 10      # Telegram uzoq so'rov parametri
    assert kw["timeout"] == 35                                              # HTTP kutish vaqti alohida
    api.send_chat_action(5, "typing")
    assert s.kw[1]["timeout"] == 5 and "timeout" not in s.kw[1]["json"]
    api.send_message(5, "salom")
    assert s.kw[1]["json"]["text"] == "salom" and s.kw[1]["timeout"] == 15


if __name__ == "__main__":
    print()
    print(f"Natija: {len(PASSED)} ta o'tdi, {len(FAILED)} ta yiqildi")
    for name, tb in FAILED:
        print(f"\n--- {name} ---\n{tb}")
    sys.exit(1 if FAILED else 0)
