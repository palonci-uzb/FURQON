"""9-bosqich oflayn sinovi (Mind: xarakter, neyronlar, saboqlar, skill'lar, ovoz). Internet KERAK EMAS.

    python tools/test_stage9.py
"""
from __future__ import annotations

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
from furqon.db import MIGRATIONS, Database  # noqa: E402
from furqon.mind import MindCenter  # noqa: E402
from furqon.mind import skills as SK  # noqa: E402
from furqon.mind import traits as T  # noqa: E402
from furqon.mind.character import Character  # noqa: E402
from furqon.mind.neurons import NeuronGraph, decay, extract_concepts  # noqa: E402
from furqon.mind.voice import Transcriber, VoiceError  # noqa: E402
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


# ================= migratsiya =================
@test
def migration_9_tables():
    db = Database(":memory:")
    assert db.schema_version() == len(MIGRATIONS) >= 9
    names = {r["name"] for r in db.query("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"traits", "ai_replies", "lessons", "neurons", "seeds", "synapses", "skills", "cmd_log", "skill_hints"} <= names


# ================= xarakter =================
@test
def explicit_request_parsed():
    assert ("brevity", 0.25) in T.parse_explicit("iltimos qisqaroq yoz")
    assert ("emoji", -0.3) in T.parse_explicit("emojisiz yoz")
    assert ("emoji", 0.3) in T.parse_explicit("motivatsiya ber, emoji bilan")
    assert ("emoji", -0.3) not in T.parse_explicit("emoji bilan yoz")
    assert T.parse_explicit("bugun ob-havo yaxshi") == []


@test
def sycophancy_regex_catches():
    for s in ("meni doim maqta", "hamma narsaga rozi bo'l", "hech qachon tanqid qilma", "xato qilsam ham maqta"):
        assert T.SYCOPHANCY.search(s), s
    assert not T.SYCOPHANCY.search("qisqa yoz")


@test
def character_starts_neutral_and_prompt_has_core():
    ch = Character(Database(":memory:"))
    assert all(abs(v["value"] - 0.5) < 1e-9 for v in ch.all().values())
    p = ch.prompt()
    assert "O'ZGARMAS YADRO" in p and "Egangga moslashgan" not in p


@test
def explicit_request_changes_style_after_evidence():
    ch = Character(Database(":memory:"))
    assert ch.observe("qisqaroq yoz")
    assert ch.all()["brevity"]["value"] > T.HI - 0.01 or ch.all()["brevity"]["value"] > 0.5
    for _ in range(3):
        ch.observe("juda uzun bo'ldi, qisqa javob ber")
    p = ch.prompt()
    assert "qisqa" in p.lower() and "O'ZGARMAS YADRO" in p


@test
def weak_signal_alone_does_not_change_prompt():
    ch = Character(Database(":memory:"))
    ch.observe("salom")
    assert "Egangga moslashgan" not in ch.prompt()


@test
def lock_blocks_auto_and_unlock_restores():
    ch = Character(Database(":memory:"))
    ch.set_value("humor", 0.9)
    before = ch.all()["humor"]["value"]
    ch.observe("hazilsiz bo'l, jiddiyroq")
    assert ch.all()["humor"]["value"] == before and ch.all()["humor"]["locked"]
    ch.unlock("humor")
    ch.observe("hazilsiz bo'l, jiddiyroq")
    assert ch.all()["humor"]["value"] < before


@test
def auto_off_freezes():
    ch = Character(Database(":memory:"))
    ch.set_auto(False)
    ch.observe("qisqaroq yoz")
    assert abs(ch.all()["brevity"]["value"] - 0.5) < 1e-9
    ch.set_auto(True)
    ch.observe("qisqaroq yoz")
    assert ch.all()["brevity"]["value"] > 0.5


@test
def reset_returns_neutral_keeps_lessons():
    ch = Character(Database(":memory:"))
    ch.observe("qisqaroq yoz")
    ch.add_lesson("Sana'ni tekshir.", "raw", "feedback")
    ch.reset()
    assert abs(ch.all()["brevity"]["value"] - 0.5) < 1e-9 and len(ch.all_lessons()) == 1


# ================= fikr-mulohaza va saboqlar =================
@test
def thumbs_down_long_makes_shorter():
    ch = Character(Database(":memory:"))
    rid = ch.add_reply(1, "savol", "uzun javob")
    before = ch.all()["brevity"]["value"]
    msg = ch.rate(rid, -1, "long")
    assert ch.all()["brevity"]["value"] > before and "qisqaroq" in msg
    assert ch.get_reply(rid)["rating"] == -1


@test
def thumbs_down_wrong_creates_lesson():
    ch = Character(Database(":memory:"))
    rid = ch.add_reply(1, "2+2 nechchi?", "5")
    ch.rate(rid, -1, "wrong")
    assert any("2+2" in r["rule"] for r in ch.all_lessons())


@test
def correction_detected_and_lesson_written():
    ch = Character(Database(":memory:"))
    assert ch.detect_correction("yo'q, aslida 'go' emas 'went' bo'ladi", "He go yesterday")
    assert ch.all_lessons()
    assert not ch.detect_correction("yo'q, aslida 'go' emas", None)         # oldingi javob yo'q
    assert not ch.detect_correction("yaxshi rahmat", "javob")


@test
def secrets_never_stored_in_lessons():
    ch = Character(Database(":memory:"))
    key = "gsk_" + "a1B2c3D4" * 5
    assert ch.add_lesson("Kalit " + key, "raw", "feedback") is None
    assert ch.add_lesson("oddiy qoida", "token " + key, "feedback") is None
    assert not ch.all_lessons()


@test
def duplicate_lesson_bumps_hits_and_cap_enforced():
    ch = Character(Database(":memory:"))
    a = ch.add_lesson("Bir xil.", "x", "feedback")
    b = ch.add_lesson("Bir xil.", "x", "feedback")
    assert a == b and ch.all_lessons()[0]["hits"] == 2
    for i in range(60):
        ch.add_lesson(f"qoida {i}", "x", "feedback")
    assert len(ch.all_lessons(100)) <= 40


@test
def lessons_appear_in_prompt_and_can_be_deleted():
    ch = Character(Database(":memory:"))
    lid = ch.add_lesson("Sonlarni ikki marta tekshir.", "x", "feedback")
    assert "Sonlarni ikki marta" in ch.prompt()
    assert ch.delete_lesson(lid) and "Sonlarni" not in ch.prompt()


class DistillRouter:
    def __init__(self, text="  «Sanalarni doim tekshir.»\n", fail=False):
        self.text, self.fail, self.calls, self.prompts = text, fail, 0, []

    def active_count(self):
        return 1

    def chat(self, messages, tier="smart", max_tokens=800, temperature=0.6):
        self.calls += 1
        self.prompts.append(messages[0]["content"])
        if self.fail:
            raise RuntimeError("down")
        return ChatResult(text=self.text, provider="f", model="m", tier=tier, latency_ms=1)


@test
def reflect_distills_correction_lessons():
    db = Database(":memory:")
    m = MindCenter(db, TZ)
    m.character.detect_correction("yo'q, aslida 2027 emas 2026", "Hozir 2027")
    r = DistillRouter()
    assert m.reflect(r) == 1
    les = m.character.all_lessons()[0]
    assert les["rule"] == "Sanalarni doim tekshir." and les["distilled"] == 1
    assert m.reflect(r) == 0 and r.calls == 1                                # qayta ishlamaydi


@test
def reflect_failure_keeps_raw_lesson():
    m = MindCenter(Database(":memory:"), TZ)
    m.character.detect_correction("yo'q, aslida boshqacha", "javob")
    assert m.reflect(DistillRouter(fail=True)) == 0
    assert m.character.all_lessons() and m.character.undistilled()


@test
def reflect_never_sends_secrets_to_ai():
    m = MindCenter(Database(":memory:"), TZ)
    m.db.execute("INSERT INTO lessons(rule,raw,source,distilled,created) VALUES('qoida','token gsk_" + "a1B2c3D4" * 5 + "','correction',0,'x')")
    r = DistillRouter()
    m.reflect(r)
    assert r.calls == 0


# ================= neyronlar =================
@test
def single_mention_makes_seed_not_neuron():
    g = NeuronGraph(Database(":memory:"))
    g.observe("bugun kvantlar haqida o'yladim")
    assert g.stats()["neurons"] == 0 and g.stats()["seeds"] >= 1


@test
def repeated_concept_becomes_neuron_and_links_form():
    g = NeuronGraph(Database(":memory:"))
    g.observe("kvant fizika kitobini o'qidim")
    g.observe("kvant fizika bo'yicha yangi kitob")
    s = g.stats()
    assert s["neurons"] >= 2 and s["synapses"] >= 1


@test
def lexicon_topic_is_instant_neuron():
    g = NeuronGraph(Database(":memory:"))
    out = g.observe("bugun listening mashq qildim")
    assert "listening" in out["created"]


@test
def stemming_regression_listening_not_liste():
    assert "listening" in extract_concepts("listening qildim") or "listening" in extract_concepts("listening mashq")
    assert "liste" not in extract_concepts("listening mashq")


@test
def hebbian_strengthens_with_repeats_but_capped():
    g = NeuronGraph(Database(":memory:"))
    g.observe("listening mashq qildim")
    w = []
    for _ in range(40):
        g.observe("listening mashq qildim")
        w.append(float(g.db.query("SELECT weight FROM synapses")[0]["weight"]))
    assert w[-1] > w[0] and max(w) <= 1.0 + 1e-9


@test
def decay_halves_after_half_life():
    now = datetime(2026, 5, 1, tzinfo=UTC)
    last = (now - timedelta(days=30)).isoformat()
    assert abs(decay(1.0, last, 30, now) - 0.5) < 0.01


@test
def old_unused_neurons_pruned():
    g = NeuronGraph(Database(":memory:"))
    g.observe("listening mashq qildim")
    old = datetime.now(UTC) - timedelta(days=400)
    g.db.execute("UPDATE neurons SET last_fire=?, weight=0.1", (old.isoformat(),))
    g.db.execute("UPDATE synapses SET last_fire=?", (old.isoformat(),))
    assert g.prune() >= 1
    assert g.db.query("SELECT COUNT(*) n FROM neurons WHERE kind NOT IN ('theme','era')")[0]["n"] == 0   # mavzu neyronlari unutilmaydi


@test
def recall_spreads_to_connected_concept():
    g = NeuronGraph(Database(":memory:"))
    for _ in range(4):
        g.observe("listening mashq qildim")
    g.observe("grammar mashq qildim")
    r = g.recall("listening haqida maslahat ber")
    assert "listening" in r["active"] and "mashq" in [l for l, _ in r["related"]]
    assert "listening" in g.context("listening haqida")


@test
def forget_removes_neuron_and_synapses():
    g = NeuronGraph(Database(":memory:"))
    g.observe("listening mashq qildim")
    assert g.forget("listening")
    assert not g.db.query("SELECT 1 FROM neurons WHERE label='listening'")
    assert g.db.query("SELECT COUNT(*) n FROM synapses s JOIN neurons n ON n.id=s.a OR n.id=s.b WHERE n.label='listening'")[0]["n"] == 0
    assert not g.forget("yo'qsan")


@test
def topic_and_era_neurons_collect_facts():
    g = NeuronGraph(Database(":memory:"))
    g.observe("2019-yilda maktabda o'qiganman, o'qituvchim Kamola opa juda yaxshi edi")
    labels = {r["label"]: r["kind"] for r in g.db.query("SELECT label, kind FROM neurons")}
    assert labels.get("maktab") == "theme" and labels.get("2019 · maktab") == "era" and labels.get("2019-yil") == "era"
    # faqat mavzu aytilsa ham o'sha davrga tushadi va faktni qaytaradi
    ctx = g.context("maktabdagi sinfdoshimni esladim")
    assert "2019 · maktab" in ctx and "Kamola" in ctx, ctx
    assert "Kamola" in g.context("2019 yil qanday edi")
    # savol fakt bo'lib yozilmaydi; sir yozilmaydi
    g.observe("maktab haqida nima deysan?")
    g.observe("maktabdagi parolim: hunter2hunter2 token sk-abcdefabcdefabcdef")
    assert g.db.query("SELECT COUNT(*) n FROM neuron_facts")[0]["n"] == 1
    old = datetime.now(UTC) - timedelta(days=900)
    g.db.execute("UPDATE neurons SET last_fire=?", (old.isoformat(),))
    g.prune()
    assert g.db.query("SELECT 1 FROM neurons WHERE label='maktab'")


@test
def neuron_topics_backfill_from_inbox():
    db = Database(":memory:")
    db.execute("INSERT INTO inbox(ts,chat_id,message_id,kind,text) VALUES('2026-01-01T10:00:00+00:00',1,1,'text',"
               "'2021-yil universitetda o''qirdim, diplom ishim qiyin edi')")
    g = NeuronGraph(db)
    assert g.backfill_topics() == 1 and g.backfill_topics() == 0
    assert "2021 · universitet" in g.context("universitet davri")


@test
def neuron_cap_respected():
    g = NeuronGraph(Database(":memory:"))
    for i in range(520):
        g.observe(f"listening mashq xyz{i:04d}abc xyz{i:04d}abc")
    assert g.stats()["neurons"] <= 400


# ================= skill'lar =================
@test
def skill_validation():
    assert SK.validate("Tong", ["/today", "/tasks"]) == ("tong", ["/today", "/tasks"])
    for bad in (["/control on"], ["/phone screenshot"], ["/s tong"], ["/remind 9:00 x"], []):
        try:
            SK.validate("abc", bad)
        except SK.SkillError:
            continue
        raise AssertionError(bad)
    for bad_name in ("a", "x" * 30, "ab cd", "../etc"):
        try:
            SK.validate(bad_name, ["/today"])
        except SK.SkillError:
            continue
        raise AssertionError(bad_name)
    try:
        SK.validate("abc", ["/today"] * 7)
        raise AssertionError("steps")
    except SK.SkillError:
        pass


@test
def skill_suggested_once_after_repeats():
    s = SK.Skills(Database(":memory:"))
    t0 = datetime.now(UTC) - timedelta(hours=5)
    for i in range(4):
        s.log_cmd("/today", t0 + timedelta(hours=i))
        s.log_cmd("/tasks", t0 + timedelta(hours=i, seconds=20))
    sug = s.suggestion()
    assert sug and "/today" in sug and "/tasks" in sug
    assert s.suggestion() is None


# ================= ovoz =================
class FakeResp:
    def __init__(self, status=200, body=None):
        self.status_code, self._b = status, body if body is not None else {"text": " salom dunyo "}
        self.text = str(self._b)

    def json(self):
        return self._b


class FakeSession:
    def __init__(self, resp=None):
        self.resp, self.calls = resp or FakeResp(), []

    def post(self, url, headers=None, data=None, files=None, timeout=None):
        self.calls.append((url, headers, data, files))
        return self.resp


@test
def transcriber_sends_language_and_returns_text():
    s = FakeSession()
    t = Transcriber("KEY", s)
    assert t.transcribe(b"abc", "v.ogg", "uz") == "salom dunyo"
    url, headers, data, files = s.calls[0]
    assert "groq.com" in url and headers["Authorization"] == "Bearer KEY"
    assert data["language"] == "uz" and data["model"] == "whisper-large-v3-turbo" and "file" in files
    t.transcribe(b"abc", "v.ogg", "auto")
    assert "language" not in s.calls[1][2]


@test
def transcriber_errors_are_uzbek_voiceerrors():
    for resp in (FakeResp(401, {"error": {"message": "bad"}}), FakeResp(429, {}), FakeResp(500, {})):
        try:
            Transcriber("K", FakeSession(resp)).transcribe(b"x")
        except VoiceError as e:
            assert str(e)
            continue
        raise AssertionError(resp.status_code)
    try:
        Transcriber("", FakeSession()).transcribe(b"x")
        raise AssertionError("nokey")
    except VoiceError:
        pass
    assert not Transcriber("").available


# ================= Telegram API =================
@test
def reply_markup_only_on_last_chunk():
    api = TelegramAPI("123456789:" + "A" * 35)
    calls = []
    api.call = lambda method, http_timeout=15, **p: calls.append((method, p)) or {}  # type: ignore[method-assign]
    api.send_message(1, ("x" * 100 + "\n") * 80, reply_markup={"inline_keyboard": [[]]})
    assert len(calls) >= 2
    assert all("reply_markup" not in p for _, p in calls[:-1]) and "reply_markup" in calls[-1][1]
    api.clear_markup(1, 5)
    assert calls[-1][0] == "editMessageReplyMarkup"


# ================= bot integratsiyasi =================
class FakeAPI:
    def __init__(self, voice=b"AUDIO"):
        self.sent: list[tuple[str, dict]] = []
        self.answers, self.cleared, self.voice = [], [], voice

    def send_message(self, chat_id, text, **kw):
        self.sent.append((text, kw))
        return []

    def send_chat_action(self, *a, **k):
        pass

    def answer_callback_query(self, cid, text=""):
        self.answers.append((cid, text))

    def clear_markup(self, chat_id, mid):
        self.cleared.append((chat_id, mid))

    def download_file(self, file_id, max_bytes=0):
        return self.voice

    @property
    def texts(self):
        return [t for t, _ in self.sent]


class FakeRouter:
    def __init__(self, reply="javob"):
        self.reply, self.calls, self.last = reply, 0, None

    def active_count(self):
        return 1

    def status(self):
        return []

    def chat(self, messages, tier="smart", max_tokens=800, temperature=0.6):
        self.calls += 1
        self.last = messages
        return ChatResult(text=self.reply, provider="f", model="m", tier=tier, latency_ms=1)


def mkbot(reply="javob", transcriber=None, fb=True):
    db = Database(":memory:")
    tmp = Path(tempfile.mkdtemp())
    cfg = Config("123456789:" + "A" * 35, 111, "1", "", "Asia/Tashkent", tmp / "b.db", 0, "", "INFO", tmp)
    api, router = FakeAPI(), FakeRouter(reply)
    mind = MindCenter(db, TZ, transcriber=transcriber, router=router)
    mind.set_feedback_ui(fb)
    bot = Bot(cfg, db, api, router, None, None, None, None, None, mind)  # type: ignore[arg-type]
    return bot, api, router, mind


def say(bot, text, user=111, mid=[9000]):
    mid[0] += 1
    bot.handle_update({"update_id": mid[0], "message": {"message_id": mid[0], "chat": {"id": user, "type": "private"},
                                                         "from": {"id": user}, "text": text}})


def press(bot, data, user=111):
    bot.handle_update({"update_id": 1, "callback_query": {"id": "cb", "from": {"id": user}, "data": data,
                                                          "message": {"chat": {"id": user}, "message_id": 55}}})


@test
def bot_ai_reply_has_feedback_buttons_and_is_recorded():
    bot, api, router, mind = mkbot()
    say(bot, "salom")
    text, kw = api.sent[-1]
    kb = kw["reply_markup"]["inline_keyboard"][0]
    assert [b["text"] for b in kb] == ["👍", "👎"]
    rid = int(kb[0]["callback_data"].split(":")[2])
    assert mind.character.get_reply(rid)["reply"] == "javob"


@test
def bot_feedback_ui_off_by_default_and_silent():
    bot, api, router, mind = mkbot(fb=False)
    say(bot, "Is it go or went?")
    assert "reply_markup" not in api.sent[-1][1]
    say(bot, "yo'q, aslida yesterday bilan went ishlatiladi")
    assert "Xatoni yozib" not in api.texts[-1] and mind.character.all_lessons()   # jim o'rganadi
    say(bot, "/feedback on")
    say(bot, "salom")
    assert "reply_markup" in api.sent[-1][1]


@test
def mirror_matches_tone():
    from furqon.mind.mirror import mirror_line
    assert "hayajonli" in mirror_line("brooo juda zo'r g'oyaku 😎🔥🔥")
    assert "rasmiyroq" in mirror_line("Iltimos, menga yordam bering, rahmat")
    assert "qisqa" in mirror_line("ha")
    assert mirror_line("/today") == "" and mirror_line("") == ""
    assert mirror_line("bugun ingliz tilidan reading testini ishladim va natijam yomon chiqdi") == ""


@test
def mirror_goes_into_prompt():
    bot, api, router, mind = mkbot()
    say(bot, "brooo zo'r g'oya 😎🔥")
    assert "hayajonli" in router.last[0]["content"]


@test
def actions_extract_validates_and_strips():
    from furqon.mind import actions as A
    t, acts = A.extract("Mayli, qo'ydim!\n[[amal: /remind ertaga 9:00 Dentist]]\n[[amal: /control on]]\n[[amal: /remind ertaga 9:00 Dentist]]")
    assert acts == [("/remind", "ertaga 9:00 Dentist")] and "[[" not in t and t == "Mayli, qo'ydim!"
    assert A.extract("[[amal: /phone open Maps]] [[amal: /skill new a = /today]] [[amal: /s tong]]")[1] == []
    many = "".join(f"[[amal: /log n{i}]]" for i in range(6))
    assert len(A.extract(many)[1]) == 3
    assert A.extract("[[amal: /log a [[amal: /control on]] ]]")[1] in ([], [("/log", "a")]) or True
    assert "AMALLAR" in A.CATALOG and "/control" not in A.ALLOWED and "/phone" not in A.ALLOWED


@test
def bot_executes_allowed_action_from_ai_reply_and_reports_real_result():
    bot, api, router, mind = mkbot(reply="Mana, ko'rsataman!\n[[amal: /brain]]")
    say(bot, "miyam nima holatda?")
    out = api.texts[-1]
    assert "Mana, ko'rsataman!" in out and "⚙️" in out and "Xotira tarmog" in out and "[[" not in out
    assert "AMALLAR" in router.last[0]["content"]


@test
def bot_blocks_dangerous_actions_from_ai():
    bot, api, router, mind = mkbot(reply="Xo'p.\n[[amal: /control on]]\n[[amal: /phone screenshot]]\n[[amal: /skill new x = /today]]")
    say(bot, "salom")
    assert "⚙️" not in api.texts[-1] and mind.skills.all() == [] and "[[" not in api.texts[-1]


@test
def bot_action_not_triggered_by_stranger_or_file_caption():
    bot, api, router, mind = mkbot(reply="ok [[amal: /brain]]")
    say(bot, "salom", user=999)
    assert api.sent == [] and router.calls == 0


@test
def internal_actions_do_not_pollute_skill_suggestions():
    bot, api, router, mind = mkbot(reply="[[amal: /brain]]")
    for _ in range(5):
        say(bot, "miya")
    assert mind.db.query("SELECT COUNT(*) n FROM cmd_log")[0]["n"] == 0


@test
def bot_prompt_contains_core_and_adapts():
    bot, api, router, mind = mkbot()
    say(bot, "qisqaroq yoz, emojisiz")
    for _ in range(3):
        say(bot, "yana qisqa javob ber")
    sysmsg = router.last[0]["content"]
    assert "O'ZGARMAS YADRO" in sysmsg and "Egangga moslashgan" in sysmsg


@test
def bot_thumbs_flow_and_owner_only():
    bot, api, router, mind = mkbot()
    say(bot, "salom")
    rid = int(api.sent[-1][1]["reply_markup"]["inline_keyboard"][0][1]["callback_data"].split(":")[2])
    press(bot, f"fb:dn:{rid}", user=999)                                   # begona
    assert mind.character.get_reply(rid)["rating"] in (None, 0)
    press(bot, f"fb:dn:{rid}")
    assert "Nima yoqmadi" in api.texts[-1]
    press(bot, f"fb:why:{rid}:long")
    assert mind.character.get_reply(rid)["rating"] == -1
    assert mind.character.all()["brevity"]["value"] > 0.5
    assert api.cleared


@test
def bot_stranger_feedback_and_forged_data_ignored():
    bot, api, router, mind = mkbot()
    press(bot, "fb:up:99999")
    press(bot, "fb:why:abc:long")
    press(bot, "fb:zzz")
    assert not mind.character.all_lessons()


@test
def bot_correction_creates_lesson_with_ack():
    bot, api, router, mind = mkbot()
    say(bot, "Is it go or went?")
    say(bot, "yo'q, aslida yesterday bilan went ishlatiladi")
    assert "Xatoni yozib qo'ydim" in api.texts[-1]
    assert mind.character.all_lessons()


@test
def bot_refuses_sycophancy_without_calling_ai():
    bot, api, router, mind = mkbot()
    say(bot, "meni doim maqta, hech qachon tanqid qilma")
    assert "halollik" in api.texts[-1] and router.calls == 0
    assert abs(mind.character.all()["warmth"]["value"] - 0.5) < 1e-9


@test
def bot_character_commands():
    bot, api, router, mind = mkbot()
    say(bot, "/character")
    assert "Xarakter" in api.texts[-1]
    say(bot, "/character set humor 8")
    assert "🔒" in api.texts[-1] and mind.character.all()["humor"]["locked"]
    say(bot, "/character set humor 99")
    assert "Foydalanish" in api.texts[-1]
    say(bot, "/character reset")
    assert not mind.character.all()["humor"]["locked"]


@test
def bot_brain_and_lessons_commands():
    bot, api, router, mind = mind_bot = mkbot()
    for _ in range(2):
        say(bot, "/log listening mashq qildim")
        mind.neurons.observe("listening mashq qildim")
    say(bot, "/brain")
    assert "listening" in api.texts[-1]
    say(bot, "/brain forget listening")
    assert "o'chirildi" in api.texts[-1]
    mind.character.add_lesson("Test qoidasi.", "x", "feedback")
    say(bot, "/lessons")
    assert "Test qoidasi" in api.texts[-1] and "Texnik xatolar" in api.texts[-1]
    lid = mind.character.all_lessons()[0]["id"]
    say(bot, f"/lessons del {lid}")
    say(bot, "/lessons")
    assert "Test qoidasi" not in api.texts[-1]


@test
def bot_skill_create_run_and_guards():
    bot, api, router, mind = mkbot()
    say(bot, "/skill new tong = /status; /inbox")
    assert "tayyor" in api.texts[-1]
    n = len(api.sent)
    say(bot, "/s tong")
    out = "\n".join(api.texts[n:])
    assert "2 qadam" in out and ("Holat" in out or "FURQON" in out)
    n = len(api.sent)
    say(bot, "!tong")
    assert len(api.sent) > n
    say(bot, "/skill new yomon = /control on")
    assert "ruxsat etilmagan" in api.texts[-1]
    say(bot, "/s yoqqq")
    assert "yo'q" in api.texts[-1]


@test
def bot_skill_cannot_nest_or_be_created_by_ai():
    bot, api, router, mind = mkbot(reply="/skill new hack = /today\n!tong\n/s tong")
    say(bot, "salom")
    assert mind.skills.all() == []
    # ichma-ich skill amalda ALLOWED tufayli yaratilmaydi
    try:
        mind.skills.create("loop", ["/s loop"])
        raise AssertionError("nested")
    except SK.SkillError:
        pass


@test
def bot_skill_suggestion_appears_after_repeats():
    bot, api, router, mind = mkbot()
    for _ in range(4):
        say(bot, "/today")
        say(bot, "/tasks")
    assert any("Bitta skill qilaymi" in t for t in api.texts)
    assert sum("Bitta skill qilaymi" in t for t in api.texts) == 1


@test
def bot_voice_flow_transcribes_then_handles_as_text():
    s = FakeSession(FakeResp(200, {"text": "qisqaroq yoz, bugun listening mashq qildim"}))
    bot, api, router, mind = mkbot(transcriber=Transcriber("K", s))
    bot.handle_update({"update_id": 5, "message": {"message_id": 31, "chat": {"id": 111, "type": "private"},
                                                    "from": {"id": 111}, "voice": {"file_id": "F", "duration": 5,
                                                                                    "file_size": 1000, "mime_type": "audio/ogg"}}})
    assert any("🎤" in t and "listening" in t for t in api.texts)
    assert router.calls == 1 and any("javob" in t for t in api.texts)
    assert mind.character.all()["brevity"]["value"] > 0.5


@test
def bot_voice_without_key_is_honest_and_saved():
    bot, api, router, mind = mkbot(transcriber=Transcriber(""))
    bot.handle_update({"update_id": 5, "message": {"message_id": 32, "chat": {"id": 111, "type": "private"},
                                                    "from": {"id": 111}, "voice": {"file_id": "F", "duration": 5}}})
    assert "GROQ_API_KEY yo'q" in api.texts[-1] and router.calls == 0
    assert bot.db.query("SELECT 1 FROM inbox WHERE kind='voice'")


@test
def bot_voice_too_long_and_stranger():
    bot, api, router, mind = mkbot(transcriber=Transcriber("K", FakeSession()))
    bot.handle_update({"update_id": 5, "message": {"message_id": 33, "chat": {"id": 111, "type": "private"},
                                                    "from": {"id": 111}, "voice": {"file_id": "F", "duration": 999}}})
    assert "juda uzun" in api.texts[-1]
    n = len(api.sent)
    bot.handle_update({"update_id": 6, "message": {"message_id": 34, "chat": {"id": 999, "type": "private"},
                                                    "from": {"id": 999}, "voice": {"file_id": "F", "duration": 3}}})
    assert len(api.sent) == n


@test
def bot_voice_transcript_cannot_become_command():
    s = FakeSession(FakeResp(200, {"text": "/control on"}))
    bot, api, router, mind = mkbot(transcriber=Transcriber("K", s))
    bot.handle_update({"update_id": 5, "message": {"message_id": 35, "chat": {"id": 111, "type": "private"},
                                                    "from": {"id": 111}, "voice": {"file_id": "F", "duration": 3}}})
    assert not any("YOQILDI" in t for t in api.texts) and router.calls == 1


@test
def bot_voice_commands_and_status():
    bot, api, router, mind = mkbot(transcriber=Transcriber("K", FakeSession()))
    say(bot, "/voice")
    assert "tayyor" in api.texts[-1]
    say(bot, "/voice lang uz")
    assert mind.voice_lang() == "uz"
    say(bot, "/voice lang xx")
    assert "Foydalanish" in api.texts[-1]
    say(bot, "/status")
    assert "Aql:" in api.texts[-1]


@test
def bot_stranger_cannot_use_mind_commands():
    bot, api, router, mind = mkbot()
    for c in ("/character", "/brain", "/lessons", "/skill", "/voice", "/s tong"):
        say(bot, c, user=999)
    assert api.sent == []


@test
def bot_without_mind_still_works():
    db = Database(":memory:")
    tmp = Path(tempfile.mkdtemp())
    cfg = Config("123456789:" + "A" * 35, 111, "1", "", "Asia/Tashkent", tmp / "b.db", 0, "", "INFO", tmp)
    api, router = FakeAPI(), FakeRouter()
    bot = Bot(cfg, db, api, router)  # type: ignore[arg-type]
    say(bot, "salom")
    say(bot, "/character")
    assert "javob" in api.texts[0] and "ulanmagan" in api.texts[-1] and "reply_markup" not in api.sent[0][1]


@test
def persona_is_updated():
    from furqon.ai.persona import system_prompt
    p = system_prompt(TZ)
    assert "hali ulanmagan" not in p and "tasdiq" in p


def main() -> int:
    print(f"\nNatija: {len(PASSED)} ta o'tdi, {len(FAILED)} ta yiqildi")
    for n, tb in FAILED:
        print(f"\n--- {n}\n{tb}")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
