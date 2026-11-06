"""1-bosqich oflayn sinovi. Internet va haqiqiy token KERAK EMAS.

    python tools/test_stage1.py
"""
from __future__ import annotations

import sys
import tempfile
import time
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from furqon.bot import Bot, extract_item  # noqa: E402
from furqon.config import Config  # noqa: E402
from furqon.db import MIGRATIONS, Database  # noqa: E402
from furqon.health import create_app  # noqa: E402
from furqon.logger import mask_secrets  # noqa: E402
from furqon.telegram_api import TelegramAPI, TelegramError, split_text  # noqa: E402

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


class FakeAPI:
    def __init__(self):
        self.sent: list[tuple[int, str]] = []

    def send_message(self, chat_id, text, **kw):
        self.sent.append((chat_id, text))
        return []


def make_cfg(tmp: Path, owner=111, pin="1234") -> Config:
    return Config(bot_token="123456789:" + "A" * 35, owner_id=owner, setup_pin=pin, groq_api_key="",
                  timezone="Asia/Tashkent", db_path=tmp / "t.db", port=0, tick_secret="s3", log_level="INFO",
                  root=tmp)


def msg(user, text=None, mid=1, **extra):
    m = {"message_id": mid, "chat": {"id": user, "type": "private"}, "from": {"id": user}}
    if text is not None:
        m["text"] = text
    m.update(extra)
    return {"update_id": mid, "message": m}


def fresh(owner=111, pin="1234"):
    tmp = Path(tempfile.mkdtemp())
    cfg = make_cfg(tmp, owner, pin)
    db = Database(cfg.db_path)
    api = FakeAPI()
    return cfg, db, api, Bot(cfg, db, api)  # type: ignore[arg-type]


# ---------------- sinovlar ----------------
@test
def db_migrations_and_version():
    _, db, _, _ = fresh()
    assert db.schema_version() == len(MIGRATIONS)
    db.migrate()  # ikkinchi marta xavfsiz
    assert db.schema_version() == len(MIGRATIONS)


@test
def db_settings_roundtrip():
    _, db, _, _ = fresh()
    assert db.get_setting("x") is None
    db.set_setting("x", "1")
    db.set_setting("x", "2")
    assert db.get_setting("x") == "2"


@test
def db_inbox_dedup_and_counts():
    _, db, _, _ = fresh()
    a = db.add_inbox(1, 10, "text", "salom")
    b = db.add_inbox(1, 10, "text", "salom")
    assert a is not None and b is None
    assert db.inbox_counts()["new"] == 1
    db.inbox_mark(a, "processed")
    assert db.inbox_counts() == {"new": 0, "processed": 1, "error": 0}


@test
def db_backup_is_valid():
    cfg, db, _, _ = fresh()
    db.add_inbox(1, 1, "text", "bor")
    dest = db.backup_to(cfg.db_path.parent / "bk" / "b.db")
    copy = Database(dest)
    assert copy.inbox_counts()["new"] == 1


@test
def config_problems_detected():
    tmp = Path(tempfile.mkdtemp())
    bad = Config("", None, "", "", "Asia/Tashkent", tmp / "a.db", 1, "", "INFO", tmp)
    assert len(bad.problems()) >= 2
    assert make_cfg(tmp).problems() == []


@test
def secrets_are_masked():
    s = mask_secrets("url bot123456789:" + "B" * 35 + "/getMe va gsk_" + "x" * 30)
    assert "BBBB" not in s and "xxxx" not in s


@test
def split_long_text():
    parts = split_text("a" * 5000)
    assert all(len(p) <= 4096 for p in parts) and "".join(parts) == "a" * 5000
    lines = "\n".join(["satr"] * 2000)
    assert all(len(p) <= 4096 for p in split_text(lines))


@test
def telegram_error_never_leaks_token():
    import requests

    class Boom(requests.Session):
        def post(self, *a, **k):
            raise requests.ConnectionError("https://api.telegram.org/bot123456789:SECRET/getMe")

    api = TelegramAPI("123456789:SECRET", session=Boom())
    try:
        api.get_me()
    except TelegramError as e:
        assert "SECRET" not in str(e)
    else:
        raise AssertionError("xato kutilgan edi")


@test
def stranger_gets_no_reply():
    _, db, api, bot = fresh(owner=111)
    bot.handle_update(msg(999, "/status"))
    bot.handle_update(msg(999, "salom", mid=2))
    assert api.sent == []
    assert any(e["kind"] == "unauthorized" for e in db.recent_events(5))
    assert db.inbox_counts()["new"] == 0


@test
def owner_commands_work():
    _, db, api, bot = fresh(owner=111)
    for i, c in enumerate(["/start", "/status", "/time", "/ping", "/inbox", "/nomalum"], start=1):
        bot.handle_update(msg(111, c, mid=i))
    assert len(api.sent) == 6
    assert "pong" in api.sent[3][1]
    assert "bosqich" in api.sent[1][1]


@test
def owner_text_and_files_go_to_inbox():
    _, db, api, bot = fresh(owner=111)
    bot.handle_update(msg(111, "abandon, bilmoq", mid=1))
    bot.handle_update(msg(111, None, mid=2, photo=[{"file_id": "S", "width": 10, "height": 10, "file_size": 5},
                                                   {"file_id": "L", "width": 90, "height": 90, "file_size": 50}],
                          caption="Listening natijam"))
    bot.handle_update(msg(111, None, mid=3, document={"file_id": "D", "file_name": "vocab.pdf",
                                                      "mime_type": "application/pdf", "file_size": 99}))
    bot.handle_update(msg(111, None, mid=4, voice={"file_id": "V", "duration": 7}))
    rows = {r["kind"]: r for r in db.query("SELECT * FROM inbox")}
    assert set(rows) == {"text", "photo", "document", "voice"}
    assert rows["photo"]["file_id"] == "L" and rows["photo"]["text"] == "Listening natijam"
    assert rows["document"]["file_name"] == "vocab.pdf"
    # takroriy xabar ikki marta saqlanmaydi
    bot.handle_update(msg(111, "abandon, bilmoq", mid=1))
    assert db.inbox_counts()["new"] == 4


@test
def claim_flow():
    cfg, db, api, bot = fresh(owner=None, pin="777")
    bot.handle_update(msg(5, "/claim xato"))
    assert bot.owner_id is None
    bot.handle_update(msg(5, "/claim 777", mid=2))
    assert bot.owner_id == 5
    bot.handle_update(msg(6, "/claim 777", mid=3))  # ikkinchi odam ega bo'la olmaydi
    assert bot.owner_id == 5


@test
def extract_item_forwarded_flag():
    it = extract_item({"text": "hi", "forward_date": 1})
    assert it["kind"] == "text" and it["meta"].get("forwarded")


@test
def health_and_tick_endpoints():
    cfg, db, _, _ = fresh()
    c = create_app(cfg, db).test_client()
    r = c.get("/health")
    assert r.status_code == 200 and r.get_json()["ok"] is True
    assert c.get("/tick").status_code == 403
    assert c.get("/tick?key=xato").status_code == 403
    ok = c.get("/tick?key=s3")
    assert ok.status_code == 200 and db.get_setting("last_tick")


@test
def many_inserts_fast():
    _, db, _, _ = fresh()
    t = time.time()
    for i in range(500):
        db.add_inbox(1, i, "text", f"m{i}")
    assert time.time() - t < 5
    assert db.inbox_counts()["new"] == 500


if __name__ == "__main__":
    print()
    print(f"Natija: {len(PASSED)} ta o'tdi, {len(FAILED)} ta yiqildi")
    for name, tb in FAILED:
        print(f"\n--- {name} ---\n{tb}")
    sys.exit(1 if FAILED else 0)
