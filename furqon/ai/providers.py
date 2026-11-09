"""providers.yaml ni o'qish."""
from __future__ import annotations

import logging
import os
from dataclasses import dataclass, field
from pathlib import Path

import yaml

log = logging.getLogger("furqon.ai")

TIERS = ("fast", "smart", "vision", "stt")


@dataclass
class Provider:
    name: str
    base_url: str
    key: str
    models: dict[str, str]
    timeout: float = 30.0
    key_env: str = ""
    extra_headers: dict[str, str] = field(default_factory=dict)
    # "Fikrlovchi" modellar (gpt-oss, Gemini 3.x) javobdan oldin ichki fikrlashga ham token sarflaydi.
    # Savol uchun max_tokens juda kichik bo'lsa javob bo'sh qolmasligi uchun eng kam chegara.
    min_tokens: int = 0

    @property
    def has_key(self) -> bool:
        return bool(self.key)

    def model_for(self, tier: str) -> str | None:
        return self.models.get(tier)


@dataclass
class Settings:
    strategy: str = "priority"
    budget_seconds: float = 45.0
    max_attempts: int = 8


def load_providers(path: Path | str, environ: dict | None = None) -> tuple[list[Provider], Settings]:
    env = environ if environ is not None else os.environ
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    s = data.get("settings") or {}
    settings = Settings(
        strategy=str(s.get("strategy", "priority")),
        budget_seconds=float(s.get("budget_seconds", 45)),
        max_attempts=int(s.get("max_attempts", 8)),
    )
    if settings.strategy not in ("priority", "round_robin"):
        raise ValueError("settings.strategy: 'priority' yoki 'round_robin' bo'lishi kerak")

    out: list[Provider] = []
    seen: set[str] = set()
    for i, p in enumerate(data.get("providers") or []):
        name = str(p.get("name", "")).strip()
        if not name or not p.get("base_url") or not isinstance(p.get("models"), dict):
            raise ValueError(f"providers[{i}]: name, base_url va models majburiy")
        if name in seen:
            raise ValueError(f"provayder nomi takrorlangan: {name}")
        seen.add(name)
        models = {k: str(v) for k, v in p["models"].items() if k in TIERS and v}
        key_env = str(p.get("key_env", "")).strip()
        out.append(Provider(
            name=name,
            base_url=str(p["base_url"]).rstrip("/"),
            key=(env.get(key_env, "") or "").strip() if key_env else "",
            models=models,
            timeout=float(p.get("timeout", 30)),
            key_env=key_env,
            extra_headers={str(k): str(v) for k, v in (p.get("headers") or {}).items()},
            min_tokens=int(p.get("min_tokens", 0) or 0),
        ))
    active = [p.name for p in out if p.has_key]
    log.info("AI provayderlar: %d ta, kaliti borlari: %s", len(out), ", ".join(active) or "yo'q")
    return out, settings
