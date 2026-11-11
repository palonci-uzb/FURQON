"""AIOS ko'prigini HAQIQIY AIOS modullari va serveriga qarshi sinaydi (internet va Telegram kerak emas).
AIOS papkasida ishga tushiring:   python test_aios_bridge.py
Vaqtinchalik ma'lumot papkasi ishlatiladi - sizning aios_memory.json'ingizga tegmaydi."""
import json
import os
import socket
import sys
import tempfile
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
TMP = tempfile.mkdtemp(prefix="aios_bridge_test_")
KEY = "k" * 40
UID = 424242
os.environ.update({"AIOS_DATA_DIR": TMP, "AIOS_ADMIN_IDS": str(UID), "AIOS_ACCESS": "closed",
                   "FURQON_BRIDGE_KEY": KEY})

import api_server  # noqa: E402
import furqon_signing as sg  # noqa: E402
import vocab  # noqa: E402

s = socket.socket(); s.bind(("127.0.0.1", 0)); PORT = s.getsockname()[1]; s.close()
httpd = api_server.start_api_server("123456:TESTTOKEN", host="127.0.0.1", port=PORT)
BASE = f"http://127.0.0.1:{PORT}"
OK, BAD = [], []


def call(method, target, payload=None, key=KEY, user=UID, sign=True, headers=None):
    body = b"" if payload is None else json.dumps(payload).encode()
    h = sg.sign_headers(key, user, method, target, body) if sign else {}
    h.update(headers or {})
    req = urllib.request.Request(BASE + target, data=body or None, method=method, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


def check(name, cond, info=""):
    (OK if cond else BAD).append(name)
    print(("  OK     " if cond else "  XATO   ") + name + ("" if cond else f"  {info}"))


st, d = call("GET", "/api/furqon/ping")
check("ping imzo bilan 200", st == 200 and d.get("project") == "aios", (st, d))
check("imzosiz 401", call("GET", "/api/furqon/ping", sign=False)[0] == 401)
check("noto'g'ri kalit 401", call("GET", "/api/furqon/ping", key="x" * 40)[0] == 401)
h = sg.sign_headers(KEY, UID, "GET", "/api/furqon/ping")
r1 = call("GET", "/api/furqon/ping", sign=False, headers=h)[0]
r2 = call("GET", "/api/furqon/ping", sign=False, headers=h)[0]
check("replay: ikkinchi marta 401", (r1, r2) == (200, 401), (r1, r2))
check("ruxsatsiz foydalanuvchi 403", call("GET", "/api/furqon/ping", user=999)[0] == 403)
check("boshqa yo'l: initData kerak (401)", call("GET", "/api/vocab", sign=False)[0] == 401)
check("health ochiq", call("GET", "/api/health", sign=False)[0] in (200, 503))

st, d = call("GET", "/api/furqon/summary")
check("summary maydonlari", st == 200 and {"words_total", "due", "streak", "xp", "weaknesses"} <= set(d), d)
before = d.get("words_total", 0)
items = [{"w": "ubiquitous", "tr": "hamma joyda uchraydigan", "ex": "Phones are ubiquitous.", "pos": "adj"},
         {"w": "mitigate", "tr": "yengillashtirmoq", "ex": "", "pos": "v"}]
st, d = call("POST", "/api/furqon/vocab/add", {"category": "FURQON", "items": items})
check("vocab/add 2 ta qo'shdi", st == 200 and d.get("added") == 2, (st, d))
st, d2 = call("POST", "/api/furqon/vocab/add", {"category": "FURQON", "items": items})
check("takroriy yuborish: 0 qo'shildi, 2 yangilandi", st == 200 and d2.get("added") == 0 and d2.get("updated") == 2, (st, d2))
check("bitta kategoriyaga yig'ildi", len(vocab.overview(UID)["cats"]) == 1)
check("summary so'zlarni ko'rsatadi", call("GET", "/api/furqon/summary")[1].get("words_total") == before + 2)
check("bo'sh items 400", call("POST", "/api/furqon/vocab/add", {"items": []})[0] == 400)
check("tarjimasiz so'z 400", call("POST", "/api/furqon/vocab/add", {"items": [{"w": "x"}]})[0] == 400)
q = "/api/furqon/summary?x=1"
st, _ = call("GET", q)
tampered = sg.sign_headers(KEY, UID, "GET", "/api/furqon/summary?x=2")
check("query o'zgartirilsa imzo buziladi", call("GET", q, sign=False, headers=tampered)[0] == 401)
import http.client  # noqa: E402
conn = http.client.HTTPConnection("127.0.0.1", PORT, timeout=10)
body = json.dumps({"category": "FURQON", "items": [{"w": "keepalive", "tr": "ulanish"}]}).encode()
conn.request("POST", "/api/furqon/vocab/add", body=body, headers=sg.sign_headers(KEY, UID, "POST", "/api/furqon/vocab/add", body))
r1 = conn.getresponse(); r1.read()
conn.request("GET", "/api/furqon/summary", headers=sg.sign_headers(KEY, UID, "GET", "/api/furqon/summary"))
r2 = conn.getresponse(); r2.read()
check("keep-alive: POST'dan keyin GET (bir ulanishda) 200", (r1.status, r2.status) == (200, 200), (r1.status, r2.status))
conn.close()

# ---- v2: tarix, natijalar, lug'at, eksport, PATCH/DELETE
st, d = call("GET", "/api/furqon/history?limit=5")
check("history", st == 200 and d.get("ok") and "skills" in d and "Reading" in d["skills"], (st, d))
st, d = call("POST", "/api/furqon/results", {"skill": "listening", "score": 31, "band": 7.0, "date": "2026-11-10", "note": "Cambridge 17"})
check("results/add Listening", st == 200 and d["result"]["skill"] == "Listening", (st, d))
call("POST", "/api/furqon/results", {"skill": "listening", "score": 31, "band": 7.0, "date": "2026-11-10"})
st, d = call("GET", "/api/furqon/results")
check("results: takror yozilmadi", st == 200 and len(d["results"]) == 1 and d["results"][0]["band"] == 7.0, (st, d))
check("results: noto'g'ri skill 400", call("POST", "/api/furqon/results", {"skill": "x", "score": 1})[0] == 400)
check("results: band>9 400", call("POST", "/api/furqon/results", {"skill": "Reading", "score": 1, "band": 12})[0] == 400)
st, d = call("GET", "/api/furqon/vocab")
cats = d.get("cats", {})
cid = next(iter(cats)) if cats else None
check("vocab ro'yxati", st == 200 and cid is not None, (st, d))
wid = next(iter(cats[cid]["words"]))
st, d = call("PATCH", "/api/furqon/vocab", {"cid": cid, "wid": wid, "tr": "yangi tarjima"})
check("vocab PATCH", st == 200, (st, d))
check("vocab PATCH tasdiqlandi", "yangi tarjima" in json.dumps(call("GET", "/api/furqon/vocab")[1], ensure_ascii=False))
check("vocab PATCH yo'q kategoriya 404", call("PATCH", "/api/furqon/vocab", {"cid": "yoq", "tr": "x"})[0] == 404)
st, d = call("DELETE", f"/api/furqon/vocab?cid={cid}&wid={wid}")
check("vocab DELETE so'z", st == 200, (st, d))
st, d = call("GET", "/api/furqon/export")
check("export to'liq", st == 200 and "skills" in d["data"] and "results_log" in d["data"], (st, list(d)))
check("boshqa foydalanuvchi: 403 (PATCH/DELETE ham)", call("DELETE", "/api/furqon/vocab?cid=x", user=999)[0] == 403
      and call("PATCH", "/api/furqon/vocab", {"cid": "x"}, user=999)[0] == 403)
check("PATCH ko'prik bo'lmagan yo'lda 404", call("PATCH", "/api/vocab", {}, sign=False)[0] == 404)
os.environ["FURQON_BRIDGE_KEY"] = ""
check("kalit yo'q: ko'prik o'chiq (404)", call("GET", "/api/furqon/ping")[0] == 404)
httpd.shutdown()
print(f"\nNatija: {len(OK)} ta o'tdi, {len(BAD)} ta yiqildi")
sys.exit(1 if BAD else 0)
