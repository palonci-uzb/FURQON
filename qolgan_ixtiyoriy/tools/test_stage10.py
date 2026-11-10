"""10-bosqich oflayn sinovi: zaxira, tiklash, GitHub, xavfsizlik, so'rov limiti. Internet KERAK EMAS."""
from __future__ import annotations

import base64
import gzip
import sqlite3
import sys
import tempfile
import traceback
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from furqon.bot import Bot  # noqa: E402
from furqon.config import Config  # noqa: E402
from furqon.db import Database  # noqa: E402
from furqon.health import create_app  # noqa: E402
from furqon.secure import BackupCenter, BackupError, GithubStore, RateLimiter  # noqa: E402
from furqon.secure import audit  # noqa: E402

TZ = ZoneInfo("Asia/Tashkent")
PASSED, FAILED = [], []


def test(fn):
    try:
        fn()
        PASSED.append(fn.__name__)
        print(f"  OK     {fn.__name__}")
    except Exception:  # noqa: BLE001
        FAILED.append((fn.__name__, traceback.format_exc()))
        print(f"  XATO   {fn.__name__}")
    return fn


def mkcfg(tmp: Path, **kw):
    return Config("123456789:" + "A" * 35, 111, "1", "", "Asia/Tashkent", tmp / "f.db", 0, kw.get("tick", ""), "INFO", tmp,
                  kw.get("url", ""))


def mk(**kw):
    tmp = Path(tempfile.mkdtemp())
    cfg = mkcfg(tmp, **kw)
    db = Database(cfg.db_path)
    return tmp, cfg, db


class FakeGH:
    """GitHub API soxtasi."""
    def __init__(self, private=True):
        self.private, self.files, self.calls = private, {}, []

    def request(self, method, url, headers=None, timeout=None, json=None, **kw):
        self.calls.append((method, url))
        R = SimpleNamespace

        def resp(code, body=None, content=b""):
            return R(status_code=code, json=lambda: body or {}, content=content)
        if url.endswith("/repos/o/r"):
            return resp(200, {"private": self.private})
        if "/contents/" in url:
            path = url.split("/contents/")[1]
            if method == "GET":
                if path not in self.files:
                    return resp(404)
                if "raw" in (headers or {}).get("Accept", ""):
                    return resp(200, content=self.files[path][0])
                return resp(200, {"sha": self.files[path][1]})
            if method == "PUT":
                old = self.files.get(path)
                if old and json.get("sha") != old[1]:
                    return resp(409)
                self.files[path] = (base64.b64decode(json["content"]), f"sha{len(self.calls)}")
                return resp(201 if not old else 200)
        return resp(404)


def gh(fake):
    return GithubStore("tok", "o/r", session=fake)


class FakeAPI:
    def __init__(self):
        self.sent, self.docs, self.files = [], [], {}

    def send_message(self, chat_id, text, **kw):
        self.sent.append(text)
        return {"message_id": 1}

    def send_document(self, chat_id, name, data, caption=""):
        self.docs.append((name, data, caption))
        return {}

    def download_file(self, fid, max_bytes=0):
        return self.files[fid]

    def __getattr__(self, n):
        return lambda *a, **k: {}


def say(bot, text=None, doc=None, caption=None, mid=[500]):
    mid[0] += 1
    m = {"message_id": mid[0], "chat": {"id": 111, "type": "private"}, "from": {"id": 111}}
    if text is not None:
        m["text"] = text
    if doc:
        m["document"] = {"file_id": doc, "file_name": "b.db.gz"}
        m["caption"] = caption or ""
    bot.handle_update({"update_id": mid[0], "message": m})


@test
def backup_make_is_gzip_valid_sqlite_and_prunes():
    tmp, cfg, db = mk()
    db.set_setting("k", "v")
    b = BackupCenter(db, cfg, TZ, keep=3)
    names = set()
    for i in range(6):
        p = b.make()
        names.add(p.name)
        # nomlar sekundda bir xil bo'lmasligi uchun fayl nomini qo'lda o'zgartiramiz
        q = p.with_name(f"furqon_2026010{i}_000000.db.gz")
        p.rename(q)
        b.prune()
    assert len(b.list()) == 3
    data = gzip.decompress(b.list()[0].read_bytes())
    assert data[:15] == b"SQLite format 3"


@test
def due_runs_once_per_day_after_0330():
    tmp, cfg, db = mk()
    sent = []
    b = BackupCenter(db, cfg, TZ, send_doc=lambda n, d, c: sent.append(n))
    d = datetime(2026, 11, 9, 3, 0, tzinfo=TZ)
    assert not b.due(d) and b.tick(d) == "kutmoqda"
    d = datetime(2026, 11, 9, 3, 31, tzinfo=TZ)
    assert b.due(d)
    r = b.tick(d)
    assert "Telegram ✓" in r and len(sent) == 1
    assert not b.due(d + timedelta(hours=5)) and b.tick(d + timedelta(hours=5)) == "kutmoqda"
    assert b.due(d + timedelta(days=1))


@test
def restore_roundtrip_with_safety_copy():
    tmp, cfg, db = mk()
    db.set_setting("name", "eski")
    b = BackupCenter(db, cfg, TZ)
    gz = b.make()
    db.set_setting("name", "yangi")
    db.set_setting("extra", "1")
    safety = b.restore(gz.read_bytes())
    assert db.get_setting("name") == "eski" and db.get_setting("extra") is None
    assert safety.startswith("pre_restore") and (b.dir / safety).exists()
    # xavfsizlik nusxasidan qaytish ham mumkin
    b.restore((b.dir / safety).read_bytes())
    assert db.get_setting("name") == "yangi"


@test
def restore_rejects_garbage():
    tmp, cfg, db = mk()
    b = BackupCenter(db, cfg, TZ)
    for bad in [b"hello", b"", gzip.compress(b"not sqlite"), b"\x1f\x8b broken"]:
        try:
            b.restore(bad)
        except BackupError:
            continue
        raise AssertionError(bad)
    other = Path(tempfile.mkdtemp()) / "o.db"
    c = sqlite3.connect(other)
    c.execute("CREATE TABLE x(a)")
    c.commit()
    c.close()
    try:
        b.restore(other.read_bytes())
        raise AssertionError("begona baza")
    except BackupError as e:
        assert "FURQON" in str(e)
    assert db.ping()


@test
def restore_rejects_newer_schema():
    tmp, cfg, db = mk()
    b = BackupCenter(db, cfg, TZ)
    gz = b.make()
    raw = Path(tempfile.mkdtemp()) / "n.db"
    raw.write_bytes(gzip.decompress(gz.read_bytes()))
    c = sqlite3.connect(raw)
    c.execute("PRAGMA user_version=999")
    c.commit()
    c.close()
    try:
        b.restore(raw.read_bytes())
        raise AssertionError
    except BackupError as e:
        assert "yangiroq" in str(e)


@test
def github_refuses_public_repo_and_roundtrips_private():
    f = FakeGH(private=False)
    try:
        gh(f).put(b"x", "m")
        raise AssertionError
    except Exception as e:  # noqa: BLE001
        assert "OCHIQ" in str(e)
    assert not any(m == "PUT" for m, _ in f.calls)
    f = FakeGH()
    g = gh(f)
    assert g.get() is None
    g.put(b"v1", "a")
    g.put(b"v2", "b")                    # mavjud fayl: sha bilan yangilanadi
    assert g.get() == b"v2"


@test
def github_from_env():
    assert GithubStore.from_env({}) is None
    assert GithubStore.from_env({"GITHUB_BACKUP_TOKEN": "t", "GITHUB_BACKUP_REPO": "bad"}) is None
    assert GithubStore.from_env({"GITHUB_BACKUP_TOKEN": "t", "GITHUB_BACKUP_REPO": "o/r"}).repo == "o/r"


@test
def github_auto_restore_only_when_fresh():
    tmp, cfg, db = mk()
    db.set_setting("owner_id", "111")
    db.log_event("start", "x")
    f = FakeGH()
    b = BackupCenter(db, cfg, TZ, github=gh(f))
    b.run_and_ship()
    assert "GitHub ✓" in b.run_and_ship()
    # yangi (bo'sh) server
    tmp2, cfg2, db2 = mk()
    assert db2.is_fresh()
    b2 = BackupCenter(db2, cfg2, TZ, github=gh(f))
    assert "tiklandi" in b2.github_restore_if_fresh()
    assert db2.get_setting("owner_id") == "111"
    # endi bo'sh emas: qayta ustiga yozmaydi
    db2.set_setting("owner_id", "222")
    assert b2.github_restore_if_fresh() == "" and db2.get_setting("owner_id") == "222"


@test
def ratelimiter_token_bucket():
    t = [0.0]
    r = RateLimiter(60, 3, clock=lambda: t[0])
    assert [r.allow("a")[0] for _ in range(4)] == [True, True, True, False]
    assert r.allow("b")[0]
    ok, wait = r.allow("a")
    assert not ok and 1 <= wait <= 2
    t[0] += 2
    assert r.allow("a")[0]


@test
def http_limits_headers_and_size():
    tmp, cfg, db = mk()
    app = create_app(cfg, db, None, None)
    c = app.test_client()
    r = c.get("/health")
    assert r.headers["X-Content-Type-Options"] == "nosniff" and r.headers["X-Frame-Options"] == "DENY"
    lim = app.config["RATE_LIMITERS"]["general"]
    codes = [c.get("/api/v1/sync", headers={"X-Forwarded-For": "9.9.9.9"}).status_code for _ in range(int(lim.burst) + 5)]
    assert codes[0] in (401, 404) and codes[-1] == 429
    assert c.get("/api/v1/sync", headers={"X-Forwarded-For": "8.8.8.8"}).status_code != 429     # boshqa mijoz
    r = c.get("/api/v1/x", headers={"X-Forwarded-For": "7.7.7.7"})
    assert r.headers.get("Cache-Control") == "no-store"
    assert app.config["MAX_CONTENT_LENGTH"] == 12 * 1024 * 1024


@test
def audit_flags_problems_and_hides_secrets():
    tmp, cfg, db = mk(url="http://x.com")
    items = audit.run(cfg, db, env={"FURQON_BRIDGE_KEY": "short"})
    txt = audit.text(items)
    assert "HTTPS emas" in txt and "TICK_SECRET" in txt and "qisqa" in txt
    tmp, cfg, db = mk(url="https://x.onrender.com", tick="t" * 20)
    txt = audit.text(audit.run(cfg, db, env={"FURQON_BRIDGE_KEY": "k" * 40}))
    assert "Ochiq manzil HTTPS" in txt and "/tick himoyalangan" in txt
    assert "tttt" not in txt and "kkkk" not in txt


def mkbot(github=None):
    tmp, cfg, db = mk()
    api = FakeAPI()
    b = BackupCenter(db, cfg, TZ, github=github, send_doc=lambda n, d, c: api.send_document(111, n, d, c))
    bot = Bot(cfg, db, api, None, backup=b)
    return bot, api, db, b


@test
def commands_backup_restore_security():
    f = FakeGH()
    bot, api, db, b = mkbot(gh(f))
    db.set_setting("mood", "yaxshi")
    say(bot, "/backup")
    assert "Telegram ✓" in api.sent[-1] and "GitHub ✓" in api.sent[-1] and len(api.docs) == 1
    name, data, cap = api.docs[0]
    assert name.endswith(".db.gz") and "/restore" in cap
    say(bot, "/backups")
    assert name in api.sent[-1]
    db.set_setting("mood", "yomon")
    api.files["F1"] = data
    say(bot, doc="F1", caption="/restore")
    assert "Tiklandi" in api.sent[-1] and db.get_setting("mood") == "yaxshi"
    api.files["F2"] = b"junk"
    say(bot, doc="F2", caption="/restore")
    assert "Tiklanmadi" in api.sent[-1] and db.get_setting("mood") == "yaxshi"
    n = len(api.sent)
    say(bot, doc="F1", caption="oddiy fayl")                       # sarlavhasiz fayl tiklamaydi
    assert db.get_setting("mood") == "yaxshi"
    say(bot, "/security")
    assert "🔒 Xavfsizlik" in api.sent[-1] and "GitHub zaxirasi yoqilgan" in api.sent[-1]
    for t in api.sent:
        assert "A" * 20 not in t                                    # bot tokeni sizmaydi


@test
def strangers_cannot_backup_or_restore():
    bot, api, db, b = mkbot()
    db.set_setting("mood", "yaxshi")
    api.files["F"] = b.make().read_bytes()
    bot.handle_update({"update_id": 1, "message": {"message_id": 1, "chat": {"id": 5, "type": "private"}, "from": {"id": 5},
                                                   "text": "/backup"}})
    bot.handle_update({"update_id": 2, "message": {"message_id": 2, "chat": {"id": 5, "type": "private"}, "from": {"id": 5},
                                                   "document": {"file_id": "F"}, "caption": "/restore"}})
    assert not api.docs and not api.sent


def main() -> int:
    print(f"\nNatija: {len(PASSED)} ta o'tdi, {len(FAILED)} ta yiqildi")
    for n, tb in FAILED:
        print(f"\n--- {n}\n{tb}")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
