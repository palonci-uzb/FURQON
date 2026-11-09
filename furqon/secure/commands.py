"""/backup /backups /restore /security."""
from __future__ import annotations

import logging

from . import audit
from .backup import BackupError

log = logging.getLogger("furqon.secure")
CMDS = {"/backup", "/backups", "/restore", "/security"}
MAX_RESTORE = 40_000_000


def handle(bot, chat_id: int, cmd: str, arg: str) -> bool:
    if cmd not in CMDS:
        return False
    b = getattr(bot, "backup", None)
    if cmd == "/security":
        items = audit.run(bot.cfg, bot.db, backup=b, center=bot.notify, router=bot.router)
        bot.reply(chat_id, audit.text(items))
        return True
    if b is None:
        if cmd == "/backup":
            bot.cmd_backup(chat_id)           # oddiy mahalliy nusxa (modul ulanmagan)
        else:
            bot.reply(chat_id, "Zaxira moduli ulanmagan.")
        return True
    if cmd == "/backup":
        try:
            bot.reply(chat_id, "✅ " + b.run_and_ship("Qo'lda zaxira"))
        except Exception as e:  # noqa: BLE001
            log.exception("backup")
            bot.reply(chat_id, f"Zaxira xatosi: {type(e).__name__}")
    elif cmd == "/backups":
        files = b.list()
        bot.reply(chat_id, "Serverdagi zaxiralar:\n" + "\n".join(f"• {p.name} ({p.stat().st_size // 1024} KB)" for p in files)
                  + "\n\nTiklash: zaxira faylini botga /restore sarlavhasi bilan yuboring." if files else "Hali zaxira yo'q. /backup")
    else:
        bot.reply(chat_id, "Tiklash uchun zaxira faylini (.db.gz) shu botga yuboring va sarlavhasiga /restore yozing.")
    return True


def handle_document(bot, msg: dict, chat_id: int) -> bool:
    """Egasi zaxira faylini «/restore» sarlavhasi bilan yuborsa, tekshirib tiklaydi."""
    doc = msg.get("document")
    if not doc or not (msg.get("caption") or "").strip().lower().startswith("/restore"):
        return False
    b = getattr(bot, "backup", None)
    if b is None:
        bot.reply(chat_id, "Zaxira moduli ulanmagan.")
        return True
    try:
        blob = bot.api.download_file(doc.get("file_id"), max_bytes=MAX_RESTORE)
        safety = b.restore(blob)
    except BackupError as e:
        bot.reply(chat_id, f"Tiklanmadi: {e}")
        return True
    except Exception as e:  # noqa: BLE001
        log.exception("restore")
        bot.reply(chat_id, f"Tiklashda xato: {type(e).__name__}")
        return True
    bot.reply(chat_id, f"✅ Tiklandi. Oldingi holat saqlab qo'yildi: {safety}. "
                       f"Ilovalarni qayta ulash shart emas, qurilmalar zaxiradagi holatda.")
    return True
