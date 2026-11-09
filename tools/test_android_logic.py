"""Android ilovaning Android'ga bog'liq bo'lmagan mantig'ini (takrorlanish qoidalari, o'tib ketganlarni tasniflash,
ishlab chiqaruvchi yo'riqnomasi) JDK bilan yig'ib sinaydi. Takrorlanish natijalari serverdagi Python kodi bilan solishtiriladi.

    python tools/test_android_logic.py        (JDK 17+ kerak: javac)
"""
from __future__ import annotations

import random
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from furqon.timeparse import next_due  # noqa: E402

TZ = ZoneInfo("Asia/Tashkent")


def control_vectors() -> str:
    """Python (actions.validate) qarorlari: Java ControlLogic ular bilan bir xil bo'lishi shart."""
    from furqon.control import actions as A
    rows = []

    def add(action, a="", b="", c=""):
        params = {"open_app": {"app": a}, "open_url": {"url": a}, "show_message": {"text": a}}.get(action, {})
        if action == "open_maps":
            params = {"query": a}
            if b or c:
                params.update(lat=b or None, lng=c or None)
        try:
            A.validate(action, params)
            ok = 1
        except A.BadParams:
            ok = 0
        rows.append("\t".join([action, a, b, c, str(ok)]))

    for a in ["YouTube", "Google Maps", "com.google.android.youtube", "O'zbek ilova", "", "a;b", "x" * 40, "x" * 41, "../x", "a|b", "Telegram X"]:
        add("open_app", a)
    for u in ["https://example.com", "https://example.com/a?b=1#c", "http://example.com", "javascript:alert(1)", "file:///etc/passwd",
              "https://user:pw@evil.com", "https://localhost", "https://exa mple.com", "https://a.com/" + "x" * 300, "", "https://",
              "https://example.com:8443/x", "HTTPS://Example.com", "intent://x#Intent;end", "https://a.b"]:
        add("open_url", u)
    for q, la, lo in [("Chilonzor", "", ""), ("", "41.31", "69.28"), ("", "200", "1"), ("", "abc", "1"), ("", "", ""), ("x", "41", ""), ("", "-90", "180"), ("", "90.1", "0"), ("O'zbek", "", "")]:
        add("open_maps", q, la, lo)
    for t in ["Dori ichish", "", "   ", "x" * 500]:
        add("show_message", t)
    for act in ["status", "screenshot", "home", "back", "tap", "shell", "install", "rm_rf", ""]:
        add(act)
    return "\n".join(rows)


def main() -> int:
    if not shutil.which("javac"):
        print("javac topilmadi. JDK 17 o'rnating (adoptium.net) yoki bu sinovni o'tkazib yuboring.")
        return 0
    random.seed(7)
    reps = ["daily", "weekdays", "weekly:0", "weekly:0,4", "weekly:5,6", "weekly:2", "monthly"]
    cases = []
    for _ in range(400):
        start = datetime(2026, 1, 1, tzinfo=TZ) + timedelta(minutes=random.randint(0, 60 * 24 * 500))
        rep, hh, mm = random.choice(reps), random.randint(0, 23), random.choice([0, 15, 30, 45, 59])
        cases.append((start, rep, hh, mm, next_due(start, rep, hh, mm)))
    for start in (datetime(2026, 1, 31, 12, tzinfo=TZ), datetime(2026, 12, 31, 23, 59, tzinfo=TZ),
                  datetime(2026, 2, 28, 10, tzinfo=TZ), datetime(2028, 2, 29, 9, tzinfo=TZ)):
        cases.append((start, "monthly", 10, 0, next_due(start, "monthly", 10, 0)))

    tmp = Path(tempfile.mkdtemp())
    vec = tmp / "vectors.txt"
    vec.write_text("\n".join(f"{int(s.timestamp()*1000)},{r},{h},{m},{int(n.timestamp()*1000)}"
                             for s, r, h, m, n in cases), encoding="utf-8")
    src = ROOT / "android/app/src/main/java/com/furqon/app"
    files = [src / "Recurrence.java", src / "ScheduleItem.java", src / "OemGuide.java",
             ROOT / "tools/javatest/com/furqon/app/LogicTest.java"]
    out = tmp / "out"
    out.mkdir()
    files += [src / "ControlLogic.java", ROOT / "tools/javatest/com/furqon/app/ControlLogicTest.java",
              src / "ChatLogic.java", ROOT / "tools/javatest/com/furqon/app/ChatLogicTest.java",
              src / "WakeLogic.java", src / "UsageLogic.java", ROOT / "tools/javatest/com/furqon/app/WakeUsageTest.java",
              src / "VoiceLogic.java", ROOT / "tools/javatest/com/furqon/app/VoiceLogicTest.java"]
    cvec = tmp / "control_vectors.txt"
    cvec.write_text(control_vectors(), encoding="utf-8")
    c = subprocess.run(["javac", "-d", str(out), *map(str, files)], capture_output=True, text=True)
    if c.returncode != 0:
        print(c.stderr)
        return 1
    r = subprocess.run(["java", "-cp", str(out), "com.furqon.app.LogicTest", str(vec)], text=True)
    r2 = subprocess.run(["java", "-cp", str(out), "com.furqon.app.ControlLogicTest", str(cvec)], text=True)
    r3 = subprocess.run(["java", "-cp", str(out), "com.furqon.app.ChatLogicTest"], text=True)
    r4 = subprocess.run(["java", "-cp", str(out), "com.furqon.app.WakeUsageTest"], text=True)
    r5 = subprocess.run(["java", "-cp", str(out), "com.furqon.app.VoiceLogicTest"], text=True)
    return r.returncode or r2.returncode or r3.returncode or r4.returncode or r5.returncode


if __name__ == "__main__":
    sys.exit(main())
