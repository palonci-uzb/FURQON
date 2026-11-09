"""AIOS loyihasiga ko'prikni ulaydi. Xavfsiz: zaxira nusxa oladi, ikki marta ishlatsa buzmaydi, langar topilmasa to'xtaydi.

    python apply_aios.py "C:\\yo'l\\AIOS"          (api_server.py turgan papka)
    python apply_aios.py "C:\\yo'l\\AIOS" --undo   (qaytarish)
"""
import pathlib
import shutil
import sys

HERE = pathlib.Path(__file__).resolve().parent
COMMON = HERE.parent / "furqon_signing.py"
MARK = "# FURQON-BRIDGE"
ANCHOR = "            ident = self._auth()\n"
HOOK = (f"            {MARK} (boshi)\n"
        "            try:\n"
        "                import furqon_bridge\n"
        "                # keep-alive: bitta handler bir necha so'rovga xizmat qiladi, GET'da eski _raw ishlatilmasin\n"
        "                _fb = furqon_bridge.handle(method, self.path, self.headers, (getattr(self, '_raw', None) if method == 'POST' else b''))\n"
        "            except ImportError:\n"
        "                _fb = None\n"
        "            if _fb is not None:\n"
        "                return self._json(_fb[0], _fb[1])\n"
        f"            {MARK} (oxiri)\n")


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 2
    root = pathlib.Path(argv[1])
    api = root / "api_server.py"
    if not api.exists():
        print("api_server.py topilmadi:", root)
        return 1
    bak = root / "api_server.py.furqon.bak"
    text = api.read_text(encoding="utf-8")
    if "--undo" in argv:
        if bak.exists():
            shutil.copy2(bak, api)
            print("Qaytarildi.")
            return 0
        print("Zaxira nusxa yo'q.")
        return 1
    if MARK in text:
        print("Ko'prik allaqachon ulangan. Fayllar yangilandi.")
    else:
        if text.count(ANCHOR) != 1:
            print(f"XATO: langar {text.count(ANCHOR)} marta topildi (1 bo'lishi kerak). AIOS versiyasi boshqacha - hech narsa o'zgartirilmadi.")
            return 1
        if not bak.exists():
            shutil.copy2(api, bak)
        api.write_text(text.replace(ANCHOR, HOOK + ANCHOR, 1), encoding="utf-8")
    shutil.copy2(HERE / "furqon_bridge.py", root / "furqon_bridge.py")
    shutil.copy2(COMMON, root / "furqon_signing.py")
    print("Tayyor. Render'da FURQON_BRIDGE_KEY (kamida 24 belgi) muhit o'zgaruvchisini qo'ying va qayta deploy qiling.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
