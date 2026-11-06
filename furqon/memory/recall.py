"""Xotirani AI system prompt'iga qisqa kontekst sifatida tayyorlash."""
from __future__ import annotations

from .store import MemoryStore


def build_context(store: MemoryStore, max_chars: int = 1500) -> str:
    parts: list[str] = []
    facts = store.list_facts(12)
    if facts:
        parts.append("Ega haqida bilganlaring:\n" + "\n".join(f"- {f['text']}" for f in facts))
    res = store.list_results(4)
    if res:
        lines = []
        for r in res:
            sc = f"{r['score']:g}/{r['max_score']:g}" if r["score"] is not None and r["max_score"] else (
                f"{r['score']:g}" if r["score"] is not None else "")
            bd = f"Band {r['band']:g}" if r["band"] is not None else ""
            lines.append("- " + " ".join(x for x in (r["exam"], r["section"], sc, bd, r["taken_on"]) if x))
        parts.append("Oxirgi natijalari:\n" + "\n".join(lines))
    mis = store.list_mistakes(4)
    if mis:
        parts.append("Takrorlanadigan xatolari:\n" + "\n".join(
            f"- ({m['times']}x) " + (f"{m['wrong']} -> {m['right']}" if m["wrong"] else m["note"]) for m in mis))
    voc = store.list_vocab("learning", 10)
    if voc:
        parts.append("Hozir yodlayotgan so'zlari: " + ", ".join(
            v["word"] + (f" ({v['meaning']})" if v["meaning"] else "") for v in voc))
    if not parts:
        return ""
    head = ("XOTIRA (haqiqiy saqlangan ma'lumot). Tabiiy ishlat: maslahat va motivatsiyani shunga moslashtir. "
            "Ro'yxatni qayta sanab berma, saqlanmagan narsani 'eslab qoldim' dema.\n")
    text = head + "\n".join(parts)
    return text if len(text) <= max_chars else text[:max_chars].rsplit("\n", 1)[0]
