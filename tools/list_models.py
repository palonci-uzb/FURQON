"""Kaliti bor provayderlarda qaysi modellar borligini ko'rsatadi va providers.yaml'dagilarni tekshiradi.

    python tools/list_models.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import requests  # noqa: E402

from furqon.ai import load_providers  # noqa: E402
from furqon.config import load_config  # noqa: E402


def main() -> int:
    cfg = load_config()
    providers, _ = load_providers(cfg.root / "providers.yaml")
    bad = 0
    for p in providers:
        if not p.has_key:
            print(f"-  {p.name}: kalit yo'q ({p.key_env}), o'tkazib yuborildi")
            continue
        try:
            r = requests.get(f"{p.base_url}/models", headers={"Authorization": f"Bearer {p.key}"}, timeout=20)
            if r.status_code != 200:
                print(f"!  {p.name}: HTTP {r.status_code}")
                bad += 1
                continue
            data = r.json()
            items = data.get("data", data) if isinstance(data, dict) else data
            ids = {(m.get("id") or m.get("name", "")).replace("models/", "") for m in items if isinstance(m, dict)}
        except Exception as e:  # noqa: BLE001
            print(f"!  {p.name}: {type(e).__name__}")
            bad += 1
            continue
        print(f"OK {p.name}: {len(ids)} ta model")
        for tier, model in p.models.items():
            mark = "OK " if model in ids else "YO'Q"
            if mark == "YO'Q":
                bad += 1
            print(f"     {tier:<7} {mark}  {model}")
        if any(m not in ids for m in p.models.values()):
            print("     mavjudlaridan namuna:", ", ".join(sorted(ids)[:8]))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
