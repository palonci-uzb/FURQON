"""/security: sozlamalar xavfsizligini tekshiradi (maxfiy qiymatlarni hech qachon ko'rsatmaydi)."""
from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone

OK, WARN, BAD = "✅", "⚠️", "❌"


def run(cfg, db, env=None, backup=None, center=None, router=None, now=None) -> list[tuple[str, str]]:
    env = os.environ if env is None else env
    now = now or datetime.now(timezone.utc)
    out: list[tuple[str, str]] = []

    def add(level, text):
        out.append((level, text))

    # ega
    if cfg.owner_id is not None or db.get_setting("owner_id"):
        add(OK, "Bot egasi belgilangan: begonalarga javob bermaydi")
    else:
        add(BAD, "Ega belgilanmagan: OWNER_ID yozing (yoki /claim PIN)")
    if cfg.setup_pin and cfg.owner_id is None and not db.get_setting("owner_id"):
        add(WARN, "SETUP_PIN hali ishlatilmagan: egalikni tez da'vo qiling")
    # tarmoq
    pub = (cfg.public_url or "").strip()
    if pub.startswith("https://"):
        add(OK, "Ochiq manzil HTTPS")
    elif pub:
        add(BAD, "PUBLIC_URL HTTPS emas: ilova faqat https bilan ishlaydi")
    else:
        add(WARN, "PUBLIC_URL yo'q: ilova ulana olmaydi (Render manzilini yozing)")
    if cfg.tick_secret and len(cfg.tick_secret) >= 16:
        add(OK, "/tick himoyalangan")
    else:
        add(WARN, "TICK_SECRET bo'sh yoki qisqa (16+ belgi): /tick ochiq turibdi")
    # AI kalitlari
    n = router.active_count() if router else 0
    add(OK if n else WARN, f"AI provayderlar: {n} ta faol" + ("" if n >= 2 else " (zaxira uchun kamida 2 ta tavsiya)"))
    # ko'prik kaliti
    bk = env.get("FURQON_BRIDGE_KEY", "")
    if bk:
        add(OK if len(bk) >= 32 else WARN, "Ilovalar ko'prigi kaliti " + ("uzun" if len(bk) >= 32 else "qisqa (32+ belgi kerak)"))
    # qurilmalar
    if center is not None:
        devs = center.store.list_devices()
        stale = 0
        for d in devs:
            seen = d.get("last_seen") if isinstance(d, dict) else None
            try:
                if seen and now - datetime.fromisoformat(str(seen).replace("Z", "+00:00")) > timedelta(days=60):
                    stale += 1
            except ValueError:
                pass
        add(WARN if stale else OK, f"Ulangan qurilmalar: {len(devs)} ta" + (f", {stale} tasi 60 kundan beri ko'rinmagan: /devices" if stale else ""))
    # zaxira
    if backup is not None:
        last = db.get_setting("last_backup_day")
        add(OK if last else WARN, "Oxirgi zaxira: " + (last or "hali yo'q"))
        add(OK if backup.github else WARN, "GitHub zaxirasi " + ("yoqilgan (maxfiy repo)" if backup.github else "yoqilmagan: Render qayta ishga tushsa ma'lumot yo'qolishi mumkin"))
    # nosozliklar
    bad = db.query("SELECT COUNT(*) n FROM events WHERE kind='unauthorized' AND ts>=?", ((now - timedelta(days=7)).isoformat(timespec="seconds"),))
    k = int(bad[0]["n"]) if bad else 0
    add(WARN if k else OK, f"So'nggi 7 kunda ruxsatsiz urinish: {k} ta")
    return out


def text(items: list[tuple[str, str]]) -> str:
    score = sum(1 for lvl, _ in items if lvl == OK)
    head = f"🔒 Xavfsizlik: {score}/{len(items)}"
    return head + "\n" + "\n".join(f"{lvl} {t}" for lvl, t in items)
