"""FURQON ko'prigi (AIOS tomoni). AIOS papkasiga qo'yiladi; api_server.py ga apply_aios.py ulaydi.

Marshrutlar (hammasi HMAC imzosi talab qiladi, Telegram initData EMAS):
  GET  /api/furqon/ping          -> {ok, project, version}
  GET  /api/furqon/summary       -> so'zlar soni, takrorlash, streak, XP, zaif joylar
  POST /api/furqon/vocab/add     -> {category, items:[{w,tr,ex,pos,def,hint}]}  (dup='merge': takror yozuv zararsiz)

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
