"""Zaxira: kunlik avtomatik nusxa (siqilgan), Telegram va GitHub'ga yuborish, tekshirib tiklash."""
from __future__ import annotations

import gzip
import logging
import sqlite3
import tempfile
from datetime import datetime
from pathlib import Path

log = logging.getLogger("furqon.backup")
MAX_BYTES = 45_000_000          # Telegram bot yuklash chegarasi 50 MB
MUST_HAVE = {"settings", "events"}


class BackupError(ValueError):
    pass


class BackupCenter:
    def __init__(self, db, cfg, tz, send_doc=None, github=None, keep: int = 7, hour: int = 3, minute: int = 30):
        self.db, self.cfg, self.tz, self.send_doc, self.github = db, cfg, tz, send_doc, github
        self.keep, self.hour, self.minute = keep, hour, minute

    @property
    def dir(self) -> Path:
        return self.cfg.db_path.parent / "backups"

    # ---------- yaratish ----------
    def make(self, prefix: str = "furqon") -> Path:
        stamp = datetime.now(self.tz).strftime("%Y%m%d_%H%M%S")
        self.dir.mkdir(parents=True, exist_ok=True)
        raw = self.dir / f"{prefix}_{stamp}.db"
        self.db.backup_to(raw)
        gz = raw.with_suffix(".db.gz")
        with open(raw, "rb") as f, gzip.open(gz, "wb", compresslevel=6) as g:
            while chunk := f.read(1 << 20):
                g.write(chunk)
        raw.unlink()
        self.prune()
        self.db.log_event("backup", gz.name)
        return gz

    def list(self) -> list[Path]:
        return sorted(self.dir.glob("*.db.gz"), reverse=True) if self.dir.exists() else []

    def prune(self) -> None:
        auto = [p for p in self.list() if not p.name.startswith("pre_restore")]
        for p in auto[self.keep:]:
            p.unlink(missing_ok=True)
        pre = [p for p in self.list() if p.name.startswith("pre_restore")]
        for p in pre[3:]:
            p.unlink(missing_ok=True)

    # ---------- avtomatik ----------
    def due(self, now: datetime | None = None) -> bool:
        now = now or datetime.now(self.tz)
        if (now.hour, now.minute) < (self.hour, self.minute):
            return False
        return self.db.get_setting("last_backup_day") != now.date().isoformat()

    def tick(self, now: datetime | None = None) -> str:
        """Kuniga bir marta (03:30 dan keyin): nusxa olib, Telegram va GitHub'ga yuboradi."""
        if not self.due(now):
            return "kutmoqda"
        res = self.run_and_ship("Kunlik zaxira")
        self.db.set_setting("last_backup_day", (now or datetime.now(self.tz)).date().isoformat())
        return res

    def run_and_ship(self, label: str = "Zaxira") -> str:
        gz = self.make()
        data = gz.read_bytes()
        out = [f"{gz.name} ({len(data) / 1024:.0f} KB)"]
        if len(data) > MAX_BYTES:
            return out[0] + ": juda katta, faqat serverda saqlandi"
        if self.send_doc:
            try:
                self.send_doc(gz.name, data, f"{label}. Tiklash: shu faylni /restore sarlavhasi bilan yuboring.")
                out.append("Telegram ✓")
            except Exception as e:  # noqa: BLE001
                log.warning("zaxirani Telegramga yuborib bo'lmadi: %s", type(e).__name__)
                out.append("Telegram ✗")
        if self.github:
            try:
                self.github.put(data, f"{label} {gz.name}")
                out.append("GitHub ✓")
            except Exception as e:  # noqa: BLE001
                log.warning("GitHub zaxira xatosi: %s", e)
                out.append(f"GitHub ✗ ({e})")
        return " · ".join(out)

    # ---------- tekshirish va tiklash ----------
    @staticmethod
    def _unpack(blob: bytes) -> bytes:
        if blob[:2] == b"\x1f\x8b":
            try:
                blob = gzip.decompress(blob)
            except (OSError, EOFError):
                raise BackupError("Fayl buzilgan (gzip)") from None
        if blob[:16] != b"SQLite format 3\x00":
            raise BackupError("Bu SQLite baza fayli emas")
        return blob

    def validate(self, blob: bytes) -> Path:
        """Tekshiradi va vaqtinchalik .db yo'lini qaytaradi (BackupError agar yaroqsiz bo'lsa)."""
        from ..db import MIGRATIONS
        raw = self._unpack(blob)
        tmp = Path(tempfile.mkdtemp()) / "check.db"
        tmp.write_bytes(raw)
        try:
            c = sqlite3.connect(str(tmp))
            try:
                if c.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                    raise BackupError("Baza butunligi buzilgan")
                ver = int(c.execute("PRAGMA user_version").fetchone()[0])
                if ver > len(MIGRATIONS):
                    raise BackupError(f"Zaxira yangiroq versiyadan (sxema {ver}): avval FURQON'ni yangilang")
                names = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            finally:
                c.close()
        except sqlite3.DatabaseError:
            raise BackupError("Baza fayli o'qilmadi") from None
        if not MUST_HAVE <= names:
            raise BackupError("Bu FURQON zaxirasi emas")
        return tmp

    def restore(self, blob: bytes) -> str:
        tmp = self.validate(blob)
        safety = self.make("pre_restore")                   # tiklashdan oldin joriy holatni saqlab qo'yamiz
        self.db.restore_from(tmp)
        self.db.log_event("restore", f"safety={safety.name}")
        return safety.name

    def github_restore_if_fresh(self) -> str:
        """Server toza (Render qayta ishga tushgan) bo'lsa va GitHub zaxirasi bo'lsa, avtomatik tiklaydi."""
        if not self.github or not self.db.is_fresh():
            return ""
        blob = self.github.get()
        if not blob:
            return ""
        self.db.restore_from(self.validate(blob))
        self.db.log_event("restore", "github auto")
        return "GitHub zaxirasidan tiklandi"
