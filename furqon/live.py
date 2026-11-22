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
    "O'chirish yoki qaytarib bo'lmaydigan ish bo'lsa, avval ovoz bilan tasdiqlat."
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
