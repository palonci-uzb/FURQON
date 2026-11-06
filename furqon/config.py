"""Sozlamalarni .env va muhit o'zgaruvchilaridan o'qish."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from zoneinfo import ZoneInfo

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent


def _int(value: str | None, default: int | None = None) -> int | None:
    if value is None or not value.strip():
        return default
    try:
        return int(value.strip())
    except ValueError:
        return default


@dataclass(frozen=True)
class Config:
    bot_token: str
    owner_id: int | None
    setup_pin: str
    groq_api_key: str
    timezone: str
    db_path: Path
    port: int
    tick_secret: str
    log_level: str
    root: Path = ROOT
    public_url: str = ""
    aios_dir: Path | None = None

    @property
    def tz(self) -> ZoneInfo:
        return ZoneInfo(self.timezone)

    @property
    def export_dir(self) -> Path:
        return self.aios_dir or (self.root / "data" / "aios_export")

    @property
    def log_dir(self) -> Path:
        return self.root / "logs"

    def problems(self) -> list[str]:
        """Ishga tushishga to'sqinlik qiladigan muammolar ro'yxati."""
        out: list[str] = []
        if not self.bot_token:
            out.append("TELEGRAM_BOT_TOKEN bo'sh. .env faylga BotFather tokenini yozing.")
        elif ":" not in self.bot_token:
            out.append("TELEGRAM_BOT_TOKEN noto'g'ri ko'rinadi (':' belgisi yo'q).")
        if self.owner_id is None and not self.setup_pin:
            out.append("OWNER_ID ham, SETUP_PIN ham bo'sh. Bot egasini aniqlab bo'lmaydi.")
        try:
            self.tz
        except Exception:
            out.append(f"TIMEZONE '{self.timezone}' topilmadi.")
        return out


def load_config(env_file: str | os.PathLike | None = None) -> Config:
    path = Path(env_file) if env_file else ROOT / ".env"
    if path.exists():
        load_dotenv(path, override=False)

    db_raw = os.getenv("DB_PATH", "data/furqon.db")
    db_path = Path(db_raw)
    if not db_path.is_absolute():
        db_path = ROOT / db_path

    return Config(
        bot_token=os.getenv("TELEGRAM_BOT_TOKEN", "").strip(),
        owner_id=_int(os.getenv("OWNER_ID")),
        setup_pin=os.getenv("SETUP_PIN", "").strip(),
        groq_api_key=os.getenv("GROQ_API_KEY", "").strip(),
        timezone=os.getenv("TIMEZONE", "Asia/Tashkent").strip() or "Asia/Tashkent",
        db_path=db_path,
        port=_int(os.getenv("PORT"), 8080) or 8080,
        tick_secret=os.getenv("TICK_SECRET", "").strip(),
        log_level=os.getenv("LOG_LEVEL", "INFO").strip().upper() or "INFO",
        aios_dir=(lambda v: (Path(v) if Path(v).is_absolute() else ROOT / v) if v.strip() else None)(
            os.getenv("AIOS_EXPORT_DIR", "")),
        public_url=(os.getenv("PUBLIC_URL") or os.getenv("RENDER_EXTERNAL_URL") or "").strip().rstrip("/"),
    )
