"""Gemini Live: jonli ovoz + ko'rish (kamera/ekran) + FURQON vositalari.

API kalit FAQAT serverda qoladi. Mijoz (veb /app yoki Android WebView) qisqa muddatli bir martalik token oladi va
to'g'ridan-to'g'ri Google'ga WebSocket orqali ulanadi. Vositalar (vazifa qo'shish va h.k.) serverda bajariladi.
"""
from __future__ import annotations

import logging
import re
from datetime import UTC, datetime, timedelta

import requests

from .ai.persona import system_prompt

log = logging.getLogger("furqon.live")

DEFAULT_MODEL = "gemini-3.8-live"
TOKEN_URL = "https://generativelanguage.googleapis.com/v1beta/auth_tokens"
WS_URL = ("wss://generativelanguage.googleapis.com/ws/"
          "google.ai.generativelanguage.v1beta.GenerativeService.BidiGenerateContentConstrained")
VOICE = "Puck"

LIVE_RULES = (
    "\nJONLI OVOZ REJIMI: hozir egang bilan ovozda gaplashyapsan. Qisqa, tabiiy, jonli gapir (1-3 gap), ro'yxat va belgilarni "
    "o'qima. Egang o'zbekcha gapirsa o'zbekcha, inglizcha gapirsa inglizcha javob ber (IELTS mashqi bo'lsa ingliz tilida). "
    "Kamera yoki ekran tasviri kelsa, ko'rganingni aniq tasvirla va savolga javob ber; ko'rmasang, uydirma. "
    "Egasi reja, vaqt yoki fakt aytsa, save_note bilan yoz. Vositalar: vazifa qo'shish/bajarish, kun rejasi, Discipline hisoboti, IELTS natijalari, lug'at — FAQAT egasining "
    "akkaunti. Vositani chaqirsang, natijasini ayt; vosita xato qaytarsa, shuni halol ayt, «bajardim» dema. "
    "O'chirish yoki qaytarib bo'lmaydigan ish bo'lsa, avval ovoz bilan tasdiqlat. "
    "TELEFONNI BOSHQARISH: egasi boshqa qurilmasida biror ish qilishni so'rasa (masalan «telefonimda YouTube'dan AI haqida podcast qo'y»), "
    "avval list_phones; keyin BIR MARTA «Telefonda YouTube ochib, AI podcast qidiraymi?» deb tasdiqlat va «ha» desa, boshqa so'ramasdan bajar. "
    "Agar list_phones «ishonch oynasi ochiq» desa — umuman so'rama, darhol bajar. Murakkab ish bo'lsa (ilova ichida qidirish, video qo'yish) — BITTA phone_task(goal) chaqir, u o'zi bajaradi. Qo'lda qadamlar uchun: phone_do(ui_snapshot) bilan ekranni o'qi, "
    "raqamlangan elementdan tanlab ui_click/ui_type/ui_scroll qil, har qadamdan keyin yana ui_snapshot qil. Ishonch oynasi yopiq bo'lsa ui_* ishlamaydi — "
    "shuni halol ayt va telefonda FURQON > Sozlamalar > Ishonch oynasini yoqishni so'ra. Natijani UYDIRMA: telefon «done» demaguncha «bajardim» dema."
)


def _decl(name: str, desc: str, props: dict | None = None, required: list[str] | None = None) -> dict:
    d = {"name": name, "description": desc}
    if props:
        d["parameters"] = {"type": "OBJECT", "properties": props, "required": required or []}
    return d


S = {"type": "STRING"}
TOOLS = [{"functionDeclarations": [
    _decl("get_tasks", "Discipline'dagi vazifalar ro'yxati (bajarilgan va bajarilmagan).",
          {"date": {"type": "STRING", "description": "YYYY-MM-DD, bo'sh = bugun"}}),
    _decl("add_task", "Discipline'ga yangi vazifa qo'shish.",
          {"title": S, "date": {"type": "STRING", "description": "YYYY-MM-DD, bo'sh = bugun"},
           "start_time": {"type": "STRING", "description": "HH:MM"}, "duration_min": {"type": "INTEGER"}}, ["title"]),
    _decl("complete_task", "Vazifani bajarilgan deb belgilash (id get_tasks'dan).", {"task_id": {"type": "INTEGER"}}, ["task_id"]),
    _decl("discipline_report", "Discipline hisoboti: oxirgi kunlarda nimalar bajarildi/bajarilmadi.",
          {"days": {"type": "INTEGER", "description": "1-60, odatda 7"}}),
    _decl("ielts_results", "Grow Up: oxirgi IELTS Reading/Listening natijalari va mashqlar."),
    _decl("record_ielts_result", "Real test natijasini Grow Up'ga yozish.",
          {"skill": {"type": "STRING", "description": "Reading|Listening|Writing|Speaking|Full"},
           "score": {"type": "NUMBER"}, "band": {"type": "NUMBER"}}, ["skill", "score"]),
    _decl("save_note", "Egasi aytgan muhim narsani (reja, vaqt, fakt, va'da) xotiraga yozib qo'yish. "
                       "Masalan: «12:30 da writing qilaman».", {"text": S}, ["text"]),
    _decl("growup_status", "Grow Up holati: so'zlar soni, takrorlash kerakligi, streak."),
    _decl("list_phones", "Egasining ulangan telefon/planshetlari va har birida ishonch oynasi ochiq-yopiqligi."),
    _decl("make_document", "PowerPoint (pptx), Word (docx), Excel (xlsx) yoki PDF fayl tuzib beradi; havola chatga tushadi.",
          {"kind": {"type": "STRING", "description": "pptx | docx | xlsx | pdf"},
           "request": {"type": "STRING", "description": "nima haqida, nechta slayd/bo'lim, qaysi til"}}, ["kind", "request"]),
    _decl("phone_task", "Boshqa qurilmada murakkab ishni o'zi bajaradi (masalan «YouTube'da AI haqida podcast qo'y»). "
                        "Faqat ishonch oynasi ochiq qurilmada. Natija matnini aytib ber.",
          {"goal": {"type": "STRING", "description": "maqsad, o'zbekcha to'liq gap"}, "device": {"type": "STRING"}}, ["goal"]),
    _decl("phone_open", "Boshqa qurilmada ilova yoki havola ochish.",
          {"device": {"type": "STRING", "description": "qurilma nomi yoki raqami; bitta bo'lsa bo'sh"},
           "app": {"type": "STRING", "description": "ilova nomi, masalan YouTube"},
           "url": {"type": "STRING", "description": "https havola"}}),
    _decl("phone_do", "Boshqa qurilmada harakat: ui_snapshot (ekranni o'qish), ui_click (index yoki text), ui_type (text, submit), "
                      "ui_scroll (dir up|down), ui_tap (x,y), ui_swipe (x1,y1,x2,y2), volume (level 0-100; bo'sh = holat), flashlight (on), battery, home, back, status, screenshot. "
                      "Hammasi faqat ishonch oynasida.",
          {"device": {"type": "STRING"}, "action": {"type": "STRING"}, "index": {"type": "INTEGER"},
           "text": {"type": "STRING"}, "dir": {"type": "STRING"}, "submit": {"type": "BOOLEAN"},
           "x": {"type": "INTEGER"}, "y": {"type": "INTEGER"}, "x1": {"type": "INTEGER"}, "y1": {"type": "INTEGER"},
           "x2": {"type": "INTEGER"}, "y2": {"type": "INTEGER"}, "level": {"type": "INTEGER"}, "on": {"type": "BOOLEAN"}}, ["action"]),
]}]


def gemini_key(router) -> str:
    for p in getattr(router, "providers", []) or []:
        if p.name == "gemini" and p.has_key:
            return p.key
    return ""


def mint_token(api_key: str, ttl_min: int = 30, session=None) -> str:
    """Bir martalik token: 1 ta sessiya, 1 daqiqa ichida boshlanishi shart. Kalit mijozga HECH QACHON chiqmaydi."""
    now = datetime.now(UTC)
    body = {"uses": 1,
            "expireTime": (now + timedelta(minutes=ttl_min)).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "newSessionExpireTime": (now + timedelta(minutes=1)).strftime("%Y-%m-%dT%H:%M:%SZ")}
    r = (session or requests).post(TOKEN_URL, json=body, timeout=15,
                                   headers={"x-goog-api-key": api_key, "Content-Type": "application/json"})
    if r.status_code != 200:
        log.warning("live token HTTP %s", r.status_code)
        raise RuntimeError(f"token_http_{r.status_code}")
    name = (r.json() or {}).get("name", "")
    if not name:
        raise RuntimeError("token_empty")
    return name


def setup_message(model: str, instruction: str) -> dict:
    """Mijoz birinchi bo'lib shuni yuboradi (server tayyorlab beradi: xotira va rejalar ichida)."""
    return {"setup": {
        "model": f"models/{model}",
        "generationConfig": {"responseModalities": ["AUDIO"],
                             "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": VOICE}}}},
        "systemInstruction": {"parts": [{"text": instruction}]},
        "inputAudioTranscription": {}, "outputAudioTranscription": {},
        "tools": TOOLS,
        "sessionResumption": {},
        "contextWindowCompression": {"slidingWindow": {}},
    }}


def build_instruction(bot) -> str:
    base = system_prompt(bot.cfg.tz, bot._mem_extra("")) + LIVE_RULES
    try:   # oxirgi suhbat (matn va ovozli): "12:30 da writing" kabi gaplar keyingi sessiyada ham esda qoladi
        rows = bot.db.conv_recent(bot.owner_id, 16) if bot.owner_id is not None else []
        if rows:
            hist = "\n".join(f"{'Ega' if m['role'] == 'user' else 'FURQON'}: {m['content'][:300]}" for m in rows)
            base += "\n\nOXIRGI SUHBAT (esingda tut, egasi keyin so'rasa shundan javob ber):\n" + hist
    except Exception:  # noqa: BLE001
        log.exception("live: tarix")
    return base


_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_TIME = re.compile(r"^\d{1,2}:\d{2}$")


def _phone_tool(bot, name: str, args: dict) -> dict:
    ctl = getattr(bot, "control", None)
    if ctl is None:
        return {"error": "boshqaruv moduli yo'q"}
    if name == "list_phones":
        devs = ctl.devices()
        if not devs:
            return {"error": "ulangan qurilma yo'q"}
        return {"result": "; ".join(f"{i}) {ctl.label(d)}: {ctl.trust_text(d)}" for i, d in enumerate(devs, 1))}
    hint = str(args.get("device") or "")
    if name == "phone_task":
        from .control import agent
        goal = str(args.get("goal") or "").strip()[:300]
        return {"result": agent.run_goal(bot, goal, hint)} if goal else {"error": "maqsad kerak"}
    if name == "phone_open":
        if args.get("url"):
            action, params = "open_url", {"url": args.get("url")}
        elif args.get("app"):
            action, params = "open_app", {"app": args.get("app")}
        else:
            return {"error": "app yoki url kerak"}
    else:
        action = str(args.get("action") or "")
        params = {k: args[k] for k in ("index", "text", "dir", "submit", "x", "y", "x1", "y1", "x2", "y2", "level", "on") if k in args}
    cid, err = ctl.enqueue(hint, action, params, "agent")
    if cid is None:
        return {"error": err}
    st, text = ctl.wait_result(cid, 22.0 if action == "ui_snapshot" else 18.0)
    if st == "done":
        return {"result": text or "bajarildi"}
    return {"error": f"{st}: {text}" if text else st}


def run_tool(bot, name: str, args: dict) -> dict:
    """Haqiqiy FURQON funksiyalari. Har doim {"result": ...} yoki {"error": ...} qaytaradi."""
    cc = getattr(bot, "connectors", None)
    args = args if isinstance(args, dict) else {}
    try:
        if name == "save_note":
            t = str(args.get("text") or "").strip()
            if not t:
                return {"error": "matn kerak"}
            return {"result": "xotiraga yozildi"} if bot.record_live_turn(t) else {"error": "yozilmadi"}
        if name == "make_document":
            from . import docs
            url, msg = docs.make(bot.cfg.db_path.parent / "files", bot.router, str(args.get("kind", "")).lower(), str(args.get("request", "")))
            if url and bot.owner_id is not None:
                bot.record_live_turn("", f"{msg}\n{url}")
            return {"result": msg + (". Havola chatga yozildi." if url else "")} if url else {"error": msg}
        if name in ("list_phones", "phone_open", "phone_do", "phone_task"):
            return _phone_tool(bot, name, args)
        if cc is None:
            return {"error": "ilovalar moduli yo'q"}
        if name == "get_tasks":
            d = str(args.get("date") or "")
            return {"result": cc.tasks_text(d if _DATE.match(d) else None)}
        if name == "add_task":
            title = str(args.get("title") or "").strip()[:200]
            if not title:
                return {"error": "sarlavha kerak"}
            d, t = str(args.get("date") or ""), str(args.get("start_time") or "")
            dur = args.get("duration_min")
            return {"result": cc.add_task(title, d if _DATE.match(d) else None, t if _TIME.match(t) else None,
                                          int(dur) if isinstance(dur, (int, float)) and 0 < dur <= 1440 else None)}
        if name == "complete_task":
            return {"result": cc.complete_task(int(args.get("task_id")))}
        if name == "discipline_report":
            n = args.get("days")
            return {"result": cc.mirror.discipline_report(int(n) if isinstance(n, (int, float)) else 7)}
        if name == "ielts_results":
            return {"result": cc.mirror.results_text()}
        if name == "record_ielts_result":
            band = args.get("band")
            return {"result": cc.mirror.add_result(str(args.get("skill", "")).capitalize(), float(args.get("score")),
                                                   float(band) if isinstance(band, (int, float)) else None, "ovozli")}
        if name == "growup_status":
            return {"result": cc.aios_text()}
    except (TypeError, ValueError):
        return {"error": "noto'g'ri parametr"}
    except Exception:  # noqa: BLE001
        log.exception("live vosita xatosi: %s", name)
        return {"error": "vosita ishlamadi"}
    return {"error": "noma'lum vosita"}
