"""Discipline loyihasiga ko'prikni ulaydi (zaxira nusxa bilan, ikki marta ishlatsa buzmaydi, langar topilmasa to'xtaydi).

    python apply_discipline.py "C:\\yo'l\\discipline"      (app/ papkasi turgan joy)
    python apply_discipline.py "C:\\yo'l\\discipline" --undo
O'zgaradigan fayllar: app/__init__.py (blueprint ro'yxatga olinadi), app/security.py (CSRF faqat /api/furqon/ uchun o'chiriladi:
u yerda HMAC imzo bor). Yangi fayllar: app/api_bridge.py, app/furqon_signing.py, tests/test_furqon_bridge.py
"""
import pathlib
import shutil
import sys

HERE = pathlib.Path(__file__).resolve().parent
EDITS = {
    "app/__init__.py": [
        ("    from .api_push import bp as push_bp\n", "    from .api_push import bp as push_bp\n    from .api_bridge import bp as furqon_bp  # FURQON-BRIDGE\n"),
        ("    app.register_blueprint(push_bp)\n", "    app.register_blueprint(push_bp)\n    app.register_blueprint(furqon_bp)  # FURQON-BRIDGE\n"),
    ],
    "app/security.py": [
        ('request.path == "/api/tg/auth":\n            return None',
         'request.path == "/api/tg/auth" or request.path.startswith("/api/furqon/"):  # FURQON-BRIDGE (HMAC imzo)\n            return None'),
    ],
}


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 2
    root = pathlib.Path(argv[1])
    if "--undo" in argv:
        n = 0
        for rel in EDITS:
            bak = root / (rel + ".furqon.bak")
            if bak.exists():
                shutil.copy2(bak, root / rel)
                n += 1
        print(f"Qaytarildi: {n} fayl.")
        return 0
    plan = []
    for rel, pairs in EDITS.items():
        p = root / rel
        if not p.exists():
            print("Topilmadi:", p)
            return 1
        text = p.read_text(encoding="utf-8")
        if "FURQON-BRIDGE" in text:
            continue
        for old, _new in pairs:
            if text.count(old) != 1:
                print(f"XATO: {rel} da langar {text.count(old)} marta topildi (1 bo'lishi kerak). Versiya boshqacha - hech narsa o'zgartirilmadi.")
                return 1
        plan.append((p, rel, text, pairs))
    for p, rel, text, pairs in plan:
        bak = p.with_name(p.name + ".furqon.bak")
        if not bak.exists():
            shutil.copy2(p, bak)
        for old, new in pairs:
            text = text.replace(old, new, 1)
        p.write_text(text, encoding="utf-8")
    shutil.copy2(HERE / "api_bridge.py", root / "app" / "api_bridge.py")
    shutil.copy2(HERE.parent / "furqon_signing.py", root / "app" / "furqon_signing.py")
    (root / "tests").mkdir(exist_ok=True)
    shutil.copy2(HERE / "test_furqon_bridge.py", root / "tests" / "test_furqon_bridge.py")
    print("Tayyor. Render'da FURQON_BRIDGE_KEY (kamida 24 belgi) qo'ying. Sinash:  pytest tests/test_furqon_bridge.py")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
