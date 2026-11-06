"""AIOS uchun eksport: vocab.json, vocab.csv, vocab.md (atomik yoziladi)."""
from __future__ import annotations

import csv
import io
import json
import os
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

from .store import MemoryStore

UTC = timezone.utc
FIELDS = ["word", "pos", "meaning", "example", "topic", "status", "box", "added", "seen", "used"]


def _rows(store: MemoryStore) -> list[dict]:
    out = []
    for r in store.db.query("SELECT * FROM vocab ORDER BY topic, id"):
        out.append({"word": r["word"], "pos": r["pos"], "meaning": r["meaning"], "example": r["example"],
                    "topic": r["topic"], "status": r["status"], "box": r["box"], "added": r["added_ts"],
                    "seen": r["seen"], "used": r["used"]})
    return out


def _atomic(path: Path, data: str) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(data, encoding="utf-8", newline="\n")
    os.replace(tmp, path)


def export_vocab(store: MemoryStore, folder: Path) -> dict[str, Path]:
    folder.mkdir(parents=True, exist_ok=True)
    rows = _rows(store)
    now = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    _atomic(folder / "vocab.json", json.dumps({"exported": now, "count": len(rows), "words": rows},
                                              ensure_ascii=False, indent=2))
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=FIELDS)
    w.writeheader()
    w.writerows(rows)
    _atomic(folder / "vocab.csv", "﻿" + buf.getvalue())     # BOM: Excel o'zbekcha belgilarni to'g'ri ochadi
    groups: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        groups[r["topic"] or "Boshqa"].append(r)
    md = [f"# FURQON lug'ati ({len(rows)} ta so'z)", f"Eksport: {now}", ""]
    for topic, items in groups.items():
        md.append(f"## {topic}")
        for r in items:
            pos = f" ({r['pos']})" if r["pos"] else ""
            line = f"- **{r['word']}**{pos}: {r['meaning']}"
            if r["example"]:
                line += f"  \n  _{r['example']}_"
            md.append(line)
        md.append("")
    _atomic(folder / "vocab.md", "\n".join(md))
    return {"json": folder / "vocab.json", "csv": folder / "vocab.csv", "md": folder / "vocab.md"}
