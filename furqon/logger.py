"""Jurnal: konsolga va logs/furqon.log fayliga. Tokenlar yashiriladi."""
from __future__ import annotations

import logging
import re
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

_TOKEN_RE = re.compile(r"(?<!\d)\d{6,12}:[A-Za-z0-9_-]{30,}")
_GROQ_RE = re.compile(r"\bgsk_[A-Za-z0-9]{20,}\b")


def mask_secrets(text: str) -> str:
    text = _TOKEN_RE.sub("<bot-token>", text)
    return _GROQ_RE.sub("<groq-key>", text)


class _MaskFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        try:
            record.msg = mask_secrets(record.getMessage())
            record.args = ()
        except Exception:
            pass
        return True


def setup_logging(log_dir: Path, level: str = "INFO") -> logging.Logger:
    logger = logging.getLogger("furqon")
    if logger.handlers:
        return logger
    logger.setLevel(getattr(logging, level, logging.INFO))
    fmt = logging.Formatter("%(asctime)s | %(levelname)-7s | %(name)s | %(message)s", "%Y-%m-%d %H:%M:%S")

    console = logging.StreamHandler(sys.stdout)
    console.setFormatter(fmt)
    console.addFilter(_MaskFilter())
    logger.addHandler(console)

    try:
        log_dir.mkdir(parents=True, exist_ok=True)
        fh = RotatingFileHandler(log_dir / "furqon.log", maxBytes=1_000_000, backupCount=3, encoding="utf-8")
        fh.setFormatter(fmt)
        fh.addFilter(_MaskFilter())
        logger.addHandler(fh)
    except OSError:
        logger.warning("Jurnal fayli ochilmadi, faqat konsolga yoziladi.")

    logger.propagate = False
    return logger
