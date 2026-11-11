"""FURQON ko'prigi (AIOS tomoni). AIOS papkasiga qo'yiladi; api_server.py ga apply_aios.py ulaydi.

Marshrutlar (hammasi HMAC imzosi talab qiladi, Telegram initData EMAS):
  GET  /api/furqon/ping          -> {ok, project, version}
  GET  /api/furqon/summary       -> so'zlar soni, takrorlash, streak, XP, zaif joylar
  POST /api/furqon/vocab/add     -> {category, items:[{w,tr,ex,pos,def,hint}]}  (dup='merge': takror yozuv zararsiz)
Kengaytma (v2, hammasi faqat shu foydalanuvchining yozuvi):
  GET    /export                 to'liq nusxa (profil, XP, ko'nikmalar, tarix, xatolar, lug'at) - FURQON zaxirasi uchun
  GET    /history?limit=         mashq/test natijalari (sana, rejim, sarlavha, to'g'ri/jami, %, tur bo'yicha) + ko'nikmalar
  GET    /results                qo'lda kiritilgan natijalar (Reading/Listening/... real test ballari)
  POST   /results                {skill, score, band?, date?, note?}  - real test natijasini yozish
  GET    /vocab                  butun lug'at (kategoriya -> so'zlar, holati bilan)
  PATCH  /vocab                  {cid, wid?, w?, tr?, ex?, hint?, name?}
  DELETE /vocab?cid=&wid=        so'z yoki kategoriya

Xavfsizlik: kalit FURQON_BRIDGE_KEY (>=24 belgi) yo'q bo'lsa ko'prik butunlay O'CHIQ (404).
Foydalanuvchi sarlavhadagi Telegram ID, lekin u albatta access.is_allowed() dan o'tishi shart.
"""
from __future__ import annotations

import json
import os

import access
import aios_memory as M
import vocab

try:
    import furqon_signing as sg
except ImportError:  # pragma: no cover
    sg = None

PREFIX = "/api/furqon/"
VERSION = "1"
_cache = sg.NonceCache() if sg else None


def enabled() -> bool:
    return bool(sg and len(os.environ.get("FURQON_BRIDGE_KEY", "")) >= sg.MIN_KEY_LEN)


def is_bridge_path(path: str) -> bool:
    return path.startswith(PREFIX)


def handle(method: str, target: str, headers, raw: bytes | None):
    """(status, payload) qaytaradi. target - so'rov satri (query bilan). Ko'prik yo'li bo'lmasa None."""
    path = target.split("?", 1)[0]
    if not is_bridge_path(path):
        return None
    if not enabled():
        return 404, {"error": "topilmadi"}
    ok, why, user = sg.verify(os.environ["FURQON_BRIDGE_KEY"], headers, method, target, raw or b"", _cache)
    if not ok:
        print("furqon-bridge rad etildi:", why)
        return 401, {"error": "imzo noto'g'ri"}
    try:
        uid = int(user)
    except ValueError:
        return 400, {"error": "foydalanuvchi noto'g'ri"}
    if not access.is_allowed(uid):
        return 403, {"error": "forbidden"}
    route = path[len(PREFIX):].strip("/")
    try:
        if method == "GET" and route == "ping":
            return 200, {"ok": True, "project": "aios", "version": VERSION}
        if method == "GET" and route == "summary":
            return 200, summary(uid)
        if method == "POST" and route == "vocab/add":
            return vocab_add(uid, raw)
        if method == "GET" and route == "export":
            rec = M.export_user(uid)
            return 200, {"ok": True, "data": rec or {}}
        if method == "GET" and route == "history":
            return 200, history(uid, target)
        if method == "GET" and route == "results":
            return 200, {"ok": True, "results": M.get_user_memory(uid).get("results_log", [])}
        if method == "POST" and route == "results":
            return result_add(uid, raw)
        if method == "GET" and route == "vocab":
            return 200, {"ok": True, "cats": M.get_user_memory(uid).get("vocab_book", {}).get("cats", {})}
        if method == "PATCH" and route == "vocab":
            return vocab_edit(uid, raw)
        if method == "DELETE" and route == "vocab":
            q = _query(target)
            if not q.get("cid"):
                return 400, {"error": "cid kerak"}
            return 200, vocab.delete(uid, q["cid"], q.get("wid") or None)
    except KeyError as e:
        return 404, {"error": str(e).strip("'\"")[:120]}
    except ValueError as e:
        return 400, {"error": str(e)[:160]}
    except Exception as e:  # noqa: BLE001
        print("furqon-bridge xatolik:", repr(e))
        return 500, {"error": "server xatosi"}
    return 404, {"error": "topilmadi"}


def summary(uid: int) -> dict:
    ov = vocab.overview(uid)
    mem = M.get_user_memory(uid)
    gs = mem.get("game_state", {})
    _state, streak = M.get_streak_status(uid)
    weak = [f"{w.get('skill', '?')}" + (f"/{w['question_type']}" if w.get("question_type") else "")
            for w in M.get_weaknesses(uid)[:5]]
    return {"ok": True, "words_total": ov["total"], "mastered": ov["mastered"], "due": ov["due_total"],
            "streak": streak, "xp": gs.get("xp", 0), "level": gs.get("level", 1), "weaknesses": weak,
            "categories": len(ov["cats"])}


def vocab_add(uid: int, raw: bytes | None):
    try:
        data = json.loads((raw or b"{}").decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return 400, {"error": "JSON noto'g'ri"}
    if not isinstance(data, dict):
        return 400, {"error": "JSON noto'g'ri"}
    items = [it for it in (data.get("items") or []) if isinstance(it, dict)]
    if not items:
        return 400, {"error": "items bo'sh"}
    name = str(data.get("category") or "FURQON")[:40]
    res = vocab.save(uid, None, name, items, dup="merge")
    return 200, {"ok": True, "added": res.get("added", 0), "updated": res.get("updated", 0), "cid": res.get("cid")}


def _query(target: str) -> dict:
    from urllib.parse import parse_qsl
    return dict(parse_qsl(target.split("?", 1)[1])) if "?" in target else {}


def _json(raw):
    try:
        d = json.loads((raw or b"{}").decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        raise ValueError("JSON noto'g'ri")
    if not isinstance(d, dict):
        raise ValueError("JSON noto'g'ri")
    return d


def history(uid: int, target: str) -> dict:
    try:
        limit = max(1, min(200, int(_query(target).get("limit", 30))))
    except ValueError:
        limit = 30
    mem = M.get_user_memory(uid)
    hist = list(mem.get("history", []))[-limit:][::-1]
    skills = {k: {"score": v.get("score", 0), "attempts": v.get("attempts", 0)} for k, v in mem.get("skills", {}).items()}
    return {"ok": True, "history": hist, "skills": skills, "weaknesses": mem.get("weaknesses", [])[:10],
            "type_stats": mem.get("type_stats", {}), "mistakes_open": sum(1 for m in mem.get("mistakes", {}).values() if m.get("status") != "mastered")}


SKILLS = ("Reading", "Listening", "Writing", "Speaking", "Full")


def result_add(uid: int, raw):
    d = _json(raw)
    skill = str(d.get("skill", "")).strip().capitalize()
    if skill not in SKILLS:
        raise ValueError("skill: " + ", ".join(SKILLS))
    try:
        score = float(d.get("score"))
    except (TypeError, ValueError):
        raise ValueError("score raqam bo'lsin")
    band = d.get("band")
    if band is not None:
        band = float(band)
        if not 0 <= band <= 9:
            raise ValueError("band 0-9")
    date = str(d.get("date") or M.today_str())[:10]
    rec = {"skill": skill, "score": score, "band": band, "date": date, "note": str(d.get("note") or "")[:200],
           "source": "furqon", "ts": int(M.now().timestamp())}
    with M.user_txn(uid) as mem:
        log = mem.setdefault("results_log", [])
        if not any(r.get("skill") == skill and r.get("date") == date and r.get("score") == score for r in log):
            log.append(rec)
        mem["results_log"] = log[-500:]
    return 200, {"ok": True, "result": rec}


def vocab_edit(uid: int, raw):
    d = _json(raw)
    cid = d.pop("cid", None)
    if not cid:
        raise ValueError("cid kerak")
    wid = d.pop("wid", None)
    return 200, vocab.edit(uid, cid, wid, **{k: d.get(k) for k in ("w", "tr", "ex", "hint", "name")})
