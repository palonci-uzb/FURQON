"""Oddiy o'zbekcha gaplardan buyruq ajratish. Qoidaga asoslangan (AI EMAS): faqat egasining O'Z xabari
shu yerdan o'tadi, AI javobi, fayl yoki rasm ichidagi matn hech qachon buyruqqa aylanmaydi."""
from __future__ import annotations

import re

_APOS = str.maketrans({"ʻ": "'", "ʼ": "'", "‘": "'", "’": "'", "`": "'"})     # o‘, g‘ kabi turli apostroflar
_URL = re.compile(r"https://[^\s<>\"']+", re.I)
_OPEN = r"(?:och(?:ib)?(?:\s+(?:ber|qo['`‘’]?y|yubor))?|ko['`‘’]?rsat|ishga\s+tushir)"
_OPEN_APP = r"(?:och(?:ib)?(?:\s+(?:ber|qo['`‘’]?y|yubor))?|ishga\s+tushir)"
_DEVICE_WORDS = r"(?:(?:birinchi|ikkinchi|uchinchi|asosiy|boshqa|mening|eski|yangi)\s+)*telefon(?:im)?(?:da|ga|ni|dagi)?"
_SHOT = re.compile(r"\b(?:skrinshot|screenshot|ekran\s+rasm\w*|ekran(?:ni|ini)?\s+(?:rasm\w*|ko['`‘’]?rsat))", re.I)
_STATUS = re.compile(r"\b(?:telefon\w*\s+(?:holat\w*|batareya\w*|zaryad\w*)|batareya\w*|zaryad\w*\s+(?:necha|qancha))", re.I)
_MAPS = re.compile(rf"^(?:(?:google\s+)?(?:xarita|maps|karta)\w*\s+(?:da|dan)?\s*)?(?P<q>.+?)\s+(?:ni|ga)?\s*(?:xaritada|mapsda|maps(?:ni)?)\s*{_OPEN}$", re.I)
_MAPS2 = re.compile(rf"^(?:(?:google\s+)?(?:xarita|maps)\w*)\s+(?P<q>.+?)\s*(?:ni|ga)?\s*{_OPEN}$", re.I)
_APP = re.compile(rf"^(?:{_DEVICE_WORDS}\s+)?(?:(?:open)\s+)?(?P<a>[\w .'\-]{{2,30}}?)\s*(?:ilovasi\w*)?\s*(?:ni|ga)?\s*{_OPEN_APP}$", re.I | re.U)
_ALT_OPEN = re.compile(r"^open\s+(?P<a>[\w .'\-]{2,30})$", re.I)
_STOP_APPS = {"telefon", "ilova", "bu", "buni", "uni", "hamma", "hammasini", "menga", "sahifa", "fayl", "rasm", "lug'at", "lugat"}


def _strip_device(t: str) -> tuple[str, str]:
    """('matn', 'qurilma_ishorasi'): '... ikkinchi telefonda' kabi bo'lakni ajratadi."""
    m = re.search(r"\b(birinchi|ikkinchi|uchinchi|asosiy|eski|yangi)\s+telefon\w*", t, re.I)
    hint = ""
    if m:
        hint = {"birinchi": "1", "ikkinchi": "2", "uchinchi": "3"}.get(m.group(1).lower(), m.group(1).lower())
        t = (t[:m.start()] + t[m.end():])
    else:
        t = re.sub(r"\btelefon\w*", " ", t, flags=re.I)
    return " ".join(t.split()), hint


def parse_intent(text: str) -> dict | None:
    """{'action','params','device'} yoki None. Faqat qisqa (<=140 belgi) xabarlar."""
    t = " ".join((text or "").translate(_APOS).split())
    t = t.strip(" ,.!?;:…\"«»")          # ovozdan kelgan matn oxirida nuqta bo'lishi mumkin
    if not t or len(t) > 140 or t.startswith("/"):
        return None
    low = t.lower()
    cleaned, hint = _strip_device(t)
    if _SHOT.search(low):
        return {"action": "screenshot", "params": {}, "device": hint}
    if _STATUS.search(low):
        return {"action": "status", "params": {}, "device": hint}
    m = _URL.search(t)
    if m and re.search(_OPEN, low):
        return {"action": "open_url", "params": {"url": m.group(0).rstrip(".,)")}, "device": hint}
    for rx in (_MAPS, _MAPS2):
        m = rx.match(cleaned)
        if m:
            q = m.group("q").strip(" ,.")
            if q and q.lower() not in _STOP_APPS:
                return {"action": "open_maps", "params": {"query": q}, "device": hint}
    m = _ALT_OPEN.match(cleaned) or _APP.match(cleaned)
    if m:
        app = m.group("a").strip(" .")
        if app and app.lower() not in _STOP_APPS and len(app.split()) <= 3:
            return {"action": "open_app", "params": {"app": app}, "device": hint}
    return None
