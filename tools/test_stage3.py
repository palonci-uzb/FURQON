"""3-bosqich oflayn sinovi (Notification Center). Internet, Firebase va telefon KERAK EMAS.

    python tools/test_stage3.py
"""
from __future__ import annotations

import json
import sys
import tempfile
import traceback
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import requests  # noqa: E402

from furqon.bot import Bot  # noqa: E402
from furqon.config import Config  # noqa: E402
from furqon.db import MIGRATIONS, Database  # noqa: E402
from furqon.health import create_app  # noqa: E402
from furqon.notify import FCMPush, NotificationCenter, NullPush, PushResult  # noqa: E402
from furqon.notify.dispatcher import BACKOFF  # noqa: E402
from furqon.notify.store import iso  # noqa: E402
from furqon.timeparse import describe_repeat, next_due, parse_when  # noqa: E402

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


def raises(exc, fn, *a):
    try:
        fn(*a)
    except exc:
        return
    raise AssertionError(f"{exc.__name__} kutilgan edi")


# ============ vaqt parseri ============
NOW = datetime(2026, 11, 4, 10, 0, tzinfo=TZ)   # chorshanba


def P(text, now=NOW):
    return parse_when(text, now)


@test
def parse_simple_times():
    p = P("18:00 dars qilish")
    assert p.due == datetime(2026, 11, 4, 18, 0, tzinfo=TZ) and p.rest == "dars qilish" and p.repeat == ""
    assert P("09:00 dars").due == datetime(2026, 11, 5, 9, 0, tzinfo=TZ)      # o'tib ketgan: ertaga
    assert P("9 da dars").due == datetime(2026, 11, 5, 9, 0, tzinfo=TZ)
    assert P("18 da dars").due == datetime(2026, 11, 4, 18, 0, tzinfo=TZ)


@test
def parse_day_words_and_case():
    p = P("Ertaga 9:00 Uyg'on Dentist")
    assert p.due == datetime(2026, 11, 5, 9, 0, tzinfo=TZ) and p.rest == "Uyg'on Dentist"
    assert P("indinga 7:30 x").due.day == 6
    assert P("bugun 23:59 x").due.hour == 23
    assert P("ERTAGA 08:00 x").due.day == 5
    assert P("ertaga 9:00 Oʻqish").rest == "Oʻqish"


@test
def parse_relative():
    assert P("30 daqiqadan keyin Choy").due == datetime(2026, 11, 4, 10, 30, tzinfo=TZ)
    assert P("30 daqiqadan keyin Choy").rest == "Choy"
    assert P("2 soatdan keyin x").due.hour == 12
    assert P("1 kundan keyin x").due == datetime(2026, 11, 5, 10, 0, tzinfo=TZ)
    assert P("10 min keyin x").due.minute == 10


@test
def parse_dates_and_weekdays():
    assert P("2026-12-01 10:00 x").due == datetime(2026, 12, 1, 10, 0, tzinfo=TZ)
    assert P("05.12 10:00 x").due == datetime(2026, 12, 5, 10, 0, tzinfo=TZ)
    assert P("juma 15:00 x").due == datetime(2026, 11, 6, 15, 0, tzinfo=TZ)
    assert P("chorshanba 09:00 x").due == datetime(2026, 11, 11, 9, 0, tzinfo=TZ)  # bugun o'tgan: keyingi hafta
    raises(ValueError, P, "2026-01-01 10:00 x")


@test
def parse_repeats():
    p = P("har kuni 07:00 Suv ich")
    assert p.repeat == "daily" and p.due == datetime(2026, 11, 5, 7, 0, tzinfo=TZ) and p.rest == "Suv ich"
    assert P("har kuni 18:00 x").due == datetime(2026, 11, 4, 18, 0, tzinfo=TZ)
    p = P("ish kunlari 08:00 Ish")
    assert p.repeat == "weekdays" and p.due == datetime(2026, 11, 5, 8, 0, tzinfo=TZ)
    fri = datetime(2026, 11, 6, 10, 0, tzinfo=TZ)
    assert P("ish kunlari 08:00 x", fri).due == datetime(2026, 11, 9, 8, 0, tzinfo=TZ)   # dushanba
    p = P("har dushanba va juma 19:00 Sport")
    assert p.repeat == "weekly:0,4" and p.due == datetime(2026, 11, 6, 19, 0, tzinfo=TZ) and p.rest == "Sport"
    assert P("har hafta 12:00 x").repeat == "weekly:2"
    p = P("har oy 15:00 x")
    assert p.repeat == "monthly" and p.due == datetime(2026, 11, 4, 15, 0, tzinfo=TZ)


@test
def parse_errors():
    for bad in ("", "salom", "25:00 x", "12:75 x", "0 daqiqadan keyin x", "ertaga x"):
        raises(ValueError, P, bad)


@test
def next_due_edge_cases():
    assert next_due(datetime(2026, 1, 31, 12, tzinfo=TZ), "monthly", 10, 0) == datetime(2026, 2, 28, 10, tzinfo=TZ)
    assert next_due(datetime(2026, 11, 4, 10, tzinfo=TZ), "daily", 10, 0) == datetime(2026, 11, 5, 10, tzinfo=TZ)
    assert describe_repeat("weekly:0,4") == "har Du, Ju" and describe_repeat("") == "bir marta"


# ============ qurilma / baza ============
def _cfg(tick="s3"):
    tmp = Path(tempfile.mkdtemp())
    return Config("123456789:" + "A" * 35, 111, "1", "", "Asia/Tashkent", tmp / "x.db", 0, tick, "INFO", tmp)


def client(c):
    return create_app(_cfg(), c.store.db, None, c).test_client()


class FakePush:
    configured = True

    def __init__(self):
        self.sent: list[tuple[str, dict, bool]] = []
        self.script: dict[str, list[PushResult]] = {}

    def send(self, token, data, high=True):
        self.sent.append((token, data, high))
        q = self.script.get(token)
        if q:
            return q.pop(0) if len(q) > 1 else q[0]
        return PushResult(True)


def mk(push=None, telegram=True):
    tmp = Path(tempfile.mkdtemp())
    db = Database(tmp / "t.db")
    tg: list[str] = []
    push = push if push is not None else FakePush()
    c = NotificationCenter(db, TZ, push, (lambda t: tg.append(t)) if telegram else None, "https://f.test")
    return db, c, push, tg


def add_dev(c, name="Tel", fcm="tok", caps=None):
    code = c.store.create_pair_code()
    assert c.store.consume_pair_code(code)
    did, token = c.store.register_device(name, "android", fcm)
    if caps:
        c.store.touch_device(did, caps=caps)
    return did, token


@test
def migration_4_applied():
    db, *_ = mk()
    assert db.schema_version() == len(MIGRATIONS) >= 4


@test
def pair_code_single_use_and_expiry():
    _, c, _, _ = mk()
    code = c.store.create_pair_code()
    assert len(code) == 6 and code.isdigit()
    assert c.store.consume_pair_code(code) is True
    assert c.store.consume_pair_code(code) is False
    old = c.store.create_pair_code(ttl_min=10)
    assert c.store.consume_pair_code(old, now=datetime.now(UTC) + timedelta(minutes=11)) is False
    assert c.store.consume_pair_code("000000x") is False


@test
def device_token_is_hashed_and_revocable():
    db, c, _, _ = mk()
    did, token = c.store.register_device("Tel", "android", None)
    assert c.store.device_by_token(token)["id"] == did
    assert c.store.device_by_token("xato") is None
    dump = json.dumps([dict(r) for r in db.query("SELECT * FROM devices")])
    assert token not in dump, "token ochiq saqlanmasligi kerak"
    assert c.store.remove_device(did) and c.store.device_by_token(token) is None


@test
def caps_merge():
    _, c, _, _ = mk()
    did, _ = add_dev(c)
    c.store.touch_device(did, caps={"notifications": True})
    c.store.touch_device(did, caps={"exact_alarm": True, "notifications": False})
    assert c.store.caps(did) == {"notifications": False, "exact_alarm": True}


# ============ dispatcher ============
NOW_UTC = datetime(2026, 11, 4, 9, 0, tzinfo=UTC)   # = 14:00 Toshkent


@test
def reminder_delivered_via_fcm():
    _, c, push, tg = mk()
    did, _ = add_dev(c, fcm="T1")
    nid = c.store.add_notification("Dars", NOW_UTC, "tafsilot")
    st = c.dispatcher.tick(NOW_UTC)
    assert st["sent"] == 1 and c.store.get_notification(nid)["status"] == "sent"
    token, data, high = push.sent[0]
    assert token == "T1" and data["title"] == "Dars" and data["id"] == str(nid)
    assert all(isinstance(v, str) for v in data.values()) and high is False
    assert tg == []
    assert c.store.get_device(did)["last_push_ok"]


@test
def future_reminder_waits():
    _, c, push, _ = mk()
    add_dev(c)
    c.store.add_notification("Keyin", NOW_UTC + timedelta(minutes=5))
    assert sum(c.dispatcher.tick(NOW_UTC).values()) == 0 and push.sent == []
    assert c.dispatcher.tick(NOW_UTC + timedelta(minutes=5))["sent"] == 1


@test
def invalid_token_cleared_then_pull_delivery():
    _, c, push, tg = mk()
    did, _ = add_dev(c, fcm="BAD")
    push.script["BAD"] = [PushResult(False, invalid_token=True, error="UNREGISTERED")]
    nid = c.store.add_notification("X", NOW_UTC)
    assert c.dispatcher.tick(NOW_UTC)["retry"] == 1
    assert c.store.get_device(did)["fcm_token"] is None
    assert any("Ilovaga yetkazib bo'lmadi" in t for t in tg)
    st = c.dispatcher.tick(NOW_UTC + timedelta(seconds=BACKOFF[0] + 1))
    assert st["sent"] == 1
    assert [d["channel"] for d in c.store.deliveries_for(nid)][-1] == "pull"


@test
def retry_backoff_and_final_failure():
    _, c, push, tg = mk()
    add_dev(c, fcm="T")
    push.script["T"] = [PushResult(False, retryable=True, error="503")]
    nid = c.store.add_notification("X", NOW_UTC)
    t = NOW_UTC
    c.dispatcher.tick(t)
    n = c.store.get_notification(nid)
    assert n["status"] == "scheduled" and n["attempts"] == 1
    assert sum(c.dispatcher.tick(t + timedelta(seconds=10)).values()) == 0   # backoff tugamadi
    for i in range(1, len(BACKOFF)):
        t += timedelta(seconds=BACKOFF[i - 1] + 1)
        c.dispatcher.tick(t)
    assert c.store.get_notification(nid)["status"] == "failed"
    assert len([x for x in tg if "Ilovaga yetkazib bo'lmadi" in x]) == 1, "Telegram faqat bir marta"


@test
def telegram_fallback_can_be_disabled():
    db, c, push, tg = mk()
    add_dev(c, fcm="T")
    push.script["T"] = [PushResult(False, retryable=True, error="x")]
    db.set_setting("tg_fallback", "0")
    c.store.add_notification("X", NOW_UTC)
    c.dispatcher.tick(NOW_UTC)
    assert tg == []


@test
def no_device_uses_telegram_directly():
    _, c, push, tg = mk()
    nid = c.store.add_notification("Suv ich", NOW_UTC, "stakan")
    assert c.dispatcher.tick(NOW_UTC)["sent_tg"] == 1
    assert tg == ["🔔 Suv ich\nstakan"] and push.sent == []
    assert c.store.get_notification(nid)["status"] == "sent"


@test
def missed_reminder_is_labelled():
    _, c, _, tg = mk()
    c.store.add_notification("Dori", NOW_UTC - timedelta(minutes=30))
    c.dispatcher.tick(NOW_UTC)
    assert "o'tkazib yuborilgan" in tg[0]


@test
def very_old_reminder_expires_silently():
    _, c, push, tg = mk()
    add_dev(c)
    nid = c.store.add_notification("Eski", NOW_UTC - timedelta(days=3))
    assert c.dispatcher.tick(NOW_UTC)["expired"] == 1
    assert push.sent == [] and tg == [] and c.store.get_notification(nid)["status"] == "expired"


@test
def pull_only_device_gets_pending_until_ack():
    _, c, _, _ = mk(push=NullPush())
    did, token = add_dev(c, fcm=None)
    nid = c.store.add_notification("Pull", NOW_UTC)
    assert c.dispatcher.tick(NOW_UTC)["sent"] == 1
    app = create_app(_cfg(), c.store.db, None, c)
    cl = app.test_client()
    h = {"Authorization": f"Bearer {token}"}
    items = cl.get("/api/v1/pending", headers=h).get_json()["items"]
    assert [i["id"] for i in items] == [nid]
    assert cl.post("/api/v1/ack", json={"id": nid}, headers=h).get_json()["ok"]
    assert cl.get("/api/v1/pending", headers=h).get_json()["items"] == []


@test
def recurring_reminder_spawns_one_next_copy():
    db, c, _, _ = mk()
    add_dev(c)
    due = datetime(2026, 11, 4, 2, 0, tzinfo=UTC)          # 07:00 Toshkent
    c.store.add_notification("Suv", due, repeat="daily")
    c.dispatcher.tick(due + timedelta(seconds=5))
    c.dispatcher.tick(due + timedelta(seconds=40))
    rows = db.query("SELECT due_at,status FROM notifications ORDER BY id")
    assert [r["status"] for r in rows] == ["sent", "scheduled"]
    assert rows[1]["due_at"] == "2026-11-05T02:00:00Z"


@test
def recurring_after_long_downtime_skips_to_future():
    db, c, _, _ = mk()
    add_dev(c)
    due = datetime(2026, 11, 1, 2, 0, tzinfo=UTC)
    c.store.add_notification("Suv", due, repeat="daily")
    c.dispatcher.tick(datetime(2026, 11, 4, 3, 0, tzinfo=UTC))   # 3 kun o'tgan: eskirgan
    nxt = db.query("SELECT due_at FROM notifications WHERE status='scheduled'")
    assert len(nxt) == 1 and nxt[0]["due_at"] == "2026-11-05T02:00:00Z"


@test
def dedupe_key_prevents_duplicates():
    _, c, _, _ = mk()
    a = c.store.add_notification("A", NOW_UTC, dedupe_key="k1")
    b = c.store.add_notification("A", NOW_UTC, dedupe_key="k1")
    assert a and b is None


# ============ budilniklar ============
def alarm_at(c, hh, mm, repeat="", label="Bomdod", now_local=None):
    now_local = now_local or datetime(2026, 11, 4, 3, 0, tzinfo=TZ)
    first = c.store._first_fire(hh, mm, repeat, now_local)
    return c.store.add_alarm(hh, mm, repeat, label, first)


@test
def alarm_local_device_skips_push_but_other_gets_backup():
    db, c, push, tg = mk()
    local, _ = add_dev(c, "Asosiy", "L", caps={"exact_alarm": True})
    nolocal, _ = add_dev(c, "Eski", "N", caps={"exact_alarm": False})
    alarm_at(c, 5, 0)                                    # 05:00 Toshkent = 00:00Z
    fire = datetime(2026, 11, 4, 0, 0, tzinfo=UTC)
    assert c.dispatcher.tick(fire - timedelta(minutes=1))["alarms"] == 0
    st = c.dispatcher.tick(fire + timedelta(seconds=3))
    assert st["alarms"] == 1 and st["sent"] == 1
    assert [p[0] for p in push.sent] == ["N"] and push.sent[0][1]["kind"] == "alarm" and push.sent[0][2] is True
    assert tg == []


@test
def alarm_all_local_is_silent():
    db, c, push, tg = mk()
    add_dev(c, "A", "L", caps={"exact_alarm": True})
    alarm_at(c, 5, 0)
    st = c.dispatcher.tick(datetime(2026, 11, 4, 0, 0, 5, tzinfo=UTC))
    assert st["alarms"] == 1 and st["skipped"] == 1 and push.sent == [] and tg == []


@test
def alarm_once_disables_and_repeat_advances():
    db, c, _, _ = mk()
    add_dev(c)
    once = alarm_at(c, 5, 0)
    rep = alarm_at(c, 5, 0, "daily", "Har kuni")
    fire = datetime(2026, 11, 4, 0, 0, 5, tzinfo=UTC)
    c.dispatcher.tick(fire)
    assert c.store.get_alarm(once)["enabled"] == 0
    a = c.store.get_alarm(rep)
    assert a["enabled"] == 1 and a["next_fire"] == "2026-11-05T00:00:00Z"
    assert c.dispatcher.tick(fire + timedelta(seconds=30))["alarms"] == 0   # ikki marta chaqirilmaydi


@test
def alarm_missed_beyond_grace_is_not_rung():
    db, c, push, tg = mk()
    add_dev(c, caps={"exact_alarm": False})
    aid = alarm_at(c, 5, 0, "daily")
    late = datetime(2026, 11, 4, 3, 0, tzinfo=UTC)       # 3 soat keyin server uyg'ondi
    assert c.dispatcher.tick(late)["alarms"] == 0 and push.sent == []
    assert c.store.get_alarm(aid)["next_fire"] == "2026-11-05T00:00:00Z"


@test
def alarm_version_bumps_on_every_change():
    _, c, _, _ = mk()
    v0 = c.store.alarms_version()
    a = alarm_at(c, 6, 0)
    c.store.set_alarm_enabled(a, False)
    c.store.set_alarm_enabled(a, True, datetime(2026, 11, 4, 3, 0, tzinfo=TZ))
    c.store.delete_alarm(a)
    assert c.store.alarms_version() == v0 + 4


@test
def sync_includes_reminders_and_version_tracks_content():
    _, c, _, _ = mk()
    did, token = add_dev(c)
    h = {"Authorization": f"Bearer {token}"}
    cl = client(c)
    v0 = cl.get("/api/v1/sync", headers=h).get_json()["version"]
    assert cl.get("/api/v1/sync", headers=h).get_json()["version"] == v0        # barqaror
    now = datetime.now(UTC)
    nid = c.store.add_notification("Dentist", now + timedelta(hours=3), "tafsilot", repeat="")
    far = c.store.add_notification("Uzoq", now + timedelta(days=30))
    c.store.add_notification("Ichki", now + timedelta(hours=1), kind="info")      # reminder emas
    j = cl.get("/api/v1/sync", headers=h).get_json()
    assert [r["title"] for r in j["reminders"]] == ["Dentist"], "faqat 14 kun ichidagi eslatmalar"
    assert j["reminders"][0]["id"] == nid and j["reminders"][0]["due"].endswith("Z") and j["version"] != v0
    v1 = j["version"]
    c.store.cancel(nid)
    assert cl.get("/api/v1/sync", headers=h).get_json()["version"] == v0


# ============ eslatib turish (nag) ============
@test
def high_priority_nag_until_ack():
    _, c, push, tg = mk()
    add_dev(c, fcm="T")
    nid = c.store.add_notification("Muhim", NOW_UTC, kind="info", priority="high")
    c.dispatcher.tick(NOW_UTC)
    assert len(push.sent) == 1
    assert c.dispatcher.tick(NOW_UTC + timedelta(minutes=4))["nag"] == 0
    assert c.dispatcher.tick(NOW_UTC + timedelta(minutes=6))["nag"] == 1
    assert push.sent[-1][1]["nag"] == "1" and any("Tasdiqlanmadi (1/3)" in t for t in tg)
    c.store.ack(nid)
    assert c.dispatcher.tick(NOW_UTC + timedelta(minutes=30))["nag"] == 0


@test
def nag_stops_after_max_and_normal_never_nags():
    _, c, push, _ = mk()
    add_dev(c, fcm="T")
    c.store.add_notification("Muhim", NOW_UTC, priority="high")
    c.store.add_notification("Oddiy", NOW_UTC)
    c.dispatcher.tick(NOW_UTC)
    total = 0
    for i in range(1, 8):
        total += c.dispatcher.tick(NOW_UTC + timedelta(minutes=6 * i))["nag"]
    assert total == c.dispatcher.nag_max


@test
def snooze_creates_new_notification_and_acks_old():
    _, c, _, _ = mk(push=NullPush())
    did, token = add_dev(c, fcm=None)
    nid = c.store.add_notification("Uxla", NOW_UTC)
    c.dispatcher.tick(NOW_UTC)
    cl = create_app(_cfg(), c.store.db, None, c).test_client()
    h = {"Authorization": f"Bearer {token}"}
    r = cl.post("/api/v1/ack", json={"id": nid, "action": "snooze", "minutes": 10}, headers=h).get_json()
    assert r["ok"] and r["snoozed_id"]
    assert c.store.get_notification(nid)["status"] == "acked"
    assert c.store.get_notification(r["snoozed_id"])["status"] == "scheduled"


@test
def concurrent_tick_is_skipped():
    _, c, _, _ = mk()
    c.dispatcher._lock.acquire()
    try:
        assert c.dispatcher.tick(NOW_UTC) == {"skipped": 1}
    finally:
        c.dispatcher._lock.release()


# ============ HTTP API ============
@test
def api_register_flow_and_limiter():
    _, c, _, _ = mk()
    cl = client(c)
    code = c.store.create_pair_code()
    r = cl.post("/api/v1/register", json={"code": code, "name": "Redmi", "fcm_token": "F", "caps": {"notifications": True, "hack": 1}})
    j = r.get_json()
    assert r.status_code == 201 and j["token"] and j["tz"] == "Asia/Tashkent"
    assert c.store.caps(j["device_id"]) == {"notifications": True}          # noma'lum kalit olib tashlanadi
    assert cl.post("/api/v1/register", json={"code": code}).status_code == 403
    cl2 = client(c)
    good = c.store.create_pair_code()
    for _ in range(8):
        assert cl2.post("/api/v1/register", json={"code": "999999"}).status_code == 403
    assert cl2.post("/api/v1/register", json={"code": good}).status_code == 429   # to'g'ri kod ham bloklanadi


@test
def api_requires_valid_token():
    _, c, _, _ = mk()
    cl = client(c)
    for path, method in (("/api/v1/sync", "get"), ("/api/v1/pending", "get"), ("/api/v1/heartbeat", "post"),
                         ("/api/v1/ack", "post"), ("/api/v1/device", "post")):
        for h in ({}, {"Authorization": "Bearer yoq"}, {"Authorization": "Basic abc"}):
            assert getattr(cl, method)(path, headers=h).status_code == 401, path


@test
def api_sync_device_update_and_removed_token():
    _, c, _, _ = mk()
    did, token = add_dev(c, fcm="A")
    h = {"Authorization": f"Bearer {token}"}
    cl = client(c)
    alarm_at(c, 6, 30, "weekdays", "Ish")
    s = cl.get("/api/v1/sync", headers=h).get_json()
    assert s["version"] == c.store.sync_snapshot(datetime.now(UTC))["version"]
    assert s["alarms"][0]["hour"] == 6 and s["alarms"][0]["repeat"] == "weekdays" and s["reminders"] == []
    assert cl.post("/api/v1/device", json={"fcm_token": "B", "caps": {"exact_alarm": True}}, headers=h).get_json()["ok"]
    assert c.store.get_device(did)["fcm_token"] == "B" and c.store.caps(did)["exact_alarm"] is True
    c.store.remove_device(did)
    assert cl.get("/api/v1/sync", headers=h).status_code == 401


@test
def api_ack_validation():
    _, c, _, _ = mk()
    _, token = add_dev(c)
    h = {"Authorization": f"Bearer {token}"}
    cl = client(c)
    assert cl.post("/api/v1/ack", json={"id": "abc"}, headers=h).status_code == 400
    assert cl.post("/api/v1/ack", json={"id": 999}, headers=h).status_code == 404


@test
def tick_endpoint_runs_dispatcher():
    db, c, _, tg = mk()
    cl = client(c)
    c.store.add_notification("Tick", datetime.now(UTC) - timedelta(seconds=5))
    assert cl.get("/tick").status_code == 403
    r = cl.get("/tick?key=s3").get_json()
    assert r["ok"] and r["stats"]["sent_tg"] == 1 and tg and db.get_setting("last_tick")
    h = cl.get("/health").get_json()
    assert h["devices"] == 0 and h["fcm"] is True


# ============ FCM ============
class Resp:
    def __init__(self, status=200, body=None):
        self.status_code, self._b = status, body

    def json(self):
        if self._b is None:
            raise ValueError
        return self._b


class Sess:
    def __init__(self, resp):
        self.resp, self.calls = resp, []

    def post(self, url, json=None, headers=None, timeout=None):
        self.calls.append((url, json, headers))
        if isinstance(self.resp, Exception):
            raise self.resp
        return self.resp


@test
def fcm_payload_and_results():
    s = Sess(Resp(200, {"name": "x"}))
    f = FCMPush("proj-1", lambda: "ACCESS", s)  # type: ignore[arg-type]
    r = f.send("TOK", {"id": 5, "kind": "alarm"}, high=True)
    url, body, headers = s.calls[0]
    assert r.ok and url.endswith("/projects/proj-1/messages:send") and headers["Authorization"] == "Bearer ACCESS"
    m = body["message"]
    assert m["token"] == "TOK" and m["data"] == {"id": "5", "kind": "alarm"} and m["android"]["priority"] == "HIGH"
    assert "notification" not in m, "faqat data xabari bo'lishi kerak"


@test
def fcm_error_classification():
    def run(resp, provider=lambda: "A"):
        return FCMPush("p", provider, Sess(resp)).send("T", {})  # type: ignore[arg-type]
    r = run(Resp(404, {"error": {"status": "NOT_FOUND", "details": [{"errorCode": "UNREGISTERED"}]}}))
    assert r.invalid_token and not r.retryable
    r = run(Resp(400, {"error": {"status": "INVALID_ARGUMENT", "message": "The registration token is not valid"}}))
    assert r.invalid_token
    r = run(Resp(400, {"error": {"status": "INVALID_ARGUMENT", "message": "Invalid JSON payload"}}))
    assert not r.invalid_token
    r = run(Resp(401, {"error": {"status": "UNAUTHENTICATED"}}))
    assert not r.ok and not r.retryable and "401" in r.error
    assert run(Resp(503, {"error": {"status": "UNAVAILABLE"}})).retryable
    assert run(requests.Timeout()).retryable
    def boom():
        raise RuntimeError("auth")
    r = run(Resp(200, {}), boom)
    assert not r.ok and r.retryable and "auth" in r.error


@test
def fcm_from_env_safe_fallbacks():
    assert isinstance(FCMPush.from_env({}), NullPush)
    assert isinstance(FCMPush.from_env({"FCM_SERVICE_ACCOUNT_JSON": "{buzuq"}), NullPush)
    assert isinstance(FCMPush.from_env({"FCM_SERVICE_ACCOUNT_JSON": '{"a":1}'}), NullPush)   # project_id yo'q
    assert NullPush().send("t", {}).ok is False and NullPush().configured is False


# ============ bot buyruqlari ============
class FakeAPI:
    def __init__(self):
        self.sent: list[str] = []

    def send_message(self, chat_id, text, **kw):
        self.sent.append(text)
        return []

    def send_chat_action(self, *a, **k):
        pass


def bot_env(owner=111):
    db, c, push, tg = mk()
    tmp = Path(tempfile.mkdtemp())
    cfg = Config("123456789:" + "A" * 35, owner, "1", "", "Asia/Tashkent", tmp / "b.db", 0, "", "INFO", tmp)
    api = FakeAPI()
    c.set_telegram(lambda t: api.sent.append(t))
    return Bot(cfg, db, api, None, c), api, c, push  # type: ignore[arg-type]


def say(bot, text, mid=[0], user=111):
    mid[0] += 1
    bot.handle_update({"update_id": mid[0], "message": {"message_id": mid[0], "chat": {"id": user, "type": "private"},
                                                         "from": {"id": user}, "text": text}})


@test
def bot_remind_and_cancel():
    bot, api, c, _ = bot_env()
    say(bot, "/remind ertaga 9:00 Dentist")
    assert "Eslatma #1" in api.sent[-1] and "Dentist" in api.sent[-1]
    n = c.store.get_notification(1)
    assert n["title"] == "Dentist"
    local = datetime.strptime(n["due_at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC).astimezone(TZ)
    assert local.hour == 9 and local.minute == 0
    say(bot, "/reminders")
    assert "#1" in api.sent[-1] and "Dentist" in api.sent[-1]
    say(bot, "/cancel 1")
    assert "Bekor" in api.sent[-1] and c.store.get_notification(1)["status"] == "cancelled"
    say(bot, "/cancel 1")
    assert "topilmadi" in api.sent[-1]


@test
def bot_remind_errors_are_helpful():
    bot, api, c, _ = bot_env()
    say(bot, "/remind salom")
    assert "Misollar" in api.sent[-1]
    say(bot, "/remind 18:00")
    assert "Nima haqida" in api.sent[-1]
    assert c.store.upcoming() == []


@test
def bot_cancel_recurring_cancels_future_copies():
    bot, api, c, _ = bot_env()
    say(bot, "/remind har kuni 07:00 Suv ich")
    nid = int(api.sent[-1].split("#")[1].split(":")[0])
    c.store.add_notification("Suv ich", datetime.now(UTC) + timedelta(days=3), repeat="daily")
    say(bot, f"/cancel {nid}")
    left = c.store.db.query("SELECT COUNT(*) n FROM notifications WHERE status='scheduled'")[0]["n"]
    assert left == 0


@test
def bot_alarm_lifecycle():
    bot, api, c, push = bot_env()
    did, _ = add_dev(c, fcm="T1")
    say(bot, "/alarm ish kunlari 06:30 Uyg'on")
    assert "Budilnik #1" in api.sent[-1] and "ish kunlari" in api.sent[-1]
    assert push.sent and push.sent[-1][1]["kind"] == "sync"
    say(bot, "/alarms")
    assert "06:30" in api.sent[-1] and "🟢" in api.sent[-1]
    say(bot, "/alarm off 1")
    assert c.store.get_alarm(1)["enabled"] == 0
    say(bot, "/alarm on 1")
    assert c.store.get_alarm(1)["enabled"] == 1 and c.store.get_alarm(1)["next_fire"]
    say(bot, "/alarm del 1")
    assert c.store.get_alarm(1) is None
    say(bot, "/alarm del 99")
    assert "yo'q" in api.sent[-1]


@test
def bot_pair_devices_unpair():
    bot, api, c, _ = bot_env()
    say(bot, "/devices")
    assert "Ulangan qurilma yo'q" in api.sent[-1]
    say(bot, "/pair")
    code = [w for w in api.sent[-1].split() if w.isdigit() and len(w) == 6][0]
    assert c.store.consume_pair_code(code) and "https://f.test" in api.sent[-1]
    did, _ = add_dev(c, "Redmi", "T", caps={"notifications": True})
    say(bot, "/devices")
    out = api.sent[-1]
    assert "Redmi" in out and "ruxsat yo'q" in out and "aniq budilnik" in out and "bildirishnoma" not in out.split("ruxsat yo'q")[1]
    say(bot, f"/unpair {did}")
    assert "o'chirildi" in api.sent[-1] and c.store.list_devices() == []


@test
def bot_testpush_reports_delivery():
    bot, api, c, push = bot_env()
    say(bot, "/testpush")
    assert "Holat: sent" in api.sent[-1] and "Telegram" in api.sent[-1]
    did, _ = add_dev(c, "Redmi", "T")
    push.script["T"] = [PushResult(False, retryable=True, error="FCM 503")]
    say(bot, "/testpush")
    assert "FCM 503" in api.sent[-1] and "failed" in api.sent[-1]


@test
def bot_fallback_toggle_and_status():
    bot, api, c, _ = bot_env()
    say(bot, "/fallback off")
    assert c.dispatcher.tg_fallback() is False
    say(bot, "/fallback")
    assert "off" in api.sent[-1]
    say(bot, "/status")
    assert "Bildirishnoma: 0 qurilma, FCM tayyor" in api.sent[-1]


@test
def bot_stranger_cannot_pair():
    bot, api, c, _ = bot_env()
    say(bot, "/pair", user=999)
    assert api.sent == []
    assert c.store.db.query("SELECT COUNT(*) n FROM pair_codes")[0]["n"] == 0


@test
def sync_signal_pushed_after_remind_and_cancel():
    bot, api, c, push = bot_env()
    add_dev(c, fcm="T1")
    say(bot, "/remind ertaga 9:00 Dentist")
    assert push.sent and push.sent[-1][1]["kind"] == "sync" and len(push.sent[-1][1]["version"]) == 12
    n = len(push.sent)
    say(bot, "/cancel 1")
    assert len(push.sent) == n + 1


if __name__ == "__main__":
    print()
    print(f"Natija: {len(PASSED)} ta o'tdi, {len(FAILED)} ta yiqildi")
    for name, tb in FAILED:
        print(f"\n--- {name} ---\n{tb}")
    sys.exit(1 if FAILED else 0)
