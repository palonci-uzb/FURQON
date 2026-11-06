"""Matn bilan ishlash: lug'at ro'yxatini ajratish, normallashtirish, oddiy stemming, ibora qidirish."""
from __future__ import annotations

import re
from typing import Iterable

SEPS = [" - ", " – ", " — ", " -- ", " = ", " → ", " -> ", " : ", ": ", "\t", " | ", "– ", "— "]
_POS_RE = re.compile(r"[\(\[]\s*(n|v|adj|adv|prep|conj|pron|phr|noun|verb|adjective|adverb)\.?\s*[\)\]]", re.I)
_WORD_RE = re.compile(r"^[A-Za-z][A-Za-z' \-/]{0,58}[A-Za-z.]?$")
_BULLET_RE = re.compile(r"^\s*(?:\d{1,3}[\.\)]|[-*•▪●◦])\s+")
_TOKEN_RE = re.compile(r"[A-Za-z]+(?:'[a-z]+)?")


def norm(s: str) -> str:
    s = re.sub(r"\s+", " ", (s or "").strip().lower())
    return s.strip(" .,;:!?\"'()[]")


def stem(w: str) -> str:
    """Juda oddiy ingliz stemmeri: making/makes/made emas, lekin shakllarning ko'pini tutadi."""
    w = w.lower()
    if len(w) > 4 and w.endswith("ies"):
        w = w[:-3] + "y"
    elif len(w) > 5 and w.endswith("ing"):
        w = w[:-3]
    elif len(w) > 4 and w.endswith("ed"):
        w = w[:-2]
    elif len(w) > 4 and w.endswith("es"):
        w = w[:-2]
    elif len(w) > 3 and w.endswith("s") and not w.endswith("ss"):
        w = w[:-1]
    if len(w) > 3 and w.endswith("e"):
        w = w[:-1]
    if len(w) > 3 and w[-1] == w[-2] and w[-1] not in "aeiouls":
        w = w[:-1]
    return w


def tokens(text: str) -> list[str]:
    return [stem(t) for t in _TOKEN_RE.findall(text or "")]


def find_phrase(text_tokens: list[str], phrase: str) -> bool:
    """phrase (stemlangan so'zlar ketma-ketligi) matn ichida ketma-ket uchraydimi."""
    p = tokens(phrase)
    if not p:
        return False
    n = len(p)
    return any(text_tokens[i:i + n] == p for i in range(len(text_tokens) - n + 1))


def _split_pair(line: str) -> tuple[str, str] | None:
    # markdown jadval qatori: | word | meaning |
    if line.count("|") >= 2:
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        cells = [c for c in cells if c]
        if len(cells) >= 2 and not set("".join(cells)) <= set("-: "):
            return cells[0], " ".join(cells[1:])
        return None
    best: tuple[int, str] | None = None
    for sep in SEPS:
        i = line.find(sep)
        if i > 0 and (best is None or i < best[0]):
            best = (i, sep)
    if best is None:
        return None
    i, sep = best
    return line[:i].strip(), line[i + len(sep):].strip()


def parse_vocab_lines(text: str) -> list[dict]:
    """Matndan [{'word','meaning','pos'}] ajratadi. Sarlavha, bo'sh va noto'g'ri qatorlar tashlanadi."""
    out: list[dict] = []
    seen: set[str] = set()
    for raw in (text or "").splitlines():
        line = _BULLET_RE.sub("", raw.strip())
        if not line or len(line) > 300:
            continue
        pair = _split_pair(line)
        if not pair:
            continue
        left, meaning = pair
        pos = ""
        m = _POS_RE.search(left)
        if m:
            pos = m.group(1).lower()[:4].rstrip(".")
            left = _POS_RE.sub("", left).strip()
        left = left.strip(" *_`\"")
        meaning = meaning.strip(" *_`")
        if not left or not meaning or len(meaning) > 160:
            continue
        if not _WORD_RE.match(left) or len(left.split()) > 5:
            continue
        key = norm(left)
        if not key or key in seen:
            continue
        seen.add(key)
        out.append({"word": left.strip(" ."), "meaning": meaning, "pos": pos})
    return out


def looks_like_vocab_list(text: str) -> bool:
    lines = [l for l in (text or "").splitlines() if l.strip()]
    if len(lines) < 3:
        return False
    pairs = parse_vocab_lines(text)
    return len(pairs) >= 3 and len(pairs) >= 0.6 * len(lines)


SECRET_RES = [
    re.compile(r"(?<!\d)\d{6,12}:[A-Za-z0-9_-]{30,}"),        # Telegram bot token
    re.compile(r"\b(?:gsk|sk|AIza|ghp|xox[bp])[-_A-Za-z0-9]{16,}"),   # API kalitlari
    re.compile(r"(?<!\d)(?:\d[ -]?){13,19}(?!\d)"),            # karta raqami ko'rinishi
    re.compile(r"(?i)\b(?:parol|password|pin|token|kalit)\b\s*[:=]\s*\S+"),
]


def has_secret(text: str) -> bool:
    return any(r.search(text or "") for r in SECRET_RES)


def clip(s: object, n: int) -> str:
    s = re.sub(r"\s+", " ", str(s if s is not None else "")).strip()
    return s[:n]


def uniq(seq: Iterable[str]) -> list[str]:
    seen, out = set(), []
    for x in seq:
        k = norm(x)
        if k and k not in seen:
            seen.add(k)
            out.append(x)
    return out
