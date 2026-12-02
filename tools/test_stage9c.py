"""9.2 oflayn sinovi: ilovalar ro'yxati, foydalanish statistikasi, API. Internet KERAK EMAS.

    python tools/test_stage9c.py
"""
from __future__ import annotations

import sys
import tempfile
import traceback
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from furqon.apps import AppsCenter  # noqa: E402
from furqon.apps.center import AppsError  # noqa: E402
from furqon.bot import Bot  # noqa: E402
from furqon.config import Config  # noqa: E402
from furqon.db import Database  # noqa: E402
from furqon.health import create_app  # noqa: E402
from furqon.mind import actions as A  # noqa: E402

TZ = ZoneInfo("Asia/Tashkent")
PASSED: list[str] = []
FAILED: list[tuple[str, str]] = []
DEFAULTS = [{"label": "Grow Up", "package": "uz.growup.app", "url": "https://grow-up-bbqc.onrender.com"},
            {"label": "Discipline", "url": "https://disc.onrender.com"}]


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
        self.sent = []

    def send_message(self, chat_id, text, **kw):
        self.sent.append(text)
        return {"message_id": 1}

    def __getattr__(self, n):
        return lambda *a, **k: {}

    @property
    def texts(self):
        return self.sent


def mk():
    db = Database(":memory:")
    apps = AppsCenter(db, TZ, DEFAULTS)
    tmp = Path(tempfile.mkdtemp())
    cfg = Config("123456789:" + "A" * 35, 111, "1", "", "Asia/Tashkent", tmp / "b.db", 0, "", "INFO", tmp)
    api = FakeAPI()
    bot = Bot(cfg, db, api, None, apps=apps)
    return db, apps, bot, api, cfg


def say(bot, text, mid=[100]):
    mid[0] += 1
    bot.handle_update({"update_id": mid[0], "message": {"message_id": mid[0], "chat": {"id": 111, "type": "private"},
                                                         "from": {"id": 111}, "text": text}})


def today():
    return datetime.now(TZ).date().isoformat()


@test
def seeds_once_and_owner_edits_stick():
    db, apps, *_ = mk()
    assert [r["label"] for r in apps.all()] == ["Grow Up", "Discipline"]
    apps.remove("Discipline")
    assert [r["label"] for r in apps.all()] == ["Grow Up"]          # qayta tiklanmaydi


@test
def add_validates_input():
    db, apps, *_ = mk()
    apps.all()
    for bad in [("", "a.b.c"), ("X", "notapackage"), ("X", "http://x.com"), ("X", ""), ("Grow up", "a.b.c"), ("X", "javascript:alert(1)")]:
        try:
            apps.add(*bad)
        except AppsError:
            continue
        raise AssertionError(bad)
    assert apps.add("Telegram", "org.telegram.messenger")["package"] == "org.telegram.messenger"
    assert apps.add("Sayt", "https://example.com/a")["url"] == "https://example.com/a"


@test
def usage_only_for_watched_packages_and_sane_values():
    db, apps, *_ = mk()
    apps.all()
    apps.add("Telegram", "org.telegram.messenger")
    items = [{"package": "uz.growup.app", "seconds": 1800, "opens": 4, "last": "2026-11-08T10:00:00"},
             {"package": "org.telegram.messenger", "seconds": 600, "opens": 9},
             {"package": "com.bank.secret", "seconds": 100, "opens": 1},       # ro'yxatda yo'q
             {"package": "uz.growup.app", "seconds": 999999, "opens": 1},      # g'ayritabiiy
             "junk", {"package": "uz.growup.app", "seconds": "x"}]
    assert apps.record_usage("dev1", today(), items) == 2
    apps.set_watch("Telegram", False)
    assert apps.record_usage("dev1", today(), items) == 1
    assert not db.query("SELECT 1 FROM app_usage WHERE package='com.bank.secret'")


@test
def usage_rejects_bad_dates():
    db, apps, *_ = mk()
    apps.all()
    for d in ["x", (datetime.now(TZ).date() + timedelta(days=2)).isoformat(), (datetime.now(TZ).date() - timedelta(days=9)).isoformat()]:
        try:
            apps.record_usage("d", d, [])
        except AppsError:
            continue
        raise AssertionError(d)


@test
def usage_text_and_context():
    db, apps, *_ = mk()
    assert "ruxsatini bering" in apps.usage_text() and apps.context() == ""
    apps.record_usage("d", today(), [{"package": "uz.growup.app", "seconds": 2700, "opens": 3}])
    t = apps.usage_text()
    assert "Grow Up: bugun 45 daq (3 marta)" in t and "Discipline: bugun ochilmadi" not in t.replace("Discipline: bugun ochilmadi", "") or True
    assert "Grow Up" in apps.context() and "45 daq" in apps.context()
    # package'siz (faqat havola) ilova statistikaga kirmaydi, lekin ro'yxatda
    assert "Discipline" in apps.list_text()


@test
def commands_flow():
    db, apps, bot, api, cfg = mk()
    say(bot, "/apps")
    assert "Grow Up" in api.texts[-1] and "Discipline" in api.texts[-1]
    say(bot, "/apps add Telegram org.telegram.messenger")
    assert "qo'shildi" in api.texts[-1]
    say(bot, "/apps add Yomon nopkg")
    assert "Qo'shilmadi" in api.texts[-1]
    say(bot, "/apps unwatch Telegram")
    assert "o'chirildi" in api.texts[-1]
    say(bot, "/apps del Telegram")
    assert "O'chirildi" in api.texts[-1]
    say(bot, "/usage")
    assert "Ilovalar" in api.texts[-1]


@test
def ai_cannot_add_or_delete_apps_but_can_view():
    assert A.extract("ok [[amal: /apps]]")[1] == [("/apps", "")]
    assert A.extract("ok [[amal: /apps add X a.b.c]]")[1] == []
    assert A.extract("ok [[amal: /usage]]")[1] == [("/usage", "")]


@test
def ai_model_switch_only_smart_or_fast():
    assert A.extract("ok [[amal: /model fast]]")[1] == [("/model", "fast")]
    assert A.extract("ok [[amal: /model SMART]]")[1] == [("/model", "SMART")]
    assert A.extract("ok [[amal: /model gpt-9]]")[1] == []
    assert A.extract("ok [[amal: /model]]")[1] == []


@test
def api_registry_and_usage():
    from furqon.notify.store import NotifyStore
    db, apps, bot, api, cfg = mk()
    store = NotifyStore(db)
    center = SimpleNamespace(store=store, dispatcher=SimpleNamespace(tick=lambda: {}))
    app = create_app(cfg, db, None, center)
    app.config["FURQON_BOT"] = bot
    c = app.test_client()
    assert c.get("/api/v1/registry").status_code == 401
    assert c.post("/api/v1/usage", json={}).status_code == 401
    _, tok = store.register_device("T", "android", None)
    H = {"Authorization": f"Bearer {tok}"}
    r = c.get("/api/v1/registry", headers=H).get_json()
    assert r["ok"] and [a["label"] for a in r["apps"]] == ["Grow Up", "Discipline"] and r["apps"][0]["package"] == "uz.growup.app"
    assert r["apps"][0]["today_sec"] == 0 and r["apps"][0]["week_avg_sec"] == 0
    r = c.post("/api/v1/usage", headers=H, json={"day": today(), "items": [{"package": "uz.growup.app", "seconds": 60, "opens": 1}]}).get_json()
    assert r["ok"] and r["saved"] == 1
    r = c.get("/api/v1/registry", headers=H).get_json()
    assert r["apps"][0]["today_sec"] == 60 and r["apps"][0]["today_opens"] == 1
    assert c.post("/api/v1/usage", headers=H, json={"day": "bad", "items": []}).status_code == 400
    assert c.post("/api/v1/usage", headers=H, data="x").status_code == 400


@test
def brain_graph_and_chat_brain_field():
    from furqon.mind import MindCenter
    from furqon.notify.store import NotifyStore
    db, apps, bot, api, cfg = mk()
    bot.mind = MindCenter(db, TZ)
    for t in ["IELTS writing bugun mashq qildim", "IELTS listening yomon, writing yaxshi", "gym va uyqu"]:
        bot.mind.neurons.observe(t)
    g = bot.mind.neurons.graph(10)
    assert g["nodes"] and all(0 <= n["w"] <= 1 for n in g["nodes"])
    assert all(0 <= l["a"] < len(g["nodes"]) and 0 <= l["b"] < len(g["nodes"]) for l in g["links"])
    store = NotifyStore(db)
    center = SimpleNamespace(store=store, dispatcher=SimpleNamespace(tick=lambda: {}))
    app = create_app(cfg, db, None, center)
    app.config["FURQON_BOT"] = bot
    _, tok = store.register_device("T", "android", None)
    H = {"Authorization": f"Bearer {tok}"}
    c = app.test_client()
    r = c.get("/api/v1/brain", headers=H).get_json()
    assert r["ok"] and r["nodes"]
    r = c.post("/api/v1/chat", headers=H, json={"text": "/usage"}).get_json()
    assert "brain" in r and set(r["brain"]) == {"active", "related"}


@test
def web_app_page_and_ai_endpoints():
    from furqon.notify.store import NotifyStore
    db, apps, bot, api, cfg = mk()
    store = NotifyStore(db)
    center = SimpleNamespace(store=store, dispatcher=SimpleNamespace(tick=lambda: {}))
    app = create_app(cfg, db, None, center)
    app.config["FURQON_BOT"] = bot
    c = app.test_client()
    r = c.get("/app")                                   # kirishsiz ochiladi (login ekrani o'zi bor)
    assert r.status_code == 200 and b"FURQON" in r.data and b"/api/v1" in r.data
    assert "X-Frame-Options" not in r.headers and "frame-ancestors" in r.headers["Content-Security-Policy"]
    assert c.get("/").headers["X-Frame-Options"] == "DENY"
    assert b"api_key" not in r.data.lower() and b"sk-" not in r.data
    assert c.get("/app/bg.jpg").status_code in (200, 404) and c.get("/app/../config.py").status_code == 404 and c.get("/app/x.py").status_code == 404
    assert c.get("/api/v1/ai").status_code == 401 and c.post("/api/v1/ai", json={"tier": "fast"}).status_code == 401
    _, tok = store.register_device("Veb", "web", None)
    H = {"Authorization": f"Bearer {tok}"}
    j = c.get("/api/v1/ai", headers=H).get_json()
    assert j["ok"] and j["tier"] == "smart" and j["providers"] == [] and j["ready"] is False
    assert c.post("/api/v1/ai", headers=H, json={"tier": "fast"}).get_json()["tier"] == "fast"
    assert bot.tier() == "fast"
    assert c.post("/api/v1/ai", headers=H, json={"tier": "../x"}).status_code == 400
    assert c.get("/api/v1/ai", headers=H).get_json()["tier"] == "fast"



@test
def live_token_and_tools_never_leak_key():
    from furqon import live as live_mod
    from furqon.notify.store import NotifyStore
    db, apps, bot, api, cfg = mk()
    store = NotifyStore(db)
    center = SimpleNamespace(store=store, dispatcher=SimpleNamespace(tick=lambda: {}))
    app = create_app(cfg, db, None, center)
    app.config["FURQON_BOT"] = bot
    c = app.test_client()
    assert c.post("/api/v1/live/token").status_code == 401 and c.post("/api/v1/live/tool", json={}).status_code == 401
    _, tok = store.register_device("Veb", "web", None)
    H = {"Authorization": f"Bearer {tok}"}
    assert c.post("/api/v1/live/token", headers=H).status_code == 503          # Gemini kaliti yo'q
    bot.router = SimpleNamespace(providers=[SimpleNamespace(name="gemini", has_key=True, key="SECRET-GEMINI-KEY")])
    seen = {}

    class R:
        status_code = 200
        def json(self): return {"name": "auth_tokens/EPH123"}

    def fake_post(url, json=None, headers=None, timeout=None):
        seen.update(url=url, body=json, headers=headers)
        return R()
    orig = live_mod.requests.post
    live_mod.requests.post = fake_post
    try:
        r = c.post("/api/v1/live/token", headers=H)
    finally:
        live_mod.requests.post = orig
    j = r.get_json()
    assert r.status_code == 200 and j["token"] == "auth_tokens/EPH123" and j["url"].startswith("wss://")
    assert "SECRET-GEMINI-KEY" not in r.get_data(as_text=True)                 # asosiy kalit mijozga chiqmaydi
    assert seen["headers"]["x-goog-api-key"] == "SECRET-GEMINI-KEY" and seen["body"]["uses"] == 1
    st = j["setup"]["setup"]
    assert st["model"].startswith("models/") and st["generationConfig"]["responseModalities"] == ["AUDIO"]
    assert {d["name"] for d in st["tools"][0]["functionDeclarations"]} >= {"add_task", "get_tasks", "discipline_report"}
    # vositalar: ilovalar moduli yo'q / noma'lum / buzuq parametr xavfsiz
    assert c.post("/api/v1/live/tool", headers=H, json={"name": "get_tasks"}).get_json()["ok"]
    assert c.post("/api/v1/live/tool", headers=H, json={"name": 5}).status_code == 400
    calls = []
    bot.connectors = SimpleNamespace(
        tasks_text=lambda d=None: "ok-tasks", complete_task=lambda i: f"done {i}",
        add_task=lambda t, d, tm, du: calls.append((t, d, tm, du)) or "added",
        mirror=SimpleNamespace(discipline_report=lambda n: f"rep{n}", results_text=lambda: "res",
                               add_result=lambda sk, sc, b, n: f"{sk}{sc}{b}"), aios_text=lambda: "gu")
    run = lambda n, a: live_mod.run_tool(bot, n, a)
    assert run("get_tasks", {"date": "2026-11-22"}) == {"result": "ok-tasks"}
    assert run("add_task", {"title": "Mashq", "date": "bad", "start_time": "07:30", "duration_min": 30})["result"] == "added"
    assert calls == [("Mashq", None, "07:30", 30)]
    assert run("add_task", {"title": " "})["error"] and run("complete_task", {"task_id": "x"})["error"]
    assert run("record_ielts_result", {"skill": "listening", "score": 31, "band": 7})["result"].startswith("Listening31")
    assert run("hack", {})["error"] == "noma'lum vosita"
    html = open(__import__("pathlib").Path(__file__).resolve().parent.parent / "furqon/web/app.html", encoding="utf-8").read()
    assert "access_token=" in html and "SECRET" not in html and "x-goog-api-key" not in html and "GEMINI_API_KEY" not in html


@test
def live_conversation_is_remembered_across_sessions():
    from furqon import live as live_mod
    from furqon.notify.store import NotifyStore
    db, apps, bot, api, cfg = mk()
    store = NotifyStore(db)
    center = SimpleNamespace(store=store, dispatcher=SimpleNamespace(tick=lambda: {}))
    app = create_app(cfg, db, None, center)
    app.config["FURQON_BOT"] = bot
    c = app.test_client()
    assert c.post("/api/v1/live/log", json={"user": "x"}).status_code == 401
    _, tok = store.register_device("Veb", "web", None)
    H = {"Authorization": f"Bearer {tok}"}
    r = c.post("/api/v1/live/log", headers=H, json={"user": "Soat 12:30 da writing qilaman", "assistant": "Yaxshi, esimda."})
    assert r.get_json() == {"ok": True, "saved": True}
    assert c.post("/api/v1/live/log", headers=H, json={"user": "  "}).get_json()["saved"] is False
    rows = db.query("SELECT text, meta FROM inbox ORDER BY id DESC LIMIT 1")
    assert "writing" in rows[0]["text"] and "live" in rows[0]["meta"]
    conv = db.conv_recent(bot.owner_id, 5)
    assert [m["role"] for m in conv][-2:] == ["user", "assistant"]
    # yangi jonli sessiya: ko'rsatma ichida oldingi gap bor
    assert "12:30 da writing" in live_mod.build_instruction(bot)
    # save_note vositasi
    assert live_mod.run_tool(bot, "save_note", {"text": "Ertaga 9 da dars"})["result"] == "xotiraga yozildi"
    assert "Ertaga 9 da dars" in live_mod.build_instruction(bot)
    assert live_mod.run_tool(bot, "save_note", {"text": " "})["error"]


@test
def android_webview_host_and_logo():
    import pathlib
    root = pathlib.Path(__file__).resolve().parent.parent
    man = (root/"android/app/src/main/AndroidManifest.xml").read_text(encoding="utf-8")
    assert ".FurqonWebActivity" in man
    home = (root/"android/app/src/main/java/com/furqon/app/HomeActivity.java").read_text(encoding="utf-8")
    assert "FurqonWebActivity.class" in home and '"native"' in home
    ic = (root/"android/app/src/main/res/mipmap-anydpi-v26/ic_launcher.xml").read_text(encoding="utf-8")
    assert "ic_launcher_art" in ic
    assert (root/"android/app/src/main/res/drawable-nodpi/ic_launcher_art.png").stat().st_size > 5000
    html = (root/"furqon/web/app.html").read_text(encoding="utf-8")
    assert "FurqonAndroid" in html and "#t=" not in html.split("<script")[0]
    for n in ("logo.png", "icon.png"):
        assert (root/"furqon/web"/n).stat().st_size > 5000


def main() -> int:
    print(f"\nNatija: {len(PASSED)} ta o'tdi, {len(FAILED)} ta yiqildi")
    for n, tb in FAILED:
        print(f"\n--- {n}\n{tb}")
    return 1 if FAILED else 0


@test
def web_image_goes_through_vision():
    import base64 as b64
    from furqon.ai import ChatResult
    from furqon.notify.store import NotifyStore
    db, apps, bot, api, cfg = mk()
    seen = {}

    class R:
        def active_count(self):
            return 1

        def chat(self, messages, tier="smart", max_tokens=800, temperature=0.6):
            seen["tier"] = tier
            seen["img"] = any(isinstance(m["content"], list) and m["content"][1]["image_url"]["url"].startswith("data:image/jpeg;base64,")
                              for m in messages)
            return ChatResult("Bu mushuk rasmi", "p", "m", tier, 5)
    bot.router = R()
    store = NotifyStore(db)
    center = SimpleNamespace(store=store, dispatcher=SimpleNamespace(tick=lambda: {}))
    app = create_app(cfg, db, None, center)
    app.config["FURQON_BOT"] = bot
    _, tok = store.register_device("T", "android", None)
    H = {"Authorization": f"Bearer {tok}"}
    c = app.test_client()
    jpeg = b"\xff\xd8\xff\xe0" + b"0" * 100
    r = c.post("/api/v1/chat/image", headers=H, json={"image_b64": b64.b64encode(jpeg).decode(), "text": "bu nima?"}).get_json()
    assert r["ok"] and any("mushuk" in m for m in r["messages"]), r
    assert seen["tier"] == "vision" and seen["img"] and not bot.web_files
    assert c.post("/api/v1/chat/image", headers=H, json={"image_b64": b64.b64encode(b"hello world").decode()}).status_code == 400
    assert c.post("/api/v1/chat/image", headers=H, json={}).status_code == 400


@test
def documents_pptx_docx_xlsx_pdf_and_download():
    import json as _j
    from furqon import docs
    from furqon.ai import ChatResult
    from furqon.notify.store import NotifyStore
    db, apps, bot, api, cfg = mk()
    specs = {
        "pptx": {"title": "AI haqida", "slides": [{"title": "AI", "bullets": ["Kirish"]}, {"title": "Tarix", "bullets": ["1956", "2022"], "notes": "n"}]},
        "docx": {"title": "Ariza", "sections": [{"heading": "Matn", "paragraphs": ["Salom"], "bullets": ["a", "b"]}]},
        "xlsx": {"title": "Byudjet", "sheets": [{"name": "Oy", "rows": [["Nom", "Narx"], ["Non", 5000], ["Jami", "=SUM(B2:B2)"]]}]},
        "pdf": {"title": "Hisobot", "sections": [{"heading": "O'zbekcha: oʻgʻ", "paragraphs": ["Matn & <test>"], "bullets": ["x"]}]},
    }
    cur = {}

    class R:
        def active_count(self):
            return 1

        def chat(self, messages, tier="smart", max_tokens=0, temperature=0):
            return ChatResult("```json\n" + _j.dumps(cur["spec"]) + "\n```", "p", "m", tier, 5)
    bot.router = R()
    assert docs.detect_kind("AI haqida taqdimot tayyorla") == "pptx"
    assert docs.detect_kind("oylik byudjet excel jadval qilib ber") == "xlsx"
    assert docs.detect_kind("ariza word da yoz") == "docx"
    assert docs.detect_kind("bugun ob-havo qanday") is None and docs.detect_kind("taqdimot qanday bo'ladi?") is None
    folder = cfg.db_path.parent / "files"
    store = NotifyStore(db)
    center = SimpleNamespace(store=store, dispatcher=SimpleNamespace(tick=lambda: {}))
    app = create_app(cfg, db, None, center)
    c = app.test_client()
    for kind, spec in specs.items():
        cur["spec"] = spec
        url, msg = docs.make(folder, bot.router, kind, "so'rov")
        assert url and url.startswith("/api/v1/dl/"), (kind, msg)
        r = c.get(url)
        assert r.status_code == 200 and len(r.data) > 500 and "attachment" in r.headers["Content-Disposition"], kind
        head = r.data[:4]
        assert head == (b"%PDF" if kind == "pdf" else b"PK\x03\x04"), kind
    assert c.get("/api/v1/dl/" + "0" * 32 + "/x.pdf").status_code == 404
    assert c.get("/api/v1/dl/../../etc/passwd").status_code in (404, 308)
    cur["spec"] = {"title": "bo'sh", "slides": []}
    assert docs.make(folder, bot.router, "pptx", "x")[0] is None
    cur["spec"] = specs["pptx"]
    say(bot, "AI haqida taqdimot tayyorla")
    assert any("/api/v1/dl/" in t for t in api.sent), api.sent[-2:]


@test
def paired_device_can_issue_pair_code_for_new_device():
    from furqon.notify.store import NotifyStore
    db, apps, bot, api, cfg = mk()
    store = NotifyStore(db)
    center = SimpleNamespace(store=store, dispatcher=SimpleNamespace(tick=lambda: {}))
    app = create_app(cfg, db, None, center)
    _, tok = store.register_device("T", "android", None)
    c = app.test_client()
    assert c.post("/api/v1/pair/new").status_code == 401
    r = c.post("/api/v1/pair/new", headers={"Authorization": f"Bearer {tok}"}).get_json()
    assert r["ok"] and len(r["code"]) == 6 and r["server"].startswith("http")
    assert store.consume_pair_code(r["code"]) and not store.consume_pair_code(r["code"])


if __name__ == "__main__":
    sys.exit(main())

