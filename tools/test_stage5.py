"""5-bosqich oflayn sinovi (Memory). Internet va haqiqiy AI KERAK EMAS: AI soxta router bilan almashtirilgan.

    python tools/test_stage5.py
"""
from __future__ import annotations

import csv
import io
import json
import sys
import tempfile
import traceback
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from furqon.ai import AllProvidersFailed, ChatResult  # noqa: E402
from furqon.bot import Bot  # noqa: E402
from furqon.config import Config  # noqa: E402
from furqon.db import MIGRATIONS, Database  # noqa: E402
from furqon.memory import MemoryCenter, MemoryStore  # noqa: E402
from furqon.memory.center import detect_topic  # noqa: E402
from furqon.memory.extract import build_batch, parse_enrich, parse_json_obj, sanitize  # noqa: E402
from furqon.memory.recall import build_context  # noqa: E402
from furqon.memory.review import ReviewSession, check_answer  # noqa: E402
from furqon.memory.suggest import analyze  # noqa: E402
from furqon.memory.textparse import (find_phrase, has_secret, looks_like_vocab_list, parse_vocab_lines,  # noqa: E402
                                     stem, tokens)
from furqon.telegram_api import TelegramAPI  # noqa: E402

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


# ---------------- soxta qismlar ----------------
class FakeRouter:
    """replies: navbat. Element str bo'lsa javob, Exception bo'lsa tashlanadi. Oxirgisi takrorlanadi."""

    def __init__(self, replies=None):
        self.replies = list(replies or [])
        self.calls: list[dict] = []
        self.active = 1

    def active_count(self):
        return self.active

    def status(self):
        return [{"name": "fake", "state": "ok"}]

    def chat(self, messages, tier="smart", max_tokens=800, temperature=0.6):
        self.calls.append({"messages": messages, "tier": tier, "max_tokens": max_tokens})
        r = self.replies.pop(0) if len(self.replies) > 1 else (self.replies[0] if self.replies else "{}")
        if isinstance(r, Exception):
            raise r
        return ChatResult(text=r, provider="fake", model="m", tier=tier, latency_ms=5)


class FakeAPI:
    def __init__(self):
        self.sent: list[str] = []
        self.docs: list[tuple[str, bytes]] = []
        self.files: dict[str, bytes] = {}

    def send_message(self, chat_id, text, **kw):
        self.sent.append(text)
        return []

    def send_chat_action(self, *a, **k):
        pass

    def send_document(self, chat_id, filename, data, caption=""):
        self.docs.append((filename, data))
        return {}

    def download_file(self, file_id, max_bytes=4_000_000):
        return self.files[file_id]


def mkdb():
    return Database(":memory:")


def mkcenter(replies=None, clock=None):
    db = mkdb()
    router = FakeRouter(replies)
    sent: list[str] = []
    tmp = Path(tempfile.mkdtemp())
    t = [0.0]
    c = MemoryCenter(db, router, TZ, tmp / "aios", send=sent.append, clock=clock or (lambda: t[0]))
    c._t = t  # type: ignore[attr-defined]
    return db, c, router, sent


def mkbot(replies=None):
    db, c, router, sent = mkcenter(replies)
    tmp = Path(tempfile.mkdtemp())
    cfg = Config("123456789:" + "A" * 35, 111, "1", "", "Asia/Tashkent", tmp / "b.db", 0, "", "INFO", tmp)
    api = FakeAPI()
    bot = Bot(cfg, db, api, router, None, c)  # type: ignore[arg-type]
    return bot, api, db, c, router


def say(bot, text, mid=[1000], user=111):
    mid[0] += 1
    bot.handle_update({"update_id": mid[0], "message": {"message_id": mid[0], "chat": {"id": user, "type": "private"},
                                                         "from": {"id": user}, "text": text}})


def add_inbox(db, text="", kind="text", meta=None, mid=[0]):
    mid[0] += 1
    return db.add_inbox(1, mid[0], kind, text, meta=meta or {})


NOW = datetime(2026, 11, 6, 10, 0, tzinfo=UTC)

# ================= migratsiya =================
@test
def migration_5_applied():
    db = mkdb()
    assert db.schema_version() == len(MIGRATIONS) >= 5
    names = {r["name"] for r in db.query("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"vocab", "facts", "results", "mistakes"} <= names
    assert db.migrate() == len(MIGRATIONS)          # qayta ishga tushirish xavfsiz


@test
def old_db_upgrades_keeping_data():
    tmp = Path(tempfile.mkdtemp()) / "old.db"
    db = Database(tmp)
    db.execute("INSERT INTO inbox(ts,chat_id,message_id,kind,text) VALUES('x',1,1,'text','salom')")
    db.execute("PRAGMA user_version=4")
    for t in ("habit_logs", "habits", "entries", "goals", "vocab", "facts", "results", "mistakes", "outbox", "device_commands", "device_control", "traits", "ai_replies", "lessons", "neurons", "seeds", "synapses", "skills", "cmd_log", "skill_hints", "plan_draft", "plan_items", "watch_apps", "app_usage", "neuron_facts"):
        db.execute(f"DROP TABLE {t}")
    db.close()
    db2 = Database(tmp)
    assert db2.schema_version() == len(MIGRATIONS)
    assert db2.query("SELECT text FROM inbox")[0]["text"] == "salom"
    db2.execute("SELECT * FROM vocab")


# ================= matn tahlili =================
@test
def parse_vocab_variants():
    t = ("3 – EDUCATION\n1. curriculum (n) - o'quv dasturi\ntuition fees – o'qish to'lovi\n"
         "| scholarship | stipendiya |\n|---|---|\ndrop out: o'qishni tashlash\nbu oddiy gap emas\n")
    got = parse_vocab_lines(t)
    words = [g["word"] for g in got]
    assert words == ["curriculum", "tuition fees", "scholarship", "drop out"], words
    assert got[0]["pos"] == "n" and got[0]["meaning"] == "o'quv dasturi"


@test
def vocab_list_detection_is_strict():
    assert looks_like_vocab_list("a - b\nc - d\ne - f\n") is True
    assert looks_like_vocab_list("Bugun men darsga bordim - juda charchadim\nErtaga yana boraman") is False
    assert looks_like_vocab_list("one - bir\ntwo - ikki") is False                # 3 tadan kam
    long = "Men bugun ancha ko'p narsa qildim\n" * 5 + "x - y\nz - w\nq - r\n"
    assert looks_like_vocab_list(long) is False                                    # oddiy matnga aralashgan


@test
def stem_and_phrase():
    assert stem("making") == stem("makes") == stem("make")
    assert stem("studies") == stem("study")
    assert stem("running") == stem("run")
    assert find_phrase(tokens("It was a very important day"), "very important")
    assert not find_phrase(tokens("important very"), "very important")
    assert find_phrase(tokens("He goes to schools"), "school")


@test
def secret_detection():
    assert has_secret("token: abcdef")
    assert has_secret("123456789:" + "A" * 35)
    assert has_secret("karta 4111 1111 1111 1111")
    assert has_secret("gsk_" + "a" * 30)
    assert not has_secret("Men ertalab 5 da turaman")


@test
def topic_detection():
    assert detect_topic("3 – EDUCATION\nfoo - bar") == "Education"
    assert detect_topic("salom\nfoo - bar") == ""


# ================= ombor =================
@test
def vocab_dedupe_and_fill():
    s = MemoryStore(mkdb())
    a, new = s.add_vocab("Crucial", "", plain=["important"])
    b, new2 = s.add_vocab("  crucial. ", "muhim", example="It is crucial.", plain=["important", "key"])
    assert a == b and new and not new2
    r = s.find_vocab("CRUCIAL")
    assert r["meaning"] == "muhim" and r["example"] == "It is crucial." and r["seen"] == 2
    assert json.loads(r["plain"]) == ["important", "key"]
    s.add_vocab("crucial", "BOSHQA MA'NO")
    assert s.find_vocab("crucial")["meaning"] == "muhim"              # mavjud ma'no ustidan yozilmaydi
    assert s.add_vocab("take part in")[0] and s.find_vocab("take part in")["kind"] == "phrase"
    raises_value = False
    try:
        s.add_vocab("   ")
    except ValueError:
        raises_value = True
    assert raises_value


@test
def leitner_progression():
    s = MemoryStore(mkdb())
    vid, _ = s.add_vocab("crucial", "muhim", now=NOW)
    assert [r["id"] for r in s.due_vocab(NOW)] == [vid]
    box = s.review_result(vid, True, NOW)
    assert box == 1 and s.due_vocab(NOW + timedelta(hours=23)) == []
    assert len(s.due_vocab(NOW + timedelta(days=1, minutes=1))) == 1
    for _ in range(4):
        box = s.review_result(vid, True, NOW)
    assert box == 5 and s.find_vocab("crucial")["status"] == "known"      # 5 dan oshmaydi
    box = s.review_result(vid, False, NOW)
    assert box == 0 and s.find_vocab("crucial")["status"] == "learning" and s.find_vocab("crucial")["wrong"] == 1
    assert s.due_vocab(NOW) == [] and len(s.due_vocab(NOW + timedelta(minutes=11))) == 1


@test
def due_skips_words_without_meaning():
    s = MemoryStore(mkdb())
    s.add_vocab("mystery", "", now=NOW)
    assert s.due_vocab(NOW) == []


@test
def used_three_times_becomes_known():
    s = MemoryStore(mkdb())
    vid, _ = s.add_vocab("crucial", "muhim")
    for _ in range(3):
        s.note_used(vid)
    assert s.find_vocab("crucial")["status"] == "known"


@test
def facts_results_mistakes():
    s = MemoryStore(mkdb())
    assert s.add_fact("Ega ertalab 5 da turadi", "habit", 4)
    assert s.add_fact("ega ertalab 5 da turadi", "habit") is None          # takror
    assert s.add_fact("parol: 12345") is None                              # maxfiy
    assert s.add_fact("ab") is None                                         # juda qisqa
    assert s.list_facts()[0]["kind"] == "habit"
    assert s.add_result(exam="IELTS", section="Listening", score=38, max_score=40, band=8.5, source_id=1)
    assert s.add_result(exam="IELTS", section="Listening", score=38, max_score=40, band=8.5, source_id=1) is None
    assert s.add_result(exam="IELTS", score=None, band=None) is None
    assert s.add_result(exam="IELTS", band=12) is None                      # 12 band emas, score ham yo'q
    assert s.add_mistake(wrong="he go", right="he goes", category="grammar") == (1, True)
    assert s.add_mistake(wrong="He go", right="he goes", category="grammar") == (1, False)
    assert s.list_mistakes()[0]["times"] == 2
    assert s.add_mistake(category="grammar") is None
    c = s.counts()
    assert (c["facts"], c["results"], c["mistakes"]) == (1, 1, 1)


# ================= ajratish =================
@test
def json_parsing_forms():
    assert parse_json_obj('{"a":1}') == {"a": 1}
    assert parse_json_obj('```json\n{"a":1}\n```') == {"a": 1}
    assert parse_json_obj('Mana natija: {"a":{"b":2}} rahmat') == {"a": {"b": 2}}
    assert parse_json_obj("json emas") is None and parse_json_obj("") is None and parse_json_obj("[1,2]") is None


@test
def sanitize_is_defensive():
    obj = {"vocab": [{"word": "crucial", "plain": ["important", 5, None], "src": 7},
                     {"word": "12345"}, {"word": ""}, "xato", {"word": "gsk_" + "a" * 30}],
           "results": [{"exam": "IELTS", "score": "38", "max": "40", "band": "8,5", "src": 99},
                       {"exam": "bo'sh"}, {"score": True}],
           "mistakes": [{"category": "weird", "wrong": "he go", "right": "he goes"}, {"category": "grammar"}],
           "facts": [{"kind": "zzz", "text": "Ega IELTS 8.5 ni maqsad qilgan", "importance": 99},
                     {"text": "token: 123456789:" + "A" * 35}, {"text": "q"}],
           "extra": "e'tibor berilmaydi"}
    ex = sanitize(obj, {7})
    assert [v["word"] for v in ex.vocab] == ["crucial"] and ex.vocab[0]["plain"] == ["important"] and ex.vocab[0]["src"] == 7
    assert len(ex.results) == 1 and ex.results[0]["score"] == 38 and ex.results[0]["band"] == 8.5
    assert ex.results[0]["src"] is None                                      # noma'lum src rad etiladi
    assert len(ex.mistakes) == 1 and ex.mistakes[0]["category"] == "other"
    assert len(ex.facts) == 1 and ex.facts[0]["kind"] == "note" and ex.facts[0]["importance"] == 5
    assert sanitize({}).empty() and sanitize({"vocab": "x", "facts": 5}).empty()


@test
def sanitize_caps_counts():
    obj = {"vocab": [{"word": f"word{chr(97 + i % 26)}{i}x"} for i in range(500)]}
    assert len(sanitize(obj).vocab) <= 60


@test
def batch_builder_limits():
    items = [(i, "x" * 2000) for i in range(1, 6)]
    text, used = build_batch(items, max_chars=6000)
    assert used == [1, 2] and "[#1]" in text and "[#3]" not in text
    t2, u2 = build_batch([(9, "y" * 9000)], max_chars=6000)
    assert u2 == [9] and len(t2) < 2600                                        # bitta uzun xabar kesiladi


# ================= MemoryCenter: orqa fon tahlili =================
EXTRACT_REPLY = json.dumps({
    "vocab": [{"word": "crucial", "pos": "adj", "meaning_uz": "muhim", "example": "Sleep is crucial.",
               "plain": ["important"], "topic": "Study", "src": 1}],
    "results": [{"exam": "IELTS", "section": "Listening", "score": 38, "max": 40, "band": 8.5, "src": 2}],
    "mistakes": [{"category": "grammar", "wrong": "He go", "right": "He goes", "src": 1}],
    "facts": [{"kind": "goal", "text": "Ega IELTS Band 8.5 olishni maqsad qilgan", "importance": 5, "src": 1}],
})


@test
def worker_extracts_batch_and_marks_processed():
    db, c, router, sent = mkcenter([EXTRACT_REPLY, '{"items":[]}', "Zo'r natija! Davom eting."])
    a = add_inbox(db, "Men IELTS Band 8.5 olishni xohlayman, shu uchun har kuni o'qiyman")
    b = add_inbox(db, "", "photo", {"ai_text": "IELTS Listening 38/40 Band 8.5 Raw score"})
    st = c.process_pending()
    assert (st["vocab"], st["results"], st["mistakes"], st["facts"], st["items"]) == (1, 1, 1, 1, 2), st
    assert db.inbox_counts()["new"] == 0
    assert c.store.find_vocab("crucial")["source_id"] == 1
    assert c.store.list_results()[0]["source_id"] == 2                          # rasm manbasiga bog'langan
    assert router.calls[0]["tier"] == "fast"
    assert any("Xotiraga qo'shildi" in m and "1 ta so'z" in m for m in sent)
    assert any(m.startswith("🎯") for m in sent), sent                          # yangi natija -> maslahat
    n_calls = len(router.calls)
    st2 = c.process_pending()                                                   # qayta ishga tushirish: hech narsa qilmaydi
    assert st2["items"] == 0 and c.store.counts()["results"] == 1
    assert len(router.calls) <= n_calls + 1                                     # faqat boyitish chaqiruvi bo'lishi mumkin


@test
def worker_skips_short_and_unsupported():
    db, c, router, sent = mkcenter([EXTRACT_REPLY])
    add_inbox(db, "salom")
    add_inbox(db, "", "voice")
    st = c.process_pending()
    assert st["skipped"] == 2 and db.inbox_counts()["new"] == 0
    assert router.calls == []                                                   # AI umuman chaqirilmadi


@test
def worker_vocab_list_needs_no_ai():
    db, c, router, sent = mkcenter()
    router.active = 0
    iid = add_inbox(db, "3 – EDUCATION\ncurriculum - o'quv dasturi\ntuition - to'lov\nscholarship - stipendiya\n")
    st = c.process_pending()
    assert st["vocab"] == 3 and c.store.find_vocab("tuition")["topic"] == "Education"
    assert db.query("SELECT status FROM inbox WHERE id=?", (iid,))[0]["status"] == "processed"
    assert router.calls == []


@test
def worker_ai_down_keeps_items_and_backs_off():
    db, c, router, sent = mkcenter([AllProvidersFailed("hammasi band")])
    iid = add_inbox(db, "Men ertalab 5 da turaman va kechqurun ingliz tili o'qiyman")
    st = c.process_pending()
    assert st["items"] == 0 and db.inbox_counts()["new"] == 1
    assert json.loads(db.query("SELECT meta FROM inbox WHERE id=?", (iid,))[0]["meta"]).get("mem_tries", 0) == 0
    n = len(router.calls)
    c.process_pending()                                                         # kutish davrida AI'ga urilmaydi
    assert len(router.calls) == n
    c._t[0] += 301
    router.replies = [json.dumps({"facts": [{"text": "Ega ertalab 5 da turadi", "kind": "habit"}]})]
    st = c.process_pending()
    assert st["items"] == 1 and st["facts"] == 1 and db.inbox_counts()["new"] == 0


@test
def worker_bad_json_gives_up_after_three_tries():
    db, c, router, sent = mkcenter(["bu json emas"])
    add_inbox(db, "Men bugun juda ko'p narsa o'rgandim va xursandman bundan")
    for _ in range(3):
        c.process_pending()
    assert db.inbox_counts() == {"new": 0, "processed": 0, "error": 1}


@test
def worker_photo_without_text_gives_up_eventually():
    db, c, router, sent = mkcenter()
    router.active = 0
    add_inbox(db, "", "photo")
    for _ in range(5):
        c.process_pending()
    assert db.inbox_counts()["error"] == 1


@test
def worker_never_stores_secrets_from_ai():
    leak = json.dumps({"facts": [{"text": "Ega boti: 123456789:" + "A" * 35}, {"text": "Ega parol: qwerty123"}]})
    db, c, router, sent = mkcenter([leak])
    add_inbox(db, "mening tokenim shu: 123456789:" + "A" * 35 + " va parolim bor edi")
    c.process_pending()
    assert c.store.counts()["facts"] == 0


@test
def enrichment_fills_only_missing_fields():
    db, c, router, sent = mkcenter([json.dumps({"items": [
        {"word": "crucial", "pos": "adj", "meaning_uz": "BOSHQA", "example": "It is crucial.", "plain": ["important", "key"]}]})])
    c.store.add_vocab("crucial", "muhim")
    c.store.add_vocab("zzz", "ma'no")                                           # AI qaytarmaydi
    st = c.process_pending()
    r = c.store.find_vocab("crucial")
    assert st["enriched"] == 1 and r["meaning"] == "muhim" and r["example"] == "It is crucial."
    assert json.loads(r["plain"]) == ["important", "key"] and r["pos"] == "adj"
    assert c.store.find_vocab("zzz")["enriched"] == 1                           # qayta-qayta so'ralmaydi
    assert c.store.unenriched() == []


@test
def parse_enrich_robust():
    assert parse_enrich("xato") == []
    got = parse_enrich('{"items":[{"word":"a"},{"nope":1},"x"]}')
    assert len(got) == 1 and got[0]["word"] == "a"


# ================= almashtirish tavsiyasi =================
def vocab_with_plain(s):
    s.add_vocab("crucial", "muhim", example="Sleep is crucial for memory.", plain=["important", "very important"])
    s.add_vocab("take part in", "qatnashmoq", plain=["join", "participate in"])


@test
def suggestion_found_and_formatted():
    s = MemoryStore(mkdb())
    vocab_with_plain(s)
    got = analyze(s, "I think this exam is very important for my future", NOW)
    assert len(got) == 1 and got[0].word == "crucial" and got[0].plain in ("important", "very important")
    line = got[0].line()
    assert "o'rniga \"crucial\"" in line and "muhim" in line and "Sleep is crucial" in line


@test
def suggestion_cooldown_and_limit():
    s = MemoryStore(mkdb())
    vocab_with_plain(s)
    t = "I will join the course because it is important for my future"
    got = analyze(s, t, NOW)
    assert {g.word for g in got} == {"crucial", "take part in"}
    assert analyze(s, t, NOW + timedelta(hours=1)) == []                       # 12 soat cooldown
    assert len(analyze(s, t, NOW + timedelta(hours=13))) == 2
    for i, w in enumerate(["alpha", "beta", "gamma"]):
        s.add_vocab(w, "m", plain=["thing"])
    assert len(analyze(s, "this thing is a good thing for me today", NOW + timedelta(days=3))) <= 2


@test
def using_the_word_counts_usage_not_suggestion():
    s = MemoryStore(mkdb())
    vocab_with_plain(s)
    assert analyze(s, "Sleep is crucial and also important for my brain", NOW) == []
    assert s.find_vocab("crucial")["used"] == 1


@test
def suggestion_ignores_short_texts_and_dry_run():
    s = MemoryStore(mkdb())
    vocab_with_plain(s)
    assert analyze(s, "very important", NOW) == []
    assert len(analyze(s, "this is really very important for me", NOW, apply=False)) == 1
    assert s.find_vocab("crucial")["last_suggest"] is None                      # apply=False yozmaydi
    s.add_vocab("noplain", "m")
    assert analyze(s, "noplain noplain noplain noplain", NOW, apply=False) == []


@test
def suggestion_needs_meaning():
    s = MemoryStore(mkdb())
    s.add_vocab("crucial", "", plain=["important"])
    assert analyze(s, "this is a very important thing for me", NOW) == []


# ================= xotira konteksti =================
@test
def context_contents_and_size():
    s = MemoryStore(mkdb())
    assert build_context(s) == ""
    s.add_fact("Ega IELTS Band 8.5 ni maqsad qilgan", "goal", 5)
    s.add_result(exam="IELTS", section="Listening", score=38, max_score=40, band=8.5)
    s.add_mistake(wrong="he go", right="he goes", category="grammar")
    s.add_vocab("crucial", "muhim")
    ctx = build_context(s)
    for part in ("Band 8.5 ni maqsad", "Listening 38/40 Band 8.5", "he go -> he goes", "crucial (muhim)", "XOTIRA"):
        assert part in ctx, part
    for i in range(80):
        s.add_fact(f"Uzun fakt raqami {i} " + "x" * 120, "note", 3)
    assert len(build_context(s, 1500)) <= 1500


# ================= takrorlash seansi =================
@test
def answer_checking():
    assert check_answer("muhim", "muhim")
    assert check_answer("Muhim!", "muhim")
    assert check_answer("juda muhim narsa", "muhim")
    assert check_answer("o'quv dastur", "o'quv dasturi")                       # kichik imlo xatosi
    assert check_answer("kuch", "kuch, quvvat")
    assert check_answer("quvvat", "kuch, quvvat")
    assert not check_answer("bilmayman", "muhim") and not check_answer("", "muhim") and not check_answer("?", "muhim")
    assert not check_answer("stol", "muhim")


@test
def review_session_flow():
    db = mkdb()
    s = MemoryStore(db)
    s.add_vocab("crucial", "muhim", example="Sleep is crucial.", now=NOW)
    s.add_vocab("tuition", "o'qish to'lovi", now=NOW)
    rs = ReviewSession(s)
    assert rs.active(NOW) is False
    q = rs.start(NOW)
    assert "1/2" in q and rs.active(NOW)
    first = "crucial" in q
    a1 = rs.answer("muhim" if first else "o'qish to'lovi", NOW)
    assert a1.startswith("✅") and "2/2" in a1
    a2 = rs.answer("bilmayman", NOW)
    assert a2.startswith("❌") and "Tugadi: 1/2" in a2 and not rs.active(NOW)
    assert db.query("SELECT COUNT(*) n FROM vocab WHERE box=1")[0]["n"] == 1
    assert db.query("SELECT COUNT(*) n FROM vocab WHERE wrong=1")[0]["n"] == 1


@test
def review_session_expires_and_nothing_due():
    s = MemoryStore(mkdb())
    rs = ReviewSession(s)
    assert "yo'q" in rs.start(NOW)
    s.add_vocab("crucial", "muhim", now=NOW)
    rs.start(NOW)
    assert rs.active(NOW + timedelta(minutes=29)) and not rs.active(NOW + timedelta(minutes=31))
    assert rs.answer("muhim", NOW) == ""                                        # seans yo'q: bo'sh


@test
def review_skip_does_not_change_box():
    db = mkdb()
    s = MemoryStore(db)
    s.add_vocab("crucial", "muhim", now=NOW)
    rs = ReviewSession(s)
    rs.start(NOW)
    msg = rs.answer("", NOW, skip=True)
    assert "O'tkazildi" in msg and s.find_vocab("crucial")["box"] == 0 and s.find_vocab("crucial")["wrong"] == 0


# ================= eksport =================
@test
def export_files_valid():
    db, c, router, sent = mkcenter()
    c.store.add_vocab("crucial", "muhim", pos="adj", example="It is crucial, really.", topic="Study")
    c.store.add_vocab("o'zbekcha'li", "ma'no \"qo'shtirnoq\"")
    files = c.export()
    data = json.loads(files["json"].read_text(encoding="utf-8"))
    assert data["count"] == 2 and {w["word"] for w in data["words"]} == {"crucial", "o'zbekcha'li"}
    raw = files["csv"].read_bytes()
    assert raw.startswith(b"\xef\xbb\xbf")
    rows = list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))))
    assert len(rows) == 2 and any(r["meaning"] == "ma'no \"qo'shtirnoq\"" for r in rows)
    md = files["md"].read_text(encoding="utf-8")
    assert "## Study" in md and "**crucial** (adj): muhim" in md and "## Boshqa" in md
    assert not list(files["json"].parent.glob("*.tmp"))


# ================= bot integratsiyasi =================
@test
def bot_vocab_list_added_without_ai():
    bot, api, db, c, router = mkbot()
    say(bot, "3 – EDUCATION\n1. curriculum - o'quv dasturi\n2. tuition - o'qish to'lovi\n3. scholarship - stipendiya")
    assert "3 ta yangi so'z" in api.sent[-1] and "Education" in api.sent[-1]
    assert router.calls == []
    assert c.store.vocab_counts()["total"] == 3
    assert (c.export_dir / "vocab.json").exists()
    say(bot, "3 – EDUCATION\n1. curriculum - o'quv dasturi\n2. tuition - o'qish to'lovi\n3. scholarship - stipendiya\n4. dean - dekan")
    assert "1 ta yangi" in api.sent[-1] and "3 tasi avvaldan" in api.sent[-1]
    say(bot, "/vocab")
    assert "curriculum" in api.sent[-1] and "stipendiya" in api.sent[-1]


@test
def bot_text_document_vocab_list():
    bot, api, db, c, router = mkbot()
    api.files["f1"] = "alpha - bir\nbeta - ikki\ngamma - uch\n".encode()
    bot.handle_update({"update_id": 1, "message": {"message_id": 5, "chat": {"id": 111, "type": "private"},
                       "from": {"id": 111}, "document": {"file_id": "f1", "file_name": "words.txt",
                                                         "mime_type": "text/plain", "file_size": 30}}})
    assert "3 ta yangi" in api.sent[-1] and c.store.vocab_counts()["total"] == 3
    bot.handle_update({"update_id": 2, "message": {"message_id": 6, "chat": {"id": 111, "type": "private"},
                       "from": {"id": 111}, "document": {"file_id": "big", "file_name": "x.txt",
                                                         "mime_type": "text/plain", "file_size": 999999}}})
    assert "tahlil qilmayman" in api.sent[-1]                                    # katta fayl o'tkazib yuboriladi


@test
def bot_chat_includes_memory_and_suggestion():
    bot, api, db, c, router = mkbot(["Yaxshi fikr!"])
    c.store.add_fact("Ega IELTS Band 8.5 ni maqsad qilgan", "goal", 5)
    vocab_with_plain(c.store)
    say(bot, "I think this exam is very important for my future career")
    sys_prompt = router.calls[-1]["messages"][0]["content"]
    assert "Band 8.5 ni maqsad" in sys_prompt and "crucial (muhim)" in sys_prompt
    assert "Yaxshi fikr!" in api.sent[-1] and "💡" in api.sent[-1] and "\"crucial\"" in api.sent[-1]
    say(bot, "I think this exam is very important for my future career")
    assert "💡" not in api.sent[-1]                                              # cooldown
    say(bot, "/suggest off")
    assert "off" in api.sent[-1]
    c.store.db.execute("UPDATE vocab SET last_suggest=NULL")
    say(bot, "I think this exam is very important for my future career")
    assert "💡" not in api.sent[-1]


@test
def bot_suggestion_even_if_ai_down():
    bot, api, db, c, router = mkbot([AllProvidersFailed("band")])
    vocab_with_plain(c.store)
    say(bot, "I really want to join the course because it is useful")
    assert "AI hozir javob bermadi" in api.sent[-1] and "take part in" in api.sent[-1]


@test
def bot_review_via_chat_does_not_pollute_inbox():
    bot, api, db, c, router = mkbot(["salom"])
    c.store.add_vocab("crucial", "muhim", example="It is crucial.", now=NOW - timedelta(days=1))
    say(bot, "/review")
    assert "«crucial»" in api.sent[-1]
    n = db.inbox_counts()
    say(bot, "muhim")
    assert api.sent[-1].startswith("✅") and "Tugadi: 1/1" in api.sent[-1]
    assert db.inbox_counts() == n and router.calls == []                         # javob inbox'ga ham, AI'ga ham bormadi
    say(bot, "oddiy savol shu yerda")
    assert router.calls                                                          # seans tugagach oddiy suhbat


@test
def bot_stop_and_skip_commands():
    bot, api, db, c, router = mkbot()
    say(bot, "/skip")
    assert "Faol takrorlash yo'q" in api.sent[-1]
    c.store.add_vocab("crucial", "muhim", now=NOW - timedelta(days=1))
    say(bot, "/review")
    say(bot, "/stop")
    assert "to'xtatildi" in api.sent[-1] and not c.review.active()


@test
def bot_memory_commands():
    bot, api, db, c, router = mkbot()
    say(bot, "/remember Ertalab 5 da turishni xohlayman")
    assert "Eslab qoldim (#1)" in api.sent[-1]
    say(bot, "/remember Ertalab 5 da turishni xohlayman")
    assert "allaqachon" in api.sent[-1]
    say(bot, "/remember parol: abc12345")
    assert "saqlamayman" in api.sent[-1] and c.store.counts()["facts"] == 1
    say(bot, "/facts")
    assert "#1 [note] Ertalab 5 da turishni xohlayman" in api.sent[-1]
    say(bot, "/forgetfact 1")
    assert "O'chirildi" in api.sent[-1] and c.store.counts()["facts"] == 0
    say(bot, "/forgetfact 99")
    assert "Foydalanish" in api.sent[-1]
    say(bot, "/addword crucial - muhim")
    assert "1 ta yangi" in api.sent[-1]
    say(bot, "/addword nima gap")
    assert "Foydalanish" in api.sent[-1]
    say(bot, "/known crucial")
    assert "🎓" in api.sent[-1] and c.store.find_vocab("crucial")["status"] == "known"
    say(bot, "/known yoq")
    assert "yo'q" in api.sent[-1]
    say(bot, "/forgetword crucial")
    assert "O'chirildi" in api.sent[-1] and c.store.vocab_counts()["total"] == 0
    say(bot, "/results")
    assert "Natijalar yo'q" in api.sent[-1]
    c.store.add_result(exam="IELTS", section="Listening", score=38, max_score=40, band=8.5, taken_on="2026-11-05")
    say(bot, "/results")
    assert "IELTS Listening 38/40 Band 8.5 (2026-11-05)" in api.sent[-1]
    c.store.add_mistake(wrong="he go", right="he goes", category="grammar")
    say(bot, "/mistakes")
    assert "[grammar] 1x he go → he goes" in api.sent[-1]
    say(bot, "/memory")
    assert "0 so'z" in api.sent[-1] and "1 natija" in api.sent[-1] and "1 xato" in api.sent[-1]
    say(bot, "/status")
    assert "Xotira:" in api.sent[-1] and f"sxema {len(MIGRATIONS)}" in api.sent[-1]


@test
def bot_process_and_aios_commands():
    bot, api, db, c, router = mkbot([EXTRACT_REPLY, '{"items":[]}', "Barakalla!"])
    say(bot, "/aios")
    assert "bo'sh" in api.sent[-1]
    say(bot, "Men IELTS Band 8.5 olishni xohlayman, shuning uchun har kuni o'qiyman")
    db.execute("UPDATE inbox SET meta='{}', status='new'")
    router.replies = [EXTRACT_REPLY, '{"items":[]}', "Barakalla!"]
    say(bot, "/process")
    assert "+1 so'z" in api.sent[-2] or "+1 so'z" in api.sent[-1]
    say(bot, "/aios")
    assert {n for n, _ in api.docs} == {"vocab.json", "vocab.csv", "vocab.md"}
    assert json.loads(dict(api.docs)["vocab.json"].decode())["count"] == 1


@test
def bot_memory_commands_owner_only():
    bot, api, db, c, router = mkbot()
    say(bot, "/remember sir", user=999)
    assert api.sent == [] and c.store.counts()["facts"] == 0


@test
def bot_without_memory_is_safe():
    db, c, router, sent = mkcenter(["salom"])
    tmp = Path(tempfile.mkdtemp())
    cfg = Config("123456789:" + "A" * 35, 111, "1", "", "Asia/Tashkent", tmp / "b.db", 0, "", "INFO", tmp)
    api = FakeAPI()
    bot = Bot(cfg, db, api, router, None, None)  # type: ignore[arg-type]
    say(bot, "/vocab")
    assert "ulanmagan" in api.sent[-1]
    say(bot, "a - b\nc - d\ne - f")
    assert api.sent[-1].startswith("salom")                                      # xotirasiz oddiy suhbat


# ================= Telegram sendDocument =================
@test
def send_document_multipart():
    class R:
        def __init__(self, j):
            self._j = j
            self.status_code = 200

        def json(self):
            return self._j

    class S:
        def __init__(self):
            self.kw = None

        def post(self, url, **kw):
            self.kw = (url, kw)
            return R({"ok": True, "result": {"message_id": 1}})

    s = S()
    api = TelegramAPI("123:abc", session=s)  # type: ignore[arg-type]
    api.send_document(5, "vocab.csv", b"a,b", "izoh")
    url, kw = s.kw
    assert url.endswith("/sendDocument") and kw["files"]["document"] == ("vocab.csv", b"a,b") and kw["data"]["chat_id"] == 5

    class Bad(S):
        def post(self, url, **kw):
            return R({"ok": False, "description": "bad", "error_code": 400})

    from furqon.telegram_api import TelegramError
    try:
        TelegramAPI("123:abc", session=Bad()).send_document(5, "x", b"")  # type: ignore[arg-type]
        raise AssertionError("TelegramError kutilgan edi")
    except TelegramError as e:
        assert "123:abc" not in str(e)


if __name__ == "__main__":
    print()
    print(f"Natija: {len(PASSED)} ta o'tdi, {len(FAILED)} ta yiqildi")
    for name, tb in FAILED:
        print(f"\n--- {name} ---\n{tb}")
    sys.exit(1 if FAILED else 0)
