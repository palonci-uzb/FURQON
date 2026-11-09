"""FURQON ishga tushirish nuqtasi.

    python run.py            bot + health server
    python run.py --check    faqat sozlamalarni va tokenni tekshiradi
    python run.py --ai-test "salom"   AI router'ni Telegram'siz sinash
"""
from __future__ import annotations

import argparse
import logging
import os
import signal
import sys
import threading

from furqon import STAGE, STAGE_NAME, __version__
from furqon.ai import AIRouter, AllProvidersFailed, load_providers
from furqon.bot import Bot
from furqon.config import load_config
from furqon.control import ControlCenter
from furqon.mind import MindCenter
from furqon.apps import AppsCenter
from furqon.secure import BackupCenter, GithubStore
from furqon.plan import PlanCenter
from furqon.mind.voice import Transcriber
from furqon.connectors import ConnectorCenter
from furqon.db import Database
from furqon.health import create_app
from furqon.logger import setup_logging
from furqon.life import LifeCenter
from furqon.memory import MemoryCenter
from furqon.notify import FCMPush, NotificationCenter
from furqon.telegram_api import TelegramAPI, TelegramError


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="faqat tekshirish")
    ap.add_argument("--ai-test", metavar="MATN", nargs="?", const="Salom! Qisqa javob ber.",
                    help="AI router'ni jonli sinash (Telegram'siz)")
    args = ap.parse_args()

    cfg = load_config()
    setup_logging(cfg.log_dir, cfg.log_level)
    log = logging.getLogger("furqon")
    log.info("FURQON v%s | %s-bosqich: %s", __version__, STAGE, STAGE_NAME)

    problems = [] if args.ai_test else cfg.problems()
    if problems:
        for p in problems:
            log.error("Sozlama xatosi: %s", p)
        log.error(".env.example'ni .env nomi bilan nusxalab, to'ldiring.")
        return 2

    db = Database(cfg.db_path)
    _github = GithubStore.from_env()
    try:        # Render qayta ishga tushsa baza bo'sh bo'ladi: GitHub'dagi zaxiradan avtomatik tiklaymiz
        _restored = BackupCenter(db, cfg, cfg.tz, github=_github).github_restore_if_fresh()
    except Exception as e:  # noqa: BLE001
        _restored = ""
        print(f"GitHub zaxirasidan tiklab bo'lmadi: {e}")
    api = TelegramAPI(cfg.bot_token)

    providers, ai_settings = load_providers(cfg.root / "providers.yaml")
    router = AIRouter(providers, ai_settings, db=db)
    if router.active_count() == 0:
        log.warning("Hech bir AI kaliti topilmadi. Bot ishlaydi, lekin AI javob bermaydi.")

    center = NotificationCenter(db, cfg.tz, FCMPush.from_env(), public_url=cfg.public_url)

    if args.check:
        try:
            me = api.get_me()
            log.info("Token to'g'ri: @%s", me.get("username"))
        except TelegramError as e:
            log.error("Token tekshiruvi muvaffaqiyatsiz: %s", e)
            return 3
        log.info("Baza: OK (sxema %s) | Vaqt mintaqasi: %s", db.schema_version(), cfg.timezone)
        for st in router.status():
            log.info("AI %-11s %s", st["name"], st["state"])
        log.info("Bildirishnoma: FCM %s | public_url: %s", "tayyor" if center.push.configured else "sozlanmagan",
                 cfg.public_url or "yo'q")
        return 0

    if args.ai_test:
        try:
            res = router.chat([{"role": "user", "content": args.ai_test}], tier="fast", max_tokens=200)
        except AllProvidersFailed as e:
            log.error("AI sinovi muvaffaqiyatsiz: %s", e)
            return 4
        log.info("JAVOB [%s/%s, %d ms]: %s", res.provider, res.model, res.latency_ms, res.text)
        if res.attempts:
            log.info("O'tkazib yuborilganlar: %s", ", ".join(res.attempts))
        return 0

    stop = threading.Event()

    def _stop(*_):
        log.info("To'xtatilmoqda...")
        stop.set()

    signal.signal(signal.SIGINT, _stop)
    signal.signal(signal.SIGTERM, _stop)

    memory = MemoryCenter(db, router, cfg.tz, cfg.export_dir)
    life = LifeCenter(db, memory, cfg.tz, notify=center)
    connectors = ConnectorCenter(db, memory, life, env=dict(os.environ), owner_id=cfg.owner_id)
    control = ControlCenter(db, center)
    plan = PlanCenter(db, cfg.tz, connectors, router)
    _defaults = [{"label": "Grow Up", "package": "uz.growup.app"}]
    if os.environ.get("GROWUP_URL", "").startswith("https://"):
        _defaults[0]["url"] = os.environ["GROWUP_URL"]
    if os.environ.get("DISCIPLINE_URL", "").startswith("https://"):
        _defaults.append({"label": "Discipline", "url": os.environ["DISCIPLINE_URL"]})
    apps = AppsCenter(db, cfg.tz, _defaults)
    backup = BackupCenter(db, cfg, cfg.tz, github=_github)
    mind = MindCenter(db, cfg.tz, memory, life, Transcriber(cfg.groq_api_key), router)
    app = create_app(cfg, db, router, center, control=control,
                     ticks={"memory": memory.process_pending, "life": life.tick, "connectors": connectors.tick,
                            "control": control.tick, "mind": mind.tick, "backup": backup.tick})
    threading.Thread(
        target=lambda: app.run(host="0.0.0.0", port=cfg.port, debug=False, use_reloader=False),
        daemon=True, name="health",
    ).start()
    log.info("Health server: http://localhost:%s/health", cfg.port)

    bot = Bot(cfg, db, api, router, center, memory, life, connectors, control, mind, plan, apps, backup)
    app.config["FURQON_BOT"] = bot

    def tg_fallback(text: str) -> None:
        if bot.owner_id is not None:
            api.send_message(bot.owner_id, text)

    center.set_telegram(tg_fallback)
    backup.send_doc = lambda name, data, cap: api.send_document(bot.owner_id, name, data, cap) if bot.owner_id is not None else None
    if _restored:
        tg_fallback("♻️ " + _restored)

    def _backup_loop() -> None:
        while not stop.wait(300):
            try:
                backup.tick()
            except Exception:  # noqa: BLE001
                log.exception("zaxira sikli")

    threading.Thread(target=_backup_loop, daemon=True, name="backup").start()
    if cfg.public_url.startswith("https://") and os.environ.get("KEEPALIVE", "1") != "0":
        import requests as _rq

        def _keepalive() -> None:       # Render bepul tarifi 15 daqiqa jim tursa uxlaydi
            while not stop.wait(600):
                try:
                    _rq.get(cfg.public_url.rstrip("/") + "/health", timeout=20)
                except Exception:  # noqa: BLE001
                    pass

        threading.Thread(target=_keepalive, daemon=True, name="keepalive").start()

    class _ControlTelegram:
        """ControlCenter -> Telegram (faqat egasiga)."""
        def text(self, t: str) -> None:
            tg_fallback(t)

        def photo(self, data: bytes, caption: str) -> None:
            if bot.owner_id is not None:
                api.send_photo(bot.owner_id, data, caption)

        def ask(self, t: str, buttons: list) -> None:
            if bot.owner_id is not None:
                api.send_message(bot.owner_id, t, reply_markup={"inline_keyboard": [[
                    {"text": label, "callback_data": data} for label, data in buttons]]})

    control.set_tg(_ControlTelegram())
    memory.set_sender(tg_fallback)
    life.set_sender(tg_fallback)
    connectors.set_sender(tg_fallback)
    threading.Thread(target=connectors.run_forever, args=(stop, 60.0), daemon=True, name="connectors").start()
    threading.Thread(target=life.run_forever, args=(stop, 60.0), daemon=True, name="life").start()
    def _mind_loop() -> None:
        while not stop.wait(600):
            mind.tick()

    threading.Thread(target=_mind_loop, daemon=True, name="mind").start()
    threading.Thread(target=memory.run_forever, args=(stop, 120.0), daemon=True, name="memory").start()
    threading.Thread(target=center.dispatcher.run_forever, args=(stop, 30.0), daemon=True,
                     name="dispatcher").start()
    bot.run(stop)
    db.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
