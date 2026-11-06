"""2-bosqich oflayn sinovi (AI Router). Internet va haqiqiy kalit KERAK EMAS.

    python tools/test_stage2.py
"""
from __future__ import annotations

import sys
import tempfile
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import requests  # noqa: E402

from furqon.ai import AIRouter, AllProvidersFailed, Provider, load_providers  # noqa: E402
from furqon.ai.providers import Settings  # noqa: E402
from furqon.bot import Bot  # noqa: E402
from furqon.config import Config  # noqa: E402
from furqon.db import MIGRATIONS, Database  # noqa: E402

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


# ---------------- soxta tarmoq ----------------
class Resp:
    def __init__(self, status=200, body=None, headers=None, text=""):
        self.status_code = status
        self._body = body
        self.headers = headers or {}
        self.text = text

    def json(self):
        if self._body is None:
            raise ValueError("json yo'q")
        return self._body


def ok(text="salom", tin=5, tout=7):
    return Resp(200, {"choices": [{"message": {"content": text}}], "usage": {"prompt_tokens": tin, "completion_tokens": tout}})


def err(status, msg="xato", headers=None):
    return Resp(status, {"error": {"message": msg}}, headers)


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t

    def advance(self, s):
        self.t += s


class FakeSession:
    """script: {'groq': [Resp|Exception, ...]}  Ro'yxat tugasa oxirgisi takrorlanadi."""

    def __init__(self, script, clock=None, latency=0.1):
        self.script = script
        self.calls: list[tuple[str, str, dict]] = []
        self.clock = clock
        self.latency = latency
        self.idx: dict[str, int] = {}

    def post(self, url, json=None, headers=None, timeout=None):
        host = next(h for h in self.script if f"//{h}." in url or f"//{h}/" in url)
        self.calls.append((host, json["model"], json))
        i = self.idx.get(host, 0)
        self.idx[host] = i + 1
        step = self.script[host][min(i, len(self.script[host]) - 1)]
        if self.clock:
            self.clock.advance(self.latency)
        if isinstance(step, Exception):
            raise step
        return step

    def hosts(self):
        return [c[0] for c in self.calls]


def prov(name, key="k", fast=True, smart=True, vision=False, timeout=20):
    m = {}
    if fast:
        m["fast"] = f"{name}-fast"
    if smart:
        m["smart"] = f"{name}-smart"
    if vision:
        m["vision"] = f"{name}-vision"
    return Provider(name=name, base_url=f"https://{name}.test/v1", key=key, models=m, timeout=timeout,
                    key_env=f"{name.upper()}_KEY")


def router(provs, script, strategy="priority", db=None, budget=45, attempts=8):
    clock = Clock()
    sess = FakeSession(script, clock)
    r = AIRouter(provs, Settings(strategy, budget, attempts), db=db, session=sess, clock=clock)  # type: ignore[arg-type]
    return r, sess, clock


MSG = [{"role": "user", "content": "salom"}]


# ---------------- providers.yaml ----------------
@test
def yaml_loading_and_keys():
    tmp = Path(tempfile.mkdtemp()) / "p.yaml"
    tmp.write_text("providers:\n  - name: a\n    base_url: https://a.test/v1/\n    key_env: A_KEY\n"
                   "    models: {fast: m1, smart: m2, bogus: x}\n  - name: b\n    base_url: https://b.test\n"
                   "    key_env: B_KEY\n    models: {fast: m3}\n", encoding="utf-8")
    ps, st = load_providers(tmp, {"A_KEY": " abc "})
    assert ps[0].has_key and ps[0].key == "abc" and ps[0].base_url == "https://a.test/v1"
    assert not ps[1].has_key
    assert "bogus" not in ps[0].models and st.strategy == "priority"


@test
def yaml_validation_errors():
    d = Path(tempfile.mkdtemp())
    (d / "dup.yaml").write_text("providers:\n  - {name: a, base_url: u, models: {fast: m}}\n"
                                "  - {name: a, base_url: u, models: {fast: m}}\n", encoding="utf-8")
    (d / "nomodels.yaml").write_text("providers:\n  - {name: a, base_url: u}\n", encoding="utf-8")
    (d / "strat.yaml").write_text("settings: {strategy: zzz}\nproviders: []\n", encoding="utf-8")
    for f in ("dup.yaml", "nomodels.yaml", "strat.yaml"):
        try:
            load_providers(d / f, {})
        except ValueError:
            continue
        raise AssertionError(f"{f}: ValueError kutilgan edi")


@test
def shipped_providers_yaml_is_valid():
    ps, _ = load_providers(Path(__file__).resolve().parent.parent / "providers.yaml", {})
    assert len(ps) >= 5 and all("smart" in p.models or "fast" in p.models for p in ps)


# ---------------- router ----------------
@test
def first_provider_success():
    r, s, _ = router([prov("a"), prov("b")], {"a": [ok("A javobi")], "b": [ok("B")]})
    res = r.chat(MSG)
    assert res.provider == "a" and res.text == "A javobi" and res.tokens_in == 5 and s.hosts() == ["a"]


@test
def rate_limit_falls_back_and_cools_down():
    r, s, _ = router([prov("a"), prov("b")], {"a": [err(429, "limit")], "b": [ok("B")]})
    res = r.chat(MSG)
    assert res.provider == "b" and res.attempts == ["a/a-smart: rate_limit"]
    s.calls.clear()
    r.chat(MSG)
    assert s.hosts() == ["b"], "cooldown'dagi provayder qayta chaqirilmasligi kerak"


@test
def retry_after_respected_and_expires():
    r, s, clock = router([prov("a"), prov("b")], {"a": [err(429, "x", {"Retry-After": "40"}), ok("A")], "b": [ok("B")]})
    r.chat(MSG)
    clock.advance(30)
    s.calls.clear()
    assert r.chat(MSG).provider == "b"
    clock.advance(15)  # 45s o'tdi, 40s dan ko'p
    s.calls.clear()
    assert r.chat(MSG).provider == "a"


@test
def server_errors_timeouts_network_all_fall_back():
    for bad in (err(500), err(503), requests.Timeout(), requests.ConnectionError("x"), Resp(200, {"nope": 1}),
                ok("   ")):
        r, s, _ = router([prov("a"), prov("b")], {"a": [bad], "b": [ok("B")]})
        assert r.chat(MSG).provider == "b", bad


@test
def bad_key_blocks_provider_for_long():
    r, s, clock = router([prov("a"), prov("b")], {"a": [err(401, "invalid key")], "b": [ok("B")]})
    r.chat(MSG)
    clock.advance(1800)
    s.calls.clear()
    r.chat(MSG)
    assert s.hosts() == ["b"]
    st = {x["name"]: x for x in r.status()}
    assert st["a"]["state"] == "kalit xato"
    clock.advance(2000)
    assert {x["name"]: x for x in r.status()}["a"]["state"] == "ok"


@test
def smart_degrades_to_fast_tier():
    r, s, _ = router([prov("a"), prov("b")],
                     {"a": [err(404), ok("A fast")], "b": [err(404), ok("B fast")]})
    res = r.chat(MSG, tier="smart")
    assert res.tier == "fast" and res.model.endswith("-fast")


@test
def fast_tier_never_uses_smart_model():
    r, s, _ = router([prov("a")], {"a": [ok("x")]})
    assert r.chat(MSG, tier="fast").model == "a-fast"


@test
def vision_only_uses_vision_models():
    r, s, _ = router([prov("a"), prov("b", vision=True)], {"a": [ok("A")], "b": [ok("rasm bor")]})
    res = r.chat(MSG, tier="vision")
    assert res.provider == "b" and res.model == "b-vision" and s.hosts() == ["b"]


@test
def all_fail_raises_with_attempts():
    r, s, _ = router([prov("a"), prov("b")], {"a": [err(500)], "b": [err(429)]})
    try:
        r.chat(MSG)
    except AllProvidersFailed as e:
        assert len(e.attempts) >= 2 and "a/" in str(e) and "b/" in str(e)
    else:
        raise AssertionError("xato kutilgan edi")


@test
def no_keys_raises_clear_error():
    r, _, _ = router([prov("a", key="")], {"a": [ok()]})
    try:
        r.chat(MSG)
    except AllProvidersFailed as e:
        assert "kalit" in str(e)
    else:
        raise AssertionError
    assert r.active_count() == 0 and r.status()[0]["state"] == "kalit yo'q"


@test
def all_cooling_still_tries_soonest_once():
    r, s, clock = router([prov("a"), prov("b")], {"a": [err(500), ok("A tirildi")], "b": [err(500)]})
    try:
        r.chat(MSG)
    except AllProvidersFailed:
        pass
    s.calls.clear()
    res = r.chat(MSG)  # hammasi cooldown'da, lekin eng yaqinini sinaydi
    assert res.provider == "a" and len(s.calls) == 1


@test
def round_robin_spreads_load():
    r, s, _ = router([prov("a"), prov("b"), prov("c")], {"a": [ok()], "b": [ok()], "c": [ok()]},
                     strategy="round_robin")
    for _ in range(3):
        r.chat(MSG)
    assert sorted(s.hosts()) == ["a", "b", "c"]


@test
def budget_and_max_attempts_limit_work():
    ps = [prov(n) for n in "abcdef"]
    script = {n: [err(500)] for n in "abcdef"}
    r, s, _ = router(ps, script, attempts=3)
    try:
        r.chat(MSG)
    except AllProvidersFailed:
        pass
    assert len(s.calls) == 3
    # vaqt byudjeti: har urinish 20s
    clock = Clock()
    sess = FakeSession(script, clock, latency=20)
    r2 = AIRouter(ps, Settings("priority", 45, 8), session=sess, clock=clock)  # type: ignore[arg-type]
    try:
        r2.chat(MSG)
    except AllProvidersFailed:
        pass
    assert len(sess.calls) <= 3


@test
def errors_never_leak_keys():
    leak = "gsk_" + "Z" * 40
    r, _, _ = router([prov("a")], {"a": [err(500, f"bad key {leak}")]})
    try:
        r.chat(MSG)
    except AllProvidersFailed as e:
        assert "ZZZZ" not in str(e)


@test
def calls_are_logged_in_db():
    db = Database(Path(tempfile.mkdtemp()) / "x.db")
    r, _, _ = router([prov("a"), prov("b")], {"a": [err(429)], "b": [ok()]}, db=db)
    r.chat(MSG)
    rows = {x["provider"]: x for x in db.ai_stats(24)}
    assert rows["a"]["fail"] == 1 and rows["b"]["ok"] == 1 and rows["b"]["tin"] == 5


@test
def migration_3_applied():
    db = Database(Path(tempfile.mkdtemp()) / "x.db")
    assert db.schema_version() == len(MIGRATIONS) >= 3
    db.conv_add(1, "user", "a")
    db.conv_add(1, "assistant", "b")
    assert [m["role"] for m in db.conv_recent(1)] == ["user", "assistant"]
    assert db.conv_clear(1) == 2 and db.conv_recent(1) == []


# ---------------- bot bilan birga ----------------
class FakeAPI:
    def __init__(self):
        self.sent: list[str] = []
        self.actions = 0
        self.files = {"PHOTO1": b"\xff\xd8fakejpeg"}

    def send_message(self, chat_id, text, **kw):
        self.sent.append(text)
        return []

    def send_chat_action(self, chat_id, action="typing"):
        self.actions += 1

    def download_file(self, file_id, max_bytes=4_000_000):
        from furqon.telegram_api import TelegramError
        if file_id not in self.files:
            raise TelegramError("fayl topilmadi")
        return self.files[file_id]


def bot_with(script, provs=None, owner=111):
    tmp = Path(tempfile.mkdtemp())
    cfg = Config("123456789:" + "A" * 35, owner, "1", "", "Asia/Tashkent", tmp / "t.db", 0, "", "INFO", tmp)
    db = Database(cfg.db_path)
    provs = provs or [prov("a", vision=True), prov("b")]
    r, s, clock = router(provs, script, db=db)
    api = FakeAPI()
    return Bot(cfg, db, api, r), api, s, db  # type: ignore[arg-type]


def upd(text=None, mid=1, **extra):
    m = {"message_id": mid, "chat": {"id": 111, "type": "private"}, "from": {"id": 111}}
    if text is not None:
        m["text"] = text
    m.update(extra)
    return {"update_id": mid, "message": m}


@test
def bot_text_gets_ai_reply_and_inbox():
    bot, api, s, db = bot_with({"a": [ok("Yaxshi, rahmat!")], "b": [ok()]})
    bot.handle_update(upd("Salom, ahvollaring qalay?"))
    assert api.sent[-1].startswith("Yaxshi, rahmat!") and "[a · a-smart" in api.sent[-1]
    assert db.inbox_counts()["new"] == 1
    sys_msg = s.calls[0][2]["messages"][0]
    assert sys_msg["role"] == "system" and "FURQON" in sys_msg["content"]


@test
def bot_remembers_conversation_and_reset_clears():
    bot, api, s, db = bot_with({"a": [ok("bir"), ok("ikki"), ok("uch")], "b": [ok()]})
    bot.handle_update(upd("birinchi savol", 1))
    bot.handle_update(upd("ikkinchi savol", 2))
    msgs = s.calls[1][2]["messages"]
    assert [m["content"] for m in msgs[1:]] == ["birinchi savol", "bir", "ikkinchi savol"]
    bot.handle_update(upd("/reset", 3))
    bot.handle_update(upd("uchinchi", 4))
    assert len(s.calls[2][2]["messages"]) == 2  # system + user


@test
def bot_fallback_is_invisible_but_reported():
    bot, api, s, db = bot_with({"a": [err(429)], "b": [ok("B javob berdi")]})
    bot.handle_update(upd("savol"))
    assert "B javob berdi" in api.sent[-1] and "1 ta o'tkazildi" in api.sent[-1]
    bot.handle_update(upd("/meta off", 2))
    bot.handle_update(upd("yana", 3))
    assert "[" not in api.sent[-1]


@test
def bot_all_fail_saves_and_tells():
    bot, api, s, db = bot_with({"a": [err(500)], "b": [err(500)]})
    bot.handle_update(upd("muhim gap"))
    assert "saqlandi" in api.sent[-1] and db.inbox_counts()["new"] == 1
    assert any(e["kind"] == "ai_failed" for e in db.recent_events(5))
    assert db.conv_recent(111) == []  # muvaffaqiyatsiz suhbat xotiraga yozilmaydi


@test
def bot_commands_providers_model_stats():
    bot, api, s, db = bot_with({"a": [ok("x")], "b": [ok()]})
    bot.handle_update(upd("/providers", 1))
    assert "a: ok" in api.sent[-1]
    bot.handle_update(upd("/model fast", 2))
    bot.handle_update(upd("salom", 3))
    assert s.calls[-1][1] == "a-fast"
    bot.handle_update(upd("/stats", 4))
    assert "a: 1 ok" in api.sent[-1]
    bot.handle_update(upd("/status", 5))
    assert "AI:" in api.sent[-1]


@test
def bot_photo_uses_vision_and_stores_text():
    bot, api, s, db = bot_with({"a": [ok("Matn: abandon - tashlab ketmoq")], "b": [ok()]})
    bot.handle_update(upd(None, 1, photo=[{"file_id": "PHOTO1", "width": 5, "height": 5, "file_size": 9}],
                          caption="Bu so'zlarni yodlayman"))
    call = s.calls[-1]
    assert call[1] == "a-vision"
    content = call[2]["messages"][1]["content"]
    assert content[0]["text"] == "Bu so'zlarni yodlayman"
    assert content[1]["image_url"]["url"].startswith("data:image/jpeg;base64,")
    assert "abandon" in api.sent[-1]
    import json as _j
    meta = _j.loads(db.inbox_recent(1)[0]["meta"])
    assert "abandon" in meta["ai_text"]


@test
def bot_photo_without_vision_provider_saves_it():
    bot, api, s, db = bot_with({"b": [ok()]}, provs=[prov("b")])
    bot.handle_update(upd(None, 1, photo=[{"file_id": "PHOTO1", "width": 5, "height": 5}]))
    assert "saqlandi" in api.sent[-1] and db.inbox_counts()["new"] == 1


@test
def bot_without_ai_keys_still_saves():
    bot, api, s, db = bot_with({"a": [ok()]}, provs=[prov("a", key="")])
    bot.handle_update(upd("salom"))
    assert "AI ulanmagan" in api.sent[-1] and db.inbox_counts()["new"] == 1


@test
def bot_stranger_gets_nothing_and_no_ai_call():
    bot, api, s, db = bot_with({"a": [ok()]})
    u = upd("salom")
    u["message"]["from"]["id"] = 999
    bot.handle_update(u)
    assert api.sent == [] and s.calls == []


if __name__ == "__main__":
    print()
    print(f"Natija: {len(PASSED)} ta o'tdi, {len(FAILED)} ta yiqildi")
    for name, tb in FAILED:
        print(f"\n--- {name} ---\n{tb}")
    sys.exit(1 if FAILED else 0)
