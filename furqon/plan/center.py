"""PlanCenter: rasm/matndan kun rejasi -> noaniqlikni so'rash -> jadval -> Discipline -> «boshladim/tugadim» bilan siljish."""
from __future__ import annotations

import json
import logging
import re
from datetime import datetime, timedelta, timezone

from . import engine as E

log = logging.getLogger("furqon.plan")
UTC = timezone.utc

EXTRACT_PROMPT = (
    "Bu kunlik reja, jadval yoki vazifalar ro'yxatimi? FAQAT JSON qaytar, boshqa matn yo'q:\n"
    '{"is_schedule": true yoki false, "items": [{"name": "qisqa nom", "minutes": <bir marta davomiyligi, daqiqada>, '
    '"count": <necha marta>, "stated_after": <shu qatordan keyin yozilgan QOLGAN vaqt daqiqada, yo\'q bo\'lsa null>}], '
    '"wake": "HH:MM" yoki null, "sleep": "HH:MM" yoki null}\n'
    "Qoidalar: daftardagi hisob qatorini (masalan «17h - (20 min x 5) = 16h») bitta qator qilib ko'chir: element(lar) va "
    "stated_after = yozilgan natija (16h = 960). Hisobni o'zing TUZATMA va yangi narsa qo'shma: faqat yozilganini ko'chir. "
    "Uyqu ham element (minutes). Vaqti yozilmagan bo'lsa wake/sleep null."
)
ANSWER_PROMPT = (
    "Egasi kun rejasi bo'yicha savollarga javob berdi. Faqat JSON qaytar:\n"
    '{"wake": "HH:MM" yoki null, "sleep": "HH:MM" yoki null, "times": {"element nomi": ["HH:MM", ...]}, '
    '"day": "today" yoki "tomorrow" yoki null, "confirm": "yes" yoki "no" yoki null}\n'
    "Faqat matnda aniq aytilganini yoz, taxmin qilma.\nElementlar: {names}\nMatn: {text}"
)
YES = re.compile(r"^\s*(ha|xo'?p|mayli|ok|okay|bo'?ladi|qo'?y|tasdiq\w*|ma'?qul|to'?g'?ri|zo'?r)\b", re.I)
NO = re.compile(r"^\s*(yo'?q|bekor|kerak\s+emas|o'?zgartir)", re.I)
TIME_FIND = re.compile(r"(?<!\d)([01]?\d|2[0-3])[:.]([0-5]\d)(?!\d)")


def _json(text: str) -> dict | None:
    i, j = (text or "").find("{"), (text or "").rfind("}")
    if i < 0 or j <= i:
        return None
    try:
        d = json.loads(text[i:j + 1])
        return d if isinstance(d, dict) else None
    except ValueError:
        return None


class PlanCenter:
    def __init__(self, db, tz, connectors=None, router=None):
        self.db, self.tz, self.connectors, self.router = db, tz, connectors, router

    # ---------- vaqt ----------
    def now(self) -> datetime:
        return datetime.now(self.tz)

    def today(self) -> str:
        return self.now().date().isoformat()

    def now_min(self) -> int:
        n = self.now()
        return n.hour * 60 + n.minute

    # ---------- qoralama ----------
    def draft(self) -> dict | None:
        r = self.db.query("SELECT data, state FROM plan_draft WHERE id=1")
        if not r:
            return None
        d = json.loads(r[0]["data"])
        d["state"] = r[0]["state"]
        return d

    def has_draft(self) -> bool:
        return self.draft() is not None

    def _save(self, d: dict, state: str) -> None:
        d = {k: v for k, v in d.items() if k != "state"}
        self.db.execute("INSERT OR REPLACE INTO plan_draft(id,data,state,created) VALUES(1,?,?,?)",
                        (json.dumps(d, ensure_ascii=False), state, datetime.now(UTC).isoformat(timespec="seconds")))

    def clear_draft(self) -> None:
        self.db.execute("DELETE FROM plan_draft")

    # ---------- AI orqali ajratish ----------
    def _extract(self, content, max_tokens: int, tier: str) -> dict | None:
        if self.router is None or self.router.active_count() == 0:
            return None
        try:
            res = self.router.chat([{"role": "user", "content": content}], tier=tier, max_tokens=max_tokens, temperature=0.1)
        except Exception as e:  # noqa: BLE001
            log.info("reja ajratish: %s", e)
            return None
        return _json(res.text)

    def from_image(self, data_url: str, caption: str = "") -> str | None:
        """Rasm kun rejasi bo'lsa qoralama ochadi va javob matnini qaytaradi, aks holda None."""
        d = self._extract([{"type": "text", "text": EXTRACT_PROMPT + (f"\nEga izohi: {caption}" if caption else "")},
                           {"type": "image_url", "image_url": {"url": data_url}}], 1500, "vision")
        return self._begin(d)

    def from_text(self, text: str) -> str | None:
        d = self._extract(EXTRACT_PROMPT + "\n\nMatn:\n" + text[:3000], 1500, "smart")
        return self._begin(d)

    def _begin(self, d: dict | None) -> str | None:
        if not d or not d.get("is_schedule"):
            return None
        items = E.normalize(d.get("items"))
        if len(items) < 2:
            return None
        draft = {"items": items, "wake": d.get("wake") if E.to_min(str(d.get("wake") or "")) is not None else None,
                 "sleep": d.get("sleep") if E.to_min(str(d.get("sleep") or "")) is not None else None, "day": None}
        self._save(draft, "collecting")
        head = self._status_text(draft, first=True)
        if not self._questions(draft):
            return head + "\n\n" + self._propose(draft)        # hammasi aniq: darrov jadval taklif qilamiz
        return head

    # ---------- savollar ----------
    def _questions(self, d: dict) -> list[str]:
        q = []
        if not d.get("wake"):
            q.append("Qaysi payt turasan? (masalan 04:30)")
        if not d.get("sleep"):
            q.append("Qaysi payt uxlaysan? (masalan 22:00)")
        for it in E.needs_times(d["items"]):
            q.append(f"«{it['name']}» {it['count']} marta: har birining aniq vaqtini yoz ({it['count']} ta vaqt)")
        return q

    def _status_text(self, d: dict, first: bool = False) -> str:
        items = d["items"]
        issues, free = E.check_arithmetic(items)
        total = sum(i["minutes"] * i["count"] for i in items)
        lines = []
        if first:
            lines.append(f"📋 Rejani o'qidim: {len(items)} ta narsa, jami {E.dur(total)}.")
        if issues:
            lines.append("Hisobda aniq bo'lmagan joylar:\n" + "\n".join(f"• {x}" for x in issues))
            lines.append(f"Men hisoblasam, bo'sh vaqt {E.dur(free)} qoladi" + (f" (daftarda boshqacha bo'lishi mumkin)." if issues else "."))
        elif first:
            lines.append(f"Hisob to'g'ri, bo'sh vaqt {E.dur(free)}.")
        if free < 0:
            lines.append(f"⚠️ Reja kundan {E.dur(-free)} ortiq: nimadir sig'maydi.")
        qs = self._questions(d)
        if qs:
            lines.append("Aniqlashtirishim kerak:\n" + "\n".join(f"{i + 1}) {x}" for i, x in enumerate(qs)))
        return "\n\n".join(lines)

    # ---------- javobni tahlil ----------
    def _regex_answer(self, text: str, d: dict) -> dict:
        out: dict = {"wake": None, "sleep": None, "times": {}, "day": None, "confirm": None}
        kws = [(m.start(), m.end(), "wake") for m in re.finditer(r"tur\w*|uyg'?on\w*|wake", text, re.I)]
        kws += [(m.start(), m.end(), "sleep") for m in re.finditer(r"yot\w*|uxla\w*|uyqu\w*|sleep", text, re.I)]
        for m in TIME_FIND.finditer(text):
            t = f"{int(m.group(1)):02d}:{m.group(2)}"
            best = None
            after = [(ks - m.end(), kind) for ks, ke, kind in kws if 0 <= ks - m.end() <= 12]     # «22:00 da uxlayman»
            before = [(m.start() - ke, kind) for ks, ke, kind in kws if 0 <= m.start() - ke <= 22]  # «uxlash 22:00»
            adjacent = [(m.start() - ke, kind) for ks, ke, kind in kws if 0 <= m.start() - ke <= 2
                        and not re.search(r"[,;.]", text[ke:m.start()])]
            if adjacent:
                best = min(adjacent)
            elif after:
                best = min(after)
            elif before:
                best = min(before)
            if best and not out[best[1]]:
                out[best[1]] = t
        times = [f"{int(a):02d}:{b}" for a, b in TIME_FIND.findall(text)]
        need = E.needs_times(d["items"])
        for it in need:
            if it["name"].lower()[:5] in text.lower() or len(need) == 1:
                cand = [t for t in times if t not in (out["wake"], out["sleep"])]
                if len(cand) == it["count"]:
                    out["times"][it["name"]] = cand
        if re.search(r"\bertaga\b", text, re.I):
            out["day"] = "tomorrow"
        elif re.search(r"\bbugun\b", text, re.I):
            out["day"] = "today"
        out["confirm"] = "yes" if YES.match(text) else ("no" if NO.match(text) else None)
        return out

    def parse_answer(self, text: str, d: dict) -> dict:
        names = ", ".join(i["name"] for i in d["items"])
        ai = self._extract(ANSWER_PROMPT.replace("{names}", names).replace("{text}", text[:600]), 300, "fast")
        rx = self._regex_answer(text, d)
        if not ai:
            return rx
        out = {"wake": ai.get("wake"), "sleep": ai.get("sleep"), "times": ai.get("times") or {}, "day": ai.get("day"),
               "confirm": ai.get("confirm")}
        for k in ("wake", "sleep", "day", "confirm"):
            out[k] = out[k] or rx[k]
        for k, v in rx["times"].items():
            out["times"].setdefault(k, v)
        return out

    def answer(self, text: str) -> str | None:
        """Qoralama faol bo'lganda egasi xabarini ko'rib chiqadi. Rejaga tegishli bo'lmasa None (oddiy suhbat davom etadi)."""
        d = self.draft()
        if d is None:
            return None
        if d["state"] == "proposed" and (YES.match(text) or NO.match(text)):
            return self.confirm(bool(YES.match(text)))
        a = self.parse_answer(text, d)
        changed = False
        for key in ("wake", "sleep"):
            if a.get(key) and E.to_min(str(a[key])) is not None:
                d[key] = E.hhmm(E.to_min(str(a[key])))
                changed = True
        for name, ts in (a.get("times") or {}).items():
            for it in d["items"]:
                if it["name"].lower() == str(name).lower() and isinstance(ts, list) and len(ts) == it["count"]:
                    mins = [E.to_min(str(t)) for t in ts]
                    if all(m is not None for m in mins):
                        it["times"] = [E.hhmm(m) for m in mins]    # type: ignore[arg-type]
                        changed = True
        if a.get("day") in ("today", "tomorrow") and (changed or (d["state"] == "proposed" and len(text.split()) <= 4)):
            d["day"] = a["day"]                         # faqat qisqa «ertaga» javobi; «bugun ob-havo...» emas
            changed = True
        if not changed:
            if d["state"] == "proposed" and a.get("confirm") is None:
                return None
            return None
        if self._questions(d):
            self._save(d, "collecting")
            return self._status_text(d)
        return self._propose(d)

    def _day_iso(self, d: dict) -> str:
        if d.get("day") == "tomorrow" or (d.get("day") is None and self.now_min() >= (E.to_min(d["sleep"]) or 1320) - 120):
            return (self.now().date() + timedelta(days=1)).isoformat()
        return self.today()

    def _propose(self, d: dict) -> str:
        tl = E.build_timeline(d["items"], d["wake"], d["sleep"])
        d["timeline"] = tl
        d["day"] = d.get("day") or ("tomorrow" if self._day_iso(d) != self.today() else "today")
        self._save(d, "proposed")
        rows = [f"{E.hhmm(b['start'])}–{E.hhmm(b['start'] + b['dur'])}  {b['name']}" for b in tl["blocks"]]
        msg = [f"🗓 {'Ertaga' if d['day'] == 'tomorrow' else 'Bugun'}ga reja ({d['wake']} dan {d['sleep']} gacha):", "\n".join(rows)]
        if tl["free"]:
            msg.append("Bo'sh vaqt: " + ", ".join(f"{E.hhmm(a)}–{E.hhmm(b)}" for a, b in tl["free"]) + f" (jami {E.dur(tl['free_min'])})")
        if tl["conflicts"]:
            msg.append("⚠️ " + "; ".join(tl["conflicts"]))
        if tl["overflow"]:
            msg.append("⚠️ Sig'madi: " + "; ".join(tl["overflow"]))
        if tl["conflicts"] or tl["overflow"]:
            msg.append("Buni shunday qoldirib bo'lmaydi: vaqtlarni o'zgartiring yoki nimanidir qisqartiring.")
        else:
            msg.append("Shunday qo'yaymi? (ha / yo'q). Qo'ysam, Discipline'dagi akkauntingizga vazifa qilib yozaman, "
                       "siz «boshladim/tugadim» desangiz, qolganini o'zim moslab boraman.")
        return "\n\n".join(msg)

    # ---------- tasdiq va Discipline ----------
    def confirm(self, yes: bool) -> str:
        d = self.draft()
        if d is None or d["state"] != "proposed":
            return "Tasdiqlanadigan reja yo'q."
        if not yes:
            self._save(d, "collecting")
            return "Mayli. Nimani o'zgartiramiz? Vaqtlarni yozing (masalan «uxlash 23:00») yoki /kun bekor."
        tl = d["timeline"]
        if tl["conflicts"] or tl["overflow"]:
            return "Avval ustma-ust tushgan joylarni to'g'rilaymiz: " + "; ".join(tl["conflicts"] + tl["overflow"])
        day = self._day_iso(d)
        self.db.execute("DELETE FROM plan_items WHERE day=?", (day,))
        for b in tl["blocks"]:
            self.db.execute("INSERT INTO plan_items(day,name,start_min,dur_min,fixed) VALUES(?,?,?,?,?)",
                            (day, b["name"], b["start"], b["dur"], b["fixed"]))
        self.clear_draft()
        return f"✅ Reja saqlandi ({len(tl['blocks'])} blok).\n" + self.push(day)

    def _disc(self):
        c = self.connectors.get("discipline") if self.connectors else None
        return c if c and c.configured else None

    def _task_payload(self, r) -> dict:
        add_days, m = divmod(r["start_min"], E.DAY)
        date = (datetime.fromisoformat(r["day"]) + timedelta(days=add_days)).date().isoformat()
        return {"title": r["name"], "date": date, "start_time": E.hhmm(m), "duration_min": r["dur_min"]}

    def push(self, day: str) -> str:
        c = self._disc()
        rows = self.db.query("SELECT * FROM plan_items WHERE day=? ORDER BY start_min", (day,))
        if c is None:
            return "Discipline ulanmagan: reja faqat shu yerda saqlandi (.env: DISCIPLINE_URL, FURQON_BRIDGE_KEY)."
        ok = queued = 0
        for i, r in enumerate(rows):
            if r["remote_id"]:
                continue
            p = self._task_payload(r)
            res = c.call("task.add", p)
            if res.ok:
                self.db.execute("UPDATE plan_items SET remote_id=? WHERE id=?", (res.data.get("task", {}).get("id"), r["id"]))
                ok += 1
            elif res.retryable:
                for r2 in rows[i:]:
                    if not r2["remote_id"]:
                        self.connectors.queue_task(**self._task_payload(r2))
                        queued += 1
                break
        msg = f"Discipline'ga {ok} ta vazifa yozildi."
        return msg + (f" Discipline hozir uxlab yotibdi: {queued} tasi navbatga qo'yildi, keyin o'zim yuboraman." if queued else "")

    # ---------- kun davomida ----------
    def _rows(self, day: str | None = None):
        return self.db.query("SELECT * FROM plan_items WHERE day=? ORDER BY start_min, id", (day or self.today(),))

    def _find(self, rows, name: str | None, statuses=("planned", "running")):
        cand = [r for r in rows if r["status"] in statuses]
        if name:
            n = name.lower().strip()
            hit = [r for r in cand if n in r["name"].lower() or r["name"].lower() in n]
            return hit[0] if hit else None
        run = [r for r in cand if r["status"] == "running"]
        if run:
            return run[0]
        nm = self.now_min()
        upcoming = [r for r in cand if r["start_min"] + r["dur_min"] > nm]
        return (upcoming or cand or [None])[0]

    def _apply_shift(self, rows, idx: int, new_end: int) -> list[str]:
        blocks = [dict(r) for r in rows]
        out = E.shift_after(blocks, idx, new_end)
        notes = []
        c = self._disc()
        for old, new in zip(rows, out):
            if new.get("moved"):
                self.db.execute("UPDATE plan_items SET start_min=? WHERE id=?", (new["start_min"], old["id"]))
                notes.append(f"{new['name']} → {E.hhmm(new['start_min'])}")
                if c and old["remote_id"]:
                    _, m = divmod(new["start_min"], E.DAY)
                    c.call("task.update", {"id": old["remote_id"], "start_time": E.hhmm(m)})
            if new.get("clash"):
                notes.append(f"⚠️ {new['name']} ({E.hhmm(new['start_min'])}) bilan to'qnashadi: qaysini qisqartiramiz?")
        return notes

    def start(self, name: str | None = None) -> str:
        rows = self._rows()
        if not rows:
            return "Bugun uchun reja yo'q. Daftar rasmini yuboring yoki /kun reja <matn>."
        r = self._find(rows, name, ("planned",))
        if r is None:
            return f"«{name}» nomli rejalangan blok topilmadi. /kun" if name else "Boshlanadigan blok qolmadi."
        nm = self.now_min()
        self.db.execute("UPDATE plan_items SET status='running', actual_start=? WHERE id=?", (nm, r["id"]))
        late = nm - r["start_min"]
        rows = self._rows()
        idx = next(i for i, x in enumerate(rows) if x["id"] == r["id"])
        notes = self._apply_shift(rows, idx, nm + r["dur_min"]) if late > 5 else []
        head = f"▶️ {r['name']} boshlandi ({E.hhmm(nm)}"
        head += f", rejadan {late} daqiqa kech)" if late > 5 else (")" if late >= -5 else f", {-late} daqiqa erta)")
        return head + (f"\nKeyingilarni moslab chiqdim: " + "; ".join(notes) if notes else "") + f"\nTugashi: {E.hhmm(nm + r['dur_min'])}"

    def finish(self, name: str | None = None) -> str:
        rows = self._rows()
        r = self._find(rows, name, ("running", "planned")) if rows else None
        if r is None:
            return "Tugatiladigan blok topilmadi. /kun"
        nm = self.now_min()
        self.db.execute("UPDATE plan_items SET status='done', actual_end=?, actual_start=COALESCE(actual_start, ?) WHERE id=?",
                        (nm, r["start_min"], r["id"]))
        rows = self._rows()
        idx = next(i for i, x in enumerate(rows) if x["id"] == r["id"])
        notes = self._apply_shift(rows, idx, nm)
        extra = ""
        c = self._disc()
        if c and r["remote_id"]:
            res = c.call("task.complete", {"id": r["remote_id"]})
            if res.ok:
                gained = res.data.get("reward", {}).get("gained")
                extra = f" (Discipline'da belgilandi{f', +{gained} XP' if gained else ''})"
        planned_end = r["start_min"] + r["dur_min"]
        diff = nm - planned_end
        msg = f"✅ {r['name']} tugadi{extra}."
        if diff <= -10:
            msg += f" Rejadan {-diff} daqiqa oldin tugatdingiz, bu vaqtni keyingisiga ishlatamiz."
        elif diff >= 10:
            msg += f" Rejadan {diff} daqiqa kech bo'ldi."
        if notes:
            msg += "\nMoslash: " + "; ".join(notes)
        nxt = next((x for x in self._rows() if x["status"] == "planned"), None)
        if nxt:
            msg += f"\nKeyingisi: {nxt['name']} {E.hhmm(nxt['start_min'])} ({E.dur(nxt['dur_min'])}). Boshlaymizmi?"
        else:
            msg += "\nBugungi reja tugadi 🎉"
        return msg

    def skip(self, name: str | None) -> str:
        rows = self._rows()
        r = self._find(rows, name, ("planned",)) if rows else None
        if r is None:
            return "Bunday blok topilmadi."
        self.db.execute("UPDATE plan_items SET status='skipped' WHERE id=?", (r["id"],))
        return f"⏭ {r['name']} o'tkazib yuborildi."

    def try_report(self, text: str) -> str | None:
        """«Gym boshladim» / «Qur'on tugatdim» kabi oddiy gaplarni (AI'siz) tushunadi. Faqat bugungi reja bor bo'lsa."""
        t = (text or "").strip()
        if len(t) > 60 or not self._rows():
            return None
        m = re.fullmatch(r"(?:men\s+)?(.{0,30}?)\s*(boshladim|boshlayapman|boshladik|tugatdim|tugadi|tugadik|bajardim|bo'ldi)[.! ]*", t, re.I)
        if not m:
            return None
        name, verb = m.group(1).strip(" ,"), m.group(2).lower()
        if name and not self._find(self._rows(), name, ("planned", "running")):
            return None
        return self.start(name or None) if verb.startswith("boshla") else self.finish(name or None)

    def text(self, day: str | None = None) -> str:
        rows = self._rows(day)
        if not rows:
            return "Bugun reja yo'q. Daftar yoki jadval rasmini yuboring, men o'qib, aniqlashtirib, Discipline'ga yozaman."
        mark = {"planned": "○", "running": "▶️", "done": "✔", "skipped": "⏭"}
        lines = [f"{mark[r['status']]} {E.hhmm(r['start_min'])}–{E.hhmm(r['start_min'] + r['dur_min'])} {r['name']}" for r in rows]
        done = sum(1 for r in rows if r["status"] == "done")
        return f"🗓 Bugungi reja ({done}/{len(rows)}):\n" + "\n".join(lines)

    def context(self) -> str:
        d = self.draft()
        if d:
            qs = self._questions(d)
            return ("KUN REJASI qoralamasi to'planmoqda" + (": hali kerak: " + "; ".join(qs) if qs else ": tasdiq kutilmoqda")
                    + ". Egasi shu haqida gapirsa, aniqlashtir.")
        rows = self._rows()
        if not rows:
            return ""
        run = [r for r in rows if r["status"] == "running"]
        nxt = [r for r in rows if r["status"] == "planned"]
        s = "Bugungi reja bor."
        if run:
            s += f" Hozir: {run[0]['name']}."
        if nxt:
            s += f" Keyingi: {nxt[0]['name']} {E.hhmm(nxt[0]['start_min'])}."
        return s

    def clear_today(self) -> str:
        n = self.db.execute("DELETE FROM plan_items WHERE day=?", (self.today(),)).rowcount
        self.clear_draft()
        return f"Reja tozalandi ({n} blok). Discipline'dagi vazifalar o'zgarmadi."
