"""7-bosqich oflayn sinovi (Connectors: imzo, klient, outbox, markaz, buyruqlar). Internet KERAK EMAS.

    python tools/test_stage7.py
Ixtiyoriy HAQIQIY sinov: AIOS ko'prik o'rnatilgan papkasini AIOS_DIR bilan bering - AIOS serveri ishga tushiriladi
va FURQON klienti unga haqiqiy HTTP orqali ulanadi:   set AIOS_DIR=C:\\yo'l\\AIOS && python tools/test_stage7.py
"""
from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import traceback
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from furqon.bot import Bot  # noqa: E402
from furqon.config import Config  # noqa: E402
from furqon.connectors import BridgeClient, ConnectorCenter, Outbox, signing  # noqa: E402
from furqon.connectors.commands import parse_task  # noqa: E402
from furqon.connectors.center import Connector  # noqa: E402
from furqon.connectors.outbox import BACKOFF, MAX_ATTEMPTS  # noqa: E402
from furqon.connectors.projects import PROJECTS  # noqa: E402
from furqon.db import MIGRATIONS, Database  # noqa: E402
from furqon.life import LifeCenter  # noqa: E402
from furqon.memory import MemoryCenter  # noqa: E402
from furqon.memory.store import MemoryStore  # noqa: E402

TZ = ZoneInfo("Asia/Tashkent")
UTC = timezone.utc
KEY = "s" * 40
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


# ---------- soxta tarmoq: haqiqiy imzoni TEKSHIRADIGAN "loyiha serveri" ----------
class Resp:
    def __init__(self, status, data):
        self.status_code, self._d = status, data

    def json(self):
        if self._d is None:
            raise ValueError("json emas")
        return self._d


class FakeServer:
    """Bitta loyihaning ko'prigi o'rnida turadi. handler(method, route, payload) -> (status, dict)."""

    def __init__(self, handler=None, key=KEY, user="111"):
        self.handler, self.key, self.user = handler or self.default, key, user
        self.calls: list[tuple] = []
        self.down = False
        self.cache = signing.NonceCache()

    def default(self, method, route, payload):
        if route == "ping":
            return 200, {"ok": True}
        return 200, {"ok": True}

    def request(self, method, url, data=None, headers=None, timeout=None):
        if self.down:
            raise ConnectionError("tarmoq yo'q")
        path = "/" + url.split("//", 1)[1].split("/", 1)[1]
        ok, why, user = signing.verify(self.key, headers, method, path, data or b"", self.cache)
        if not ok:
            return Resp(401, {"error": why})
        if user != self.user:
            return Resp(403, {"error": "forbidden"})
        payload = json.loads(data.decode()) if data else None
        route = path.split("?", 1)[0][len("/api/furqon/"):]
        self.calls.append((method, route, payload))
        st, d = self.handler(method, route, payload)
        return Resp(st, d)


def mkclient(srv, **kw):
    return BridgeClient("https://x.test", srv.key, srv.user, session=srv, **kw)


def mkcenter(servers: dict, owner=111):
    db = Database(":memory:")
    mem = MemoryCenter(db, None, TZ, Path(tempfile.mkdtemp()) / "x")
    life = LifeCenter(db, mem, TZ)
    sent: list[str] = []
    cc = ConnectorCenter(db, mem, life, owner_id=owner, send=sent.append,
                         clients={n: mkclient(s) for n, s in servers.items()})
    return cc, db, sent


def add_words(db, *rows):
    st = MemoryStore(db)
    for w, m, *rest in rows:
        st.add_vocab(w, m, example=rest[0] if rest else "")


# ================= imzo =================
@test
def signing_roundtrip_and_tamper():
    h = signing.sign_headers(KEY, 111, "POST", "/api/furqon/x?a=1", b'{"a":1}')
    assert signing.verify(KEY, h, "POST", "/api/furqon/x?a=1", b'{"a":1}')[:2] == (True, "")
    for args in (("POST", "/api/furqon/x?a=2", b'{"a":1}'), ("POST", "/api/furqon/x?a=1", b'{"a":2}'),
                 ("GET", "/api/furqon/x?a=1", b'{"a":1}')):
        assert not signing.verify(KEY, h, *args)[0]
    h2 = dict(h)
    h2[signing.H_USER] = "999"
    assert not signing.verify(KEY, h2, "POST", "/api/furqon/x?a=1", b'{"a":1}')[0]
    assert not signing.verify("z" * 40, h, "POST", "/api/furqon/x?a=1", b'{"a":1}')[0]


@test
def signing_replay_skew_and_short_key():
    c = signing.NonceCache()
    h = signing.sign_headers(KEY, 1, "GET", "/p")
    assert signing.verify(KEY, h, "GET", "/p", b"", c)[0]
    ok, why, _ = signing.verify(KEY, h, "GET", "/p", b"", c)
    assert not ok and "replay" in why
    old = signing.sign_headers(KEY, 1, "GET", "/p", now=time.time() - 400)
    assert "eskirgan" in signing.verify(KEY, old, "GET", "/p", b"")[1]
    assert not signing.verify("short", signing.sign_headers("short", 1, "GET", "/p"), "GET", "/p", b"")[0]
    assert not signing.verify(KEY, {}, "GET", "/p", b"")[0]


@test
def signing_file_identical_in_project_bridges():
    a = (ROOT / "furqon/connectors/signing.py").read_bytes()
    assert a == (ROOT / "bridges/furqon_signing.py").read_bytes(), "imzo fayllari farq qilyapti"


@test
def nonce_cache_fails_closed_when_flooded():
    c = signing.NonceCache(limit=5)
    res = [c.check_and_add(f"n{i}" * 4, 1000.0) for i in range(8)]
    assert res[:5] == [True] * 5 and not any(res[5:])


# ================= klient =================
@test
def client_ok_and_signed():
    s = FakeServer()
    r = mkclient(s).request("POST", "/api/furqon/tasks", {"title": "Ö'qish"})
    assert r.ok and s.calls[0][2]["title"] == "Ö'qish"          # unicode tanada imzo to'g'ri


@test
def client_error_classes():
    s = FakeServer(lambda m, r, p: (500, {"error": "boom"}))
    r = mkclient(s).request("GET", "/api/furqon/ping")
    assert not r.ok and r.retryable
    s.handler = lambda m, r, p: (400, {"error": "bad"})
    r = mkclient(s).request("GET", "/api/furqon/ping")
    assert not r.ok and not r.retryable and r.error == "bad"
    bad = BridgeClient("https://x.test", "w" * 40, "111", session=FakeServer())
    r = bad.request("GET", "/api/furqon/ping")
    assert r.status == 401 and "FURQON_BRIDGE_KEY" in r.error and not r.retryable
    s.handler = lambda m, r, p: (404, {})
    assert "ko'prik" in mkclient(s).request("GET", "/api/furqon/ping").error


@test
def client_network_error_and_non_json():
    s = FakeServer()
    s.down = True
    r = mkclient(s).request("GET", "/api/furqon/ping")
    assert not r.ok and r.retryable and "tarmoq" in r.error
    s.down = False
    s.handler = lambda m, r, p: (200, None)
    assert mkclient(s).request("GET", "/api/furqon/ping").ok


@test
def client_circuit_breaker_opens_and_recovers():
    now = [time.time()]
    s = FakeServer()
    s.down = True
    c = mkclient(s, clock=lambda: now[0])
    for _ in range(4):
        c.request("GET", "/api/furqon/ping")
    assert c.breaker_open()
    s.down = False
    assert "to'xtatilgan" in c.request("GET", "/api/furqon/ping").error and not s.calls
    now[0] += 130
    assert c.request("GET", "/api/furqon/ping").ok and not c.breaker_open()


@test
def client_unconfigured():
    c = BridgeClient("", "", "")
    assert not c.configured and "sozlanmagan" in c.request("GET", "/x").error
    assert not BridgeClient("https://x", "short", "1").configured


# ================= outbox =================
@test
def outbox_idempotent_and_counts():
    db = Database(":memory:")
    ob = Outbox(db)
    assert ob.add("aios", "vocab.add", {"a": 1}, "k1") and not ob.add("aios", "vocab.add", {"a": 1}, "k1")
    assert ob.add("discipline", "task.add", {}, "k1")          # boshqa loyiha - boshqa kalit maydoni
    assert ob.counts("aios")["pending"] == 1 and ob.counts()["pending"] == 2


@test
def outbox_backoff_dead_and_retry():
    db = Database(":memory:")
    ob = Outbox(db)
    t0 = datetime(2026, 11, 6, 9, 0, tzinfo=UTC)
    ob.add("aios", "x", {}, "k", now=t0)
    oid = ob.due("aios", now=t0)[0]["id"]
    assert ob.mark_failed(oid, "e", True, now=t0) == "retry"
    assert not ob.due("aios", now=t0 + timedelta(seconds=BACKOFF[0] - 1))
    assert ob.due("aios", now=t0 + timedelta(seconds=BACKOFF[0] + 1))
    for _ in range(MAX_ATTEMPTS - 2):
        ob.mark_failed(oid, "e", True, now=t0)
    assert ob.mark_failed(oid, "e", True, now=t0) == "dead" and ob.counts("aios")["dead"] == 1
    assert ob.retry_dead("aios") == 1 and ob.counts("aios")["pending"] == 1
    ob.add("aios", "x", {}, "k2", now=t0)
    assert ob.mark_failed(ob.due("aios", now=t0 + timedelta(days=1))[-1]["id"], "400", False) == "dead"


@test
def outbox_purge_keeps_pending():
    db = Database(":memory:")
    ob = Outbox(db)
    ob.add("a", "x", {}, "1")
    ob.add("a", "x", {}, "2")
    ob.mark_sent(ob.due("a")[0]["id"], now=datetime.now(UTC) - timedelta(days=40))
    assert ob.purge(30) == 1 and ob.counts()["pending"] == 1


@test
def migration_7_creates_outbox_and_upgrades():
    assert len(MIGRATIONS) >= 7
    db = Database(":memory:")
    assert db.schema_version() == len(MIGRATIONS)
    assert db.query("SELECT name FROM sqlite_master WHERE name='outbox'")


# ================= markaz =================
@test
def env_config_parsing():
    env = {"AIOS_URL": "https://a.test/", "FURQON_BRIDGE_KEY": KEY, "DISCIPLINE_URL": "https://d.test",
           "DISCIPLINE_BRIDGE_KEY": "d" * 30, "DISCIPLINE_USER_ID": "5", "EXERCISE_URL": "https://e.test"}
    cc = ConnectorCenter(Database(":memory:"), env=env, owner_id=111)
    a, d, e = cc.get("aios"), cc.get("discipline"), cc.get("exercise")
    assert a.client.base == "https://a.test" and a.client.user == "111" and a.configured
    assert d.client.key == "d" * 30 and d.client.user == "5"
    assert e and e.configured                                   # umumiy kalit
    cc2 = ConnectorCenter(Database(":memory:"), env={"AIOS_URL": "https://a.test"}, owner_id=1)
    assert not cc2.get("aios").configured and "kalit" in cc2.status_text(live=False)
    assert not ConnectorCenter(Database(":memory:"), env={}).any_configured()


@test
def sync_vocab_filters_and_is_idempotent():
    s = FakeServer()
    cc, db, _ = mkcenter({"aios": s})
    add_words(db, ("ubiquitous", "hamma joyda", "Phones are ubiquitous."), ("mitigate", "yengillashtirmoq"),
              ("nomeaning", ""), ("secret", "parol: hunter2xyz"))
    assert cc.sync_vocab() == 2 and cc.sync_vocab() == 0
    cc.set_sync("aios", False)
    add_words(db, ("extra", "qo'shimcha"))
    assert cc.sync_vocab() == 0
    cc.set_sync("aios", True)
    assert cc.sync_vocab() == 1


@test
def flush_batches_into_one_request_per_category():
    s = FakeServer()
    cc, db, _ = mkcenter({"aios": s})
    add_words(db, *[(f"word{chr(97 + i)}", f"ma'no{chr(97 + i)}") for i in range(30)])
    cc.sync_vocab()
    st = cc.flush()
    assert st["sent"] == 30
    adds = [c for c in s.calls if c[1] == "vocab/add"]
    assert len(adds) == 2 and len(adds[0][2]["items"]) == 25 and adds[0][2]["category"] == "FURQON"
    cc.set_sync("aios", True)
    cc.db.set_setting("aios_category", "IELTS")
    cc.sync_vocab()                                            # kategoriya o'zgardi -> qayta yuboriladi
    assert cc.outbox.counts("aios")["pending"] == 30


@test
def enrichment_requeues_changed_word():
    s = FakeServer()
    cc, db, _ = mkcenter({"aios": s})
    add_words(db, ("resilient", "chidamli"))
    cc.sync_vocab()
    cc.flush()
    MemoryStore(db).enrich(MemoryStore(db).find_vocab("resilient")["id"], example="She is resilient.")
    assert cc.sync_vocab() == 1


@test
def flush_failure_backs_off_then_recovers():
    s = FakeServer()
    cc, db, _ = mkcenter({"aios": s})
    add_words(db, ("alpha", "birinchi"))
    cc.sync_vocab()
    s.down = True
    st = cc.flush()
    assert st["retry"] == 1 and cc.outbox.counts("aios")["pending"] == 1
    assert cc.flush() == {"sent": 0, "retry": 0, "dead": 0}       # backoff: hali vaqti kelmadi
    db.execute("UPDATE outbox SET next_try='2000-01-01T00:00:00+00:00'")
    s.down = False
    cc.get("aios").client._open_until = 0
    assert cc.flush()["sent"] == 1 and cc.outbox.counts("aios")["sent"] == 1


@test
def permanent_rejection_goes_dead_and_notifies_once():
    s = FakeServer(lambda m, r, p: (400, {"error": "so'z noto'g'ri"}))
    cc, db, sent = mkcenter({"aios": s})
    add_words(db, ("alpha", "birinchi"))
    cc.sync_vocab()
    st = cc.flush()
    assert st["dead"] == 1 and len(sent) == 1 and "/connectors" in sent[0]
    assert cc.flush()["dead"] == 0 and len(sent) == 1


@test
def discipline_add_task_online_duplicate_and_offline_queue():
    def h(m, route, p):
        if route == "tasks" and m == "POST":
            return 201, {"ok": True, "duplicate": p["title"] == "Takror", "task": {"id": 7, "title": p["title"]}}
        return 200, {"ok": True}
    s = FakeServer(h)
    cc, db, _ = mkcenter({"discipline": s})
    assert "#7" in cc.add_task("Kitob", None, "21:00")
    assert "allaqachon" in cc.add_task("Takror")
    s.down = True
    msg = cc.add_task("Offline vazifa", "2026-11-08", "09:00")
    assert "navbatga" in msg.lower() and cc.outbox.counts("discipline")["pending"] == 1
    cc.add_task("Offline vazifa", "2026-11-08", "09:00")          # ikkinchi urinish navbatni ko'paytirmaydi
    assert cc.outbox.counts("discipline")["pending"] == 1
    s.down = False
    db.execute("UPDATE outbox SET next_try='2000-01-01T00:00:00+00:00'")
    cc.get("discipline").client._open_until = 0
    assert cc.flush()["sent"] == 1
    assert [c for c in s.calls if c[2] and c[2].get("title") == "Offline vazifa"]


@test
def discipline_rejects_non_retryable_message():
    s = FakeServer(lambda m, r, p: (400, {"error": "Nomi bo'sh bo'lmasin"}))
    cc, db, _ = mkcenter({"discipline": s})
    assert "qabul qilmadi" in cc.add_task("x") and cc.outbox.counts()["pending"] == 0


@test
def discipline_list_and_complete_text():
    def h(m, route, p):
        if route == "tasks":
            return 200, {"ok": True, "tasks": [{"id": 3, "title": "Sport", "start_time": "07:00", "done": True},
                                               {"id": 4, "title": "IELTS", "start_time": None, "done": False}],
                         "summary": {"done": 1, "total": 2}}
        if route == "tasks/4/complete":
            return 200, {"ok": True, "task": {"title": "IELTS"}, "reward": {"gained": 20}}
        return 404, {"error": "yo'q"}
    cc, _, _ = mkcenter({"discipline": FakeServer(h)})
    t = cc.tasks_text()
    assert "(1/2)" in t and "#3" in t and "#4" in t and "✔" in t
    assert "+20 XP" in cc.complete_task(4) and "Bajarilmadi" in cc.complete_task(99)
    assert "ulanmagan" in ConnectorCenter(Database(":memory:")).tasks_text()


@test
def aios_summary_context_and_text():
    data = {"ok": True, "words_total": 120, "mastered": 30, "due": 12, "streak": 5, "xp": 900, "weaknesses": ["Listening/MCQ"]}
    cc, db, _ = mkcenter({"aios": FakeServer(lambda m, r, p: (200, data))})
    assert cc.context() == ""
    txt = cc.aios_text()
    assert "120" in txt and "Listening/MCQ" in txt and "Streak: 5" in txt
    assert "streak: 5" in cc.context() and "takrorlash kerak: 12" in cc.context()


@test
def summaries_refresh_respects_ttl():
    s = FakeServer(lambda m, r, p: (200, {"ok": True, "words_total": 1}))
    cc, _, _ = mkcenter({"aios": s})
    n = datetime(2026, 11, 6, 9, 0, tzinfo=UTC)
    cc.refresh_summaries(now=n)
    cc.refresh_summaries(now=n + timedelta(minutes=30))
    assert len([c for c in s.calls if c[1] == "summary"]) == 1
    cc.refresh_summaries(now=n + timedelta(minutes=200))
    assert len([c for c in s.calls if c[1] == "summary"]) == 2


@test
def workouts_sync_from_life_entries():
    s = FakeServer()
    cc, db, _ = mkcenter({"exercise": s})
    cc.life.store.add_entry("workout", 45, datetime(2026, 11, 6).date(), "yugurish")
    assert cc.sync_workouts() == 1 and cc.sync_workouts() == 0
    cc.flush()
    assert s.calls[-1][1] == "workouts" and s.calls[-1][2]["minutes"] == 45


@test
def tick_without_connectors_is_noop():
    assert ConnectorCenter(Database(":memory:")).tick() == {}


@test
def status_text_shows_live_state_and_errors():
    good, bad = FakeServer(), FakeServer(key="q" * 40)
    cc, _, _ = mkcenter({"aios": good})
    cc.connectors["discipline"] = Connector(PROJECTS["discipline"], BridgeClient("https://x.test", KEY, "111", session=bad))
    t = cc.status_text()
    assert "AIOS" in t and "ishlayapti" in t and "xato" in t and "FURQON_BRIDGE_KEY" in t


# ================= buyruqlar =================
@test
def parse_task_variants():
    now = datetime(2026, 11, 6, 10, 0, tzinfo=TZ)
    assert parse_task("21:00 Ingliz takrori", now) == {"title": "Ingliz takrori", "date": None, "start_time": "21:00", "duration_min": None}
    t = parse_task("ertaga 9:30 Sport 45 daqiqa", now)
    assert t == {"title": "Sport", "date": "2026-11-07", "start_time": "09:30", "duration_min": 45}
    assert parse_task("2026-12-01 IELTS mock", now)["date"] == "2026-12-01"
    assert parse_task("bugun 120 min Loyiha ustida", now)["duration_min"] == 120
    assert parse_task("ertaga 10:00", now) is None and parse_task("", now) is None
    assert len(parse_task("x" * 200, now)["title"]) == 80


class FakeAPI:
    def __init__(self):
        self.sent: list[str] = []

    def send_message(self, chat_id, text, **kw):
        self.sent.append(text)
        return []

    def send_chat_action(self, *a, **k):
        pass


def mkbot(servers):
    cc, db, sent = mkcenter(servers)
    tmp = Path(tempfile.mkdtemp())
    cfg = Config("123456789:" + "A" * 35, 111, "1", "", "Asia/Tashkent", tmp / "b.db", 0, "", "INFO", tmp)
    api = FakeAPI()
    return Bot(cfg, db, api, None, None, cc.memory, cc.life, cc), api, cc  # type: ignore[arg-type]


def say(bot, text, mid=[9000]):
    mid[0] += 1
    bot.handle_update({"update_id": mid[0], "message": {"message_id": mid[0], "chat": {"id": 111, "type": "private"},
                                                         "from": {"id": 111}, "text": text}})


@test
def bot_commands_end_to_end():
    def h(m, route, p):
        if route == "tasks" and m == "POST":
            return 201, {"ok": True, "task": {"id": 9, "title": p["title"]}}
        if route == "summary":
            return 200, {"ok": True, "words_total": 5, "mastered": 1, "due": 2, "streak": 3, "xp": 10, "weaknesses": []}
        return 200, {"ok": True}
    bot, api, cc = mkbot({"aios": FakeServer(h), "discipline": FakeServer(h)})
    say(bot, "/task ertaga 08:00 Yugurish 30 daqiqa")
    assert "#9" in api.sent[-1]
    assert cc.get("discipline")  # noqa
    say(bot, "/task")
    assert "Misollar" in api.sent[-1]
    say(bot, "/aiosinfo")
    assert "5 so'z" in api.sent[-1]
    say(bot, "/aioscat IELTS Vocab")
    assert cc.category() == "IELTS Vocab"
    say(bot, "/sync aios off")
    assert "o`chirildi" in api.sent[-1] and not cc.sync_on("aios")
    say(bot, "/sync aios on")
    say(bot, "/sync now")
    assert api.sent[-1].startswith("Sinxron")
    say(bot, "/connectors")
    assert "AIOS" in api.sent[-1] and "Discipline" in api.sent[-1]
    say(bot, "/connectors retry")
    assert "qayta navbatga" in api.sent[-1]
    say(bot, "/taskdone abc")
    assert "Foydalanish" in api.sent[-1]
    say(bot, "/status")
    assert "Ilovalar:" in api.sent[-1]


@test
def bot_without_connectors_is_safe():
    cc, db, _ = mkcenter({})
    tmp = Path(tempfile.mkdtemp())
    cfg = Config("123456789:" + "A" * 35, 111, "1", "", "Asia/Tashkent", tmp / "b.db", 0, "", "INFO", tmp)
    api = FakeAPI()
    bot = Bot(cfg, db, api, None, None, None, None)  # type: ignore[arg-type]
    say(bot, "/connectors")
    assert "ulanmagan" in api.sent[-1]
    say(bot, "/status")
    assert "Ilovalar" in api.sent[-1]


@test
def connector_context_reaches_ai_prompt_extra():
    data = {"ok": True, "words_total": 9, "due": 4, "streak": 2, "xp": 1}
    bot, api, cc = mkbot({"aios": FakeServer(lambda m, r, p: (200, data))})
    cc.refresh_summaries(force=True)
    assert "AIOS" in bot._mem_extra()


@test
def no_secret_leaves_in_outbox_payloads():
    s = FakeServer()
    cc, db, _ = mkcenter({"aios": s})
    add_words(db, ("tokenword", "ghp_" + "a" * 30), ("fine", "yaxshi"))
    cc.sync_vocab()
    cc.flush()
    sent_json = json.dumps([c[2] for c in s.calls])
    assert "ghp_" not in sent_json and "fine" in sent_json


# ================= HAQIQIY AIOS serveriga ulanish (ixtiyoriy) =================
def real_aios_e2e():
    d = os.environ.get("AIOS_DIR", "").strip()
    if not d:
        print("  --     real_aios_e2e o'tkazib yuborildi (AIOS_DIR berilmagan)")
        return
    d = str(Path(d))
    if not (Path(d) / "furqon_bridge.py").exists():
        raise AssertionError("AIOS_DIR da furqon_bridge.py yo'q: avval apply_aios.py ni ishga tushiring")
    tmp = tempfile.mkdtemp(prefix="aios_e2e_")
    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()
    env = dict(os.environ, AIOS_DATA_DIR=tmp, AIOS_ADMIN_IDS="111", FURQON_BRIDGE_KEY=KEY, PYTHONPATH=d)
    code = ("import api_server,time;api_server.start_api_server('1:T',host='127.0.0.1',port=%d);time.sleep(60)" % port)
    p = subprocess.Popen([sys.executable, "-c", code], cwd=d, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(60):
            try:
                socket.create_connection(("127.0.0.1", port), 0.3).close()
                break
            except OSError:
                time.sleep(0.2)
        import requests
        cc = ConnectorCenter(Database(":memory:"), env={"AIOS_URL": f"http://127.0.0.1:{port}", "FURQON_BRIDGE_KEY": KEY},
                             owner_id=111, session=requests.Session())
        add_words(cc.db, ("ubiquitous", "hamma joyda", "Phones are ubiquitous."), ("mitigate", "yengillashtirmoq"))
        assert cc.get("aios").ping().ok
        assert cc.sync_vocab() == 2 and cc.flush()["sent"] == 2
        txt = cc.aios_text()
        assert "2 so'z" in txt, txt
        cc.db.execute("UPDATE outbox SET status='pending'")
        assert cc.flush()["sent"] == 2                          # qayta yuborish AIOS'da nusxa yaratmaydi
        assert "2 so'z" in cc.aios_text()
        wrong = ConnectorCenter(Database(":memory:"), env={"AIOS_URL": f"http://127.0.0.1:{port}", "FURQON_BRIDGE_KEY": "x" * 40},
                                owner_id=111, session=requests.Session())
        assert "401" in wrong.status_text() or "imzo" in wrong.status_text()
        print("  OK     real_aios_e2e (haqiqiy AIOS serveri, haqiqiy HTTP)")
        PASSED.append("real_aios_e2e")
    finally:
        p.kill()


if os.environ.get("AIOS_DIR", "").strip():
    try:
        real_aios_e2e()
    except Exception:  # noqa: BLE001
        FAILED.append(("real_aios_e2e", traceback.format_exc()))
        print("  XATO   real_aios_e2e")
else:
    real_aios_e2e()


# ================= v2: zaxira nusxa va to'liq kuzatuv =================
@test
def mirror_backup_two_copies_report_and_results():
    disc_data = {"tasks": [{"planned_date": "2026-11-10", "done": True, "title": "a"},
                           {"planned_date": "2026-11-10", "done": False, "title": "b"}]}
    aios_data = {"results_log": [{"skill": "Listening", "score": 31, "band": 7.0, "date": "2026-11-10", "ts": 1}]}

    def dh(method, route, payload):
        if route == "export":
            return 200, {"ok": True, "data": disc_data}
        if route.startswith("history"):
            return 200, {"ok": True, "total": 2, "done": 1, "percent": 50,
                         "days": [{"date": "2026-11-10", "total": 2, "done": 1, "percent": 50, "missed": ["b"], "completed": ["a"]}]}
        return 200, {"ok": True}

    def ah(method, route, payload):
        if route == "export":
            return 200, {"ok": True, "data": aios_data}
        if route == "history":
            return 200, {"ok": True, "history": [{"date": "2026-11-09", "mode": "full", "title": "T1", "correct": 30, "total": 40, "percent": 75}],
                         "skills": {}, "weaknesses": []}
        if route == "results" and method == "GET":
            return 200, {"ok": True, "results": aios_data["results_log"]}
        if route == "results" and method == "POST":
            return 200, {"ok": True, "result": payload}
        return 200, {"ok": True}

    ds, as_ = FakeServer(dh), FakeServer(ah)
    cc, db, _ = mkcenter({"discipline": ds, "aios": as_})
    assert cc.mirror.pull_all(force=True) == {"discipline": True, "aios": True}
    assert cc.mirror.pull("discipline")[0]          # ikkinchi marta: latest + prev
    assert db.get_setting("mirror_discipline_prev") and db.get_setting("mirror_discipline_latest")
    assert cc.mirror.pull_all() == {}               # yangi nusxa bor: qayta tortmaydi
    assert "1/2" in cc.mirror.discipline_report(3) and "b" in cc.mirror.discipline_report(3)
    rt = cc.mirror.results_text()
    assert "Listening" in rt and "7.0" in rt and "T1" in rt
    assert "yozildi" in cc.mirror.add_result("Listening", 32, 7.5)
    assert "oxirgi Listening testi 2026-11-10" in cc.context()
    as_.down = True                                  # sayt uxlab yotibdi: nusxadan javob beradi
    assert "Listening" in cc.context()
    assert cc.mirror.pull("aios")[0] is False


if __name__ == "__main__":
    print()
    print(f"Natija: {len(PASSED)} ta o'tdi, {len(FAILED)} ta yiqildi")
    for name, tb in FAILED:
        print(f"\n--- {name} ---\n{tb}")
    sys.exit(1 if FAILED else 0)
