"""Neyron xotira tarmog'i: assotsiativ graf.
  - NEYRON = tushuncha (mavzu, so'z, odat). Takrorlangan tushuncha avtomatik yangi neyron bo'ladi.
  - SINAPS = ikki tushuncha bir xabarda birga kelsa kuchayadigan bog'lanish (Hebb qoidasi: birga yonganlar bog'lanadi).
  - SO'NISH = ishlatilmasa vaqt o'tishi bilan zaiflashadi (neyron yarim umri 30 kun, sinaps 60 kun).
  - ESLASH = xabardagi tushunchalardan bog'lanishlar bo'ylab tarqaluvchi faollik (spreading activation).
Bu biologik neyron ham, chuqur o'qitilgan model ham EMAS: oddiy, tekshiriladigan, sizga ko'rinadigan assotsiativ xotira."""
from __future__ import annotations

import re
from datetime import datetime, timezone

from ..memory.textparse import has_secret

UTC = timezone.utc
NEURON_HALF_LIFE_D = 30.0
SYNAPSE_HALF_LIFE_D = 60.0
MAX_NEURONS = 400
MAX_SEEDS = 1500
MAX_CONCEPTS_PER_MSG = 12
LEARN_RATE = 0.15
FORGET_BELOW = 0.05   # ~4 yarim-umrdan keyin ishlatilmagan neyron unutiladi

# Darrov neyron bo'ladigan mavzular (takrorlanishini kutmaydi)
LEXICON = {
    "ielts", "listening", "speaking", "reading", "writing", "band", "grammar", "vocabulary", "essay", "mock", "toefl",
    "sport", "mashq", "yugurish", "uyqu", "suv", "kayfiyat", "energiya", "charchoq", "stress", "maqsad", "odat",
    "imtihon", "dars", "kitob", "loyiha", "dastur", "kod", "pul", "ish", "oila", "do'st", "sog'liq", "ovqat",
}
STOP = {
    "bugun", "kecha", "ertaga", "nima", "qanday", "uchun", "bilan", "lekin", "yana", "bo'ldi", "qildim", "menga", "senga",
    "keyin", "oldin", "shunday", "mening", "sening", "bizning", "ham", "emas", "kerak", "mumkin", "juda", "biroz",
    "bitta", "ikkita", "hozir", "qilib", "qilish", "bo'lsa", "bo'lib", "bo'ladi", "haqida", "ayting", "aytib", "bering",
    "this", "that", "with", "have", "from", "what", "your", "they", "will", "would", "there", "about",
}
_SUFFIX = ("larni", "lardan", "larga", "larda", "lari", "lar", "ning", "dagi", "dan", "ga", "da", "ni")
_WORD = re.compile(r"[a-zA-Z'‘’`ʻ]{4,}")


# ---- Katta mavzu va davr neyronlari: bir marta yaratiladi, deyarli unutilmaydi, ularga faktlar bog'lanadi ----
DURABLE_KINDS = ("theme", "era")
DURABLE_HALF_LIFE_D = 730.0
MAX_FACTS = 14
TOPICS: dict[str, tuple[str, ...]] = {
    "maktab": ("maktab", "o'qituvchi", "sinfdosh", "sinf rahbar", "direktor", "школ", "school", "teacher", "classmate"),
    "universitet": ("universitet", "institut", "talaba", "bakalavr", "magistr", "kurs ish", "diplom", "university", "college"),
    "oila": ("oila", "otam", "onam", "akam", "ukam", "opam", "singlim", "bobom", "buvim", "farzand", "o'g'lim", "qizim", "ota-ona", "family"),
    "do'stlar": ("do'st", "o'rtoq", "guruhdosh", "friend"),
    "ish va karyera": ("ishxona", "kompaniya", "maosh", "mijoz", "lavozim", "ishga ", "ishdan", "intervyu", "career", "job ", "salary"),
    "sog'liq": ("kasal", "shifokor", "vrach", "dori", "kasalxona", "og'riq", "sog'liq", "operatsiya", "health", "doctor"),
    "sevgi va munosabat": ("sevgi", "sevgan", "sevaman", "uylan", "turmush", "nikoh", "munosabat", "yigit", "qiz do'st", "love"),
    "sayohat": ("sayohat", "safar", "mehmonxona", "aeroport", "viza", "reys", "travel", "trip"),
    "ingliz tili va IELTS": ("ielts", "toefl", "ingliz tili", "grammar", "vocabulary", "speaking", "writing", "listening", "reading"),
    "sport": ("sport", "futbol", "yugur", "zalga", "mashq", "gym", "workout"),
    "din va ibodat": ("namoz", "ro'za", "masjid", "qur'on", "quron", "duo", "haj", "umra", "imom"),
    "pul va moliya": ("qarz", "kredit", "daromad", "jamg'arma", "investitsiya", "pul ", "budjet", "money"),
    "dasturlash va loyihalar": ("dastur", "python", "android", "github", "server", "loyiha", "startap", "code", "coding"),
    "maqsad va orzular": ("orzu", "maqsad", "reja", "dream", "goal"),
    "bolalik": ("bolalik", "bolaligim", "bog'cha", "childhood"),
    "harbiy xizmat": ("armiya", "harbiy"),
}
_YEAR = re.compile(r"(?<!\d)(19[5-9]\d|20[0-3]\d)(?!\d)")


def detect_topics(text: str) -> list[str]:
    low = " " + (text or "").lower().translate(str.maketrans({"ʻ": "'", "ʼ": "'", "‘": "'", "’": "'", "`": "'"})) + " "
    out = []
    for label, stems in TOPICS.items():
        for st in stems:
            if st in low:
                out.append(label)
                break
    return out


def detect_years(text: str) -> list[str]:
    seen = []
    for y in _YEAR.findall(text or ""):
        if y not in seen:
            seen.append(y)
    return seen[:3]


def _hl(kind: str) -> float:
    return DURABLE_HALF_LIFE_D if kind in DURABLE_KINDS else NEURON_HALF_LIFE_D


def _now() -> datetime:
    return datetime.now(UTC)


def _iso(dt: datetime) -> str:
    return dt.isoformat(timespec="seconds")


def _norm(w: str) -> str:
    w = w.lower().replace("‘", "'").replace("’", "'").replace("`", "'").replace("ʻ", "'")
    if w in LEXICON:
        return w
    for suf in _SUFFIX:
        if w.endswith(suf) and len(w) - len(suf) >= 4:
            return w[: -len(suf)]
    return w


def extract_concepts(text: str, known: set[str] | None = None) -> list[str]:
    """Xabardan nomzod tushunchalar (tartib saqlanadi, takrorsiz). Buyruq va maxfiy matn bo'sh qaytaradi."""
    t = (text or "").strip()
    if not t or t.startswith("/") or has_secret(t):
        return []
    out, seen = [], set()
    for m in _WORD.findall(t):
        w = _norm(m).strip("'")
        if len(w) < 4 or w in STOP or w in seen:
            continue
        seen.add(w)
        out.append(w)
        if len(out) >= MAX_CONCEPTS_PER_MSG:
            break
    return out


def decay(value: float, last_iso: str, half_life_d: float, now: datetime) -> float:
    try:
        days = max(0.0, (now - datetime.fromisoformat(last_iso)).total_seconds() / 86400)
    except ValueError:
        days = 0.0
    return value * (0.5 ** (days / half_life_d))


class NeuronGraph:
    def __init__(self, db):
        self.db = db

    # ---------- o'rganish ----------
    def _known(self) -> set[str]:
        out = set(LEXICON)
        try:
            out |= {r["norm"] for r in self.db.query("SELECT norm FROM vocab LIMIT 3000")}
        except Exception:  # noqa: BLE001
            pass
        return out

    def observe(self, text: str, now: datetime | None = None) -> dict:
        """Xabarni qayta ishlaydi: neyronlarni yoqadi, yangisini yaratadi, sinapslarni kuchaytiradi."""
        now = now or _now()
        concepts = extract_concepts(text)
        tinfo = self._observe_topics(text, now)
        if not concepts:
            return {"fired": tinfo["fired"], "created": tinfo["created"]}
        known = self._known()
        snippet = " ".join(text.split())[:120]
        fired_ids, fired_labels, created = [], [], []
        handled = set(tinfo["fired"])
        for c in concepts:
            if c in handled:
                continue
            row = self.db.query("SELECT id, weight, last_fire FROM neurons WHERE label=?", (c,))
            if row:
                nid = int(row[0]["id"])
                w = decay(float(row[0]["weight"]), row[0]["last_fire"], NEURON_HALF_LIFE_D, now) + 1.0
                self.db.execute("UPDATE neurons SET weight=?, fires=fires+1, last_text=?, last_fire=? WHERE id=?",
                                (min(w, 50.0), snippet, _iso(now), nid))
            else:
                seed = self.db.query("SELECT n FROM seeds WHERE label=?", (c,))
                n = (int(seed[0]["n"]) if seed else 0) + 1
                if c in known or n >= 2:
                    kind = "vocab" if c in known and c not in LEXICON else ("topic" if c in LEXICON else "concept")
                    cur = self.db.execute(
                        "INSERT INTO neurons(label,kind,weight,fires,last_text,created,last_fire) VALUES(?,?,?,?,?,?,?)",
                        (c, kind, 1.0, 1, snippet, _iso(now), _iso(now)))
                    nid = int(cur.lastrowid)
                    created.append(c)
                    self.db.execute("DELETE FROM seeds WHERE label=?", (c,))
                else:
                    self.db.execute("INSERT INTO seeds(label,n,last_text,last_seen) VALUES(?,?,?,?) "
                                    "ON CONFLICT(label) DO UPDATE SET n=n+1, last_text=excluded.last_text, last_seen=excluded.last_seen",
                                    (c, 1, snippet, _iso(now)))
                    continue
            fired_ids.append(nid)
            fired_labels.append(c)
        for i in range(len(fired_ids)):
            for j in range(i + 1, len(fired_ids)):
                a, b = sorted((fired_ids[i], fired_ids[j]))
                row = self.db.query("SELECT weight, last_fire FROM synapses WHERE a=? AND b=?", (a, b))
                if row:
                    w = decay(float(row[0]["weight"]), row[0]["last_fire"], SYNAPSE_HALF_LIFE_D, now)
                    w = w + LEARN_RATE * (1.0 - w)                       # Hebb: birga yonsa kuchayadi, 1.0 dan oshmaydi
                    self.db.execute("UPDATE synapses SET weight=?, fires=fires+1, last_fire=? WHERE a=? AND b=?",
                                    (w, _iso(now), a, b))
                else:
                    self.db.execute("INSERT INTO synapses(a,b,weight,fires,last_fire) VALUES(?,?,?,?,?)",
                                    (a, b, LEARN_RATE, 1, _iso(now)))
        self.prune(now)
        return {"fired": tinfo["fired"] + fired_labels, "created": tinfo["created"] + created}

    # ---------- mavzu va davr neyronlari ----------
    def _durable(self, label: str, kind: str, snippet: str, now: datetime) -> tuple[int, bool]:
        row = self.db.query("SELECT id, weight, last_fire, kind FROM neurons WHERE label=?", (label,))
        if row:
            nid = int(row[0]["id"])
            w = decay(float(row[0]["weight"]), row[0]["last_fire"], DURABLE_HALF_LIFE_D, now) + 1.0
            self.db.execute("UPDATE neurons SET weight=?, fires=fires+1, last_text=?, last_fire=?, kind=? WHERE id=?",
                            (min(w, 50.0), snippet, _iso(now), kind, nid))
            return nid, False
        cur = self.db.execute("INSERT INTO neurons(label,kind,weight,fires,last_text,created,last_fire) VALUES(?,?,?,?,?,?,?)",
                              (label, kind, 2.0, 1, snippet, _iso(now), _iso(now)))
        return int(cur.lastrowid), True

    def _link(self, a: int, b: int, now: datetime, strength: float = 0.5) -> None:
        a, b = sorted((a, b))
        row = self.db.query("SELECT weight, last_fire FROM synapses WHERE a=? AND b=?", (a, b))
        if row:
            w = decay(float(row[0]["weight"]), row[0]["last_fire"], SYNAPSE_HALF_LIFE_D, now)
            self.db.execute("UPDATE synapses SET weight=?, fires=fires+1, last_fire=? WHERE a=? AND b=?",
                            (w + LEARN_RATE * (1.0 - w), _iso(now), a, b))
        else:
            self.db.execute("INSERT INTO synapses(a,b,weight,fires,last_fire) VALUES(?,?,?,?,?)", (a, b, strength, 1, _iso(now)))

    def add_fact(self, nid: int, text: str, now: datetime) -> None:
        t = " ".join(text.split())[:300]
        if len(t) < 12 or self.db.query("SELECT 1 FROM neuron_facts WHERE neuron_id=? AND text=?", (nid, t)):
            return
        self.db.execute("INSERT INTO neuron_facts(neuron_id,text,created) VALUES(?,?,?)", (nid, t, _iso(now)))
        self.db.execute("DELETE FROM neuron_facts WHERE neuron_id=? AND id NOT IN "
                        "(SELECT id FROM neuron_facts WHERE neuron_id=? ORDER BY id DESC LIMIT ?)", (nid, nid, MAX_FACTS))

    def _observe_topics(self, text: str, now: datetime) -> dict:
        """«2019-yil maktab yillari» kabi gap: «maktab» va «2019-yil» neyronlari + ularning birikmasi «2019 · maktab».
        Keyin maktabga oid har qanday gap shu neyronlarga tushadi va fakt sifatida eslab qolinadi."""
        t = (text or "").strip()
        if not t or t.startswith("/") or has_secret(t):
            return {"fired": [], "created": []}
        topics, years = detect_topics(t), detect_years(t)
        if not topics and not years:
            return {"fired": [], "created": []}
        snippet = " ".join(t.split())[:120]
        fired, created, ids = [], [], {}
        for tp in topics:
            nid, new = self._durable(tp, "theme", snippet, now)
            ids[tp] = nid
            fired.append(tp)
            if new:
                created.append(tp)
        for y in years:
            lab = f"{y}-yil"
            nid, new = self._durable(lab, "era", snippet, now)
            ids[lab] = nid
            fired.append(lab)
            if new:
                created.append(lab)
        targets = []
        for y in years:
            for tp in topics:
                lab = f"{y} · {tp}"
                nid, new = self._durable(lab, "era", snippet, now)
                ids[lab] = nid
                fired.append(lab)
                if new:
                    created.append(lab)
                self._link(nid, ids[tp], now, 0.7)
                self._link(nid, ids[f"{y}-yil"], now, 0.7)
                targets.append(nid)
        for tp in topics:
            for tp2 in topics:
                if tp < tp2:
                    self._link(ids[tp], ids[tp2], now, 0.3)
        if not targets:
            targets = [ids[x] for x in ids]
        if not t.rstrip().endswith("?"):
            for nid in targets:
                self.add_fact(nid, t, now)
        return {"fired": fired, "created": created}

    def backfill_topics(self, limit: int = 4000) -> int:
        """Bir martalik: oldingi xabarlardan mavzu/davr neyronlarini va faktlarni tiklaydi."""
        if (self.db.get_setting("neuron_topics_v1", "") or "") == "done":
            return 0
        n = 0
        for r in self.db.query("SELECT ts, text FROM inbox WHERE kind='text' AND text<>'' ORDER BY id LIMIT ?", (limit,)):
            try:
                when = datetime.fromisoformat(r["ts"])
                if when.tzinfo is None:
                    when = when.replace(tzinfo=UTC)
            except ValueError:
                when = _now()
            if self._observe_topics(r["text"], when)["fired"]:
                n += 1
        self.db.set_setting("neuron_topics_v1", "done")
        return n

    def facts_for(self, nid: int, limit: int = 3) -> list[str]:
        return [r["text"] for r in self.db.query("SELECT text FROM neuron_facts WHERE neuron_id=? ORDER BY id DESC LIMIT ?", (nid, limit))]

    def prune(self, now: datetime | None = None) -> int:
        """Chegaradan oshsa eng zaif neyronlarni (va ularning sinapslarini) o'chiradi; eski urug'larni tozalaydi."""
        now = now or _now()
        removed = 0
        for r in self.db.query("SELECT id, weight, last_fire FROM neurons WHERE kind NOT IN ('theme','era')"):   # uzoq ishlatilmasa unutiladi
            if decay(float(r["weight"]), r["last_fire"], NEURON_HALF_LIFE_D, now) < FORGET_BELOW:
                self.forget_id(int(r["id"]))
                removed += 1
        n = int(self.db.query("SELECT COUNT(*) n FROM neurons WHERE kind NOT IN ('theme','era')")[0]["n"])
        if n > MAX_NEURONS:
            rows = self.db.query("SELECT id, weight, last_fire FROM neurons WHERE kind NOT IN ('theme','era')")
            ranked = sorted(rows, key=lambda r: decay(float(r["weight"]), r["last_fire"], NEURON_HALF_LIFE_D, now))
            for r in ranked[: n - MAX_NEURONS]:
                self.forget_id(int(r["id"]))
                removed += 1
        self.db.execute("DELETE FROM seeds WHERE label IN (SELECT label FROM seeds ORDER BY last_seen LIMIT "
                        "MAX(0, (SELECT COUNT(*) FROM seeds) - ?))", (MAX_SEEDS,))
        self.db.execute("DELETE FROM synapses WHERE weight < 0.02")
        return removed

    def forget_id(self, nid: int) -> None:
        self.db.execute("DELETE FROM synapses WHERE a=? OR b=?", (nid, nid))
        self.db.execute("DELETE FROM neuron_facts WHERE neuron_id=?", (nid,))
        self.db.execute("DELETE FROM neurons WHERE id=?", (nid,))

    def forget(self, label: str) -> bool:
        row = self.db.query("SELECT id FROM neurons WHERE label=?", (_norm(label.strip()),))
        if not row:
            return False
        self.forget_id(int(row[0]["id"]))
        return True

    # ---------- eslash ----------
    def recall(self, text: str, k: int = 6, now: datetime | None = None) -> dict:
        """Xabardagi tushunchalardan bog'lanishlar bo'ylab tarqalish. {'active': [...], 'related': [(label, score)]}"""
        now = now or _now()
        concepts = extract_concepts(text)
        tps, yrs = detect_topics(text), detect_years(text)
        concepts += tps + [f"{y}-yil" for y in yrs] + [f"{y} · {tp}" for y in yrs for tp in tps]
        if not concepts:
            return {"active": [], "related": []}
        marks = ",".join("?" * len(concepts))
        active = self.db.query(f"SELECT * FROM neurons WHERE label IN ({marks})", concepts)
        if not active:
            return {"active": [], "related": []}
        ids = {int(r["id"]): decay(float(r["weight"]), r["last_fire"], _hl(r["kind"]), now) for r in active}
        scores: dict[int, float] = {}
        for nid, aw in ids.items():
            for s in self.db.query("SELECT a, b, weight, last_fire FROM synapses WHERE a=? OR b=?", (nid, nid)):
                other = int(s["b"] if int(s["a"]) == nid else s["a"])
                if other in ids:
                    continue
                sw = decay(float(s["weight"]), s["last_fire"], SYNAPSE_HALF_LIFE_D, now)
                scores[other] = scores.get(other, 0.0) + min(aw, 10.0) * sw
        related = []
        for oid, sc in sorted(scores.items(), key=lambda x: -x[1])[:k]:
            r = self.db.query("SELECT label, weight, last_fire, kind FROM neurons WHERE id=?", (oid,))
            if r and decay(float(r[0]["weight"]), r[0]["last_fire"], _hl(r[0]["kind"]), now) > 0.05:
                related.append((r[0]["label"], round(sc, 2)))
        return {"active": [r["label"] for r in active], "related": related, "ids": list(ids)}

    def context(self, text: str) -> str:
        rc = self.recall(text)
        if not rc["active"]:
            return ""
        s = "Xotira tarmog'idan (sen bilan oldin shu mavzular birga kelgan): " + ", ".join(rc["active"])
        if rc["related"]:
            s += " ← bog'liq: " + ", ".join(label for label, _ in rc["related"])
        facts: list[str] = []
        ids = list(rc.get("ids", []))
        for label, _ in rc["related"]:                       # mavzu aytilsa, unga bog'liq davr («2019 · maktab») faktlari ham keladi
            row = self.db.query("SELECT id FROM neurons WHERE label=? AND kind='era'", (label,))
            if row:
                ids.append(int(row[0]["id"]))
        for nid in ids[:8]:
            for f in self.facts_for(nid, 2):
                if f not in facts:
                    facts.append(f)
        if facts:
            s += "\nEgasi shu mavzularda oldin aytgan gaplar: " + " | ".join(f[:160] for f in facts[:6])
        return s[:1100]

    # ---------- ko'rsatish ----------
    def stats(self) -> dict:
        n = int(self.db.query("SELECT COUNT(*) n FROM neurons")[0]["n"])
        s = int(self.db.query("SELECT COUNT(*) n FROM synapses")[0]["n"])
        return {"neurons": n, "synapses": s, "seeds": int(self.db.query("SELECT COUNT(*) n FROM seeds")[0]["n"])}

    def top(self, limit: int = 8, now: datetime | None = None):
        now = now or _now()
        rows = self.db.query("SELECT * FROM neurons")
        return sorted(rows, key=lambda r: -decay(float(r["weight"]), r["last_fire"], _hl(r["kind"]), now) - (3.0 if r["kind"] in DURABLE_KINDS else 0))[:limit]

    def strongest_links(self, limit: int = 6, now: datetime | None = None):
        now = now or _now()
        rows = self.db.query("SELECT s.a, s.b, s.weight, s.last_fire, x.label la, y.label lb FROM synapses s "
                             "JOIN neurons x ON x.id=s.a JOIN neurons y ON y.id=s.b")
        rows = sorted(rows, key=lambda r: -decay(float(r["weight"]), r["last_fire"], SYNAPSE_HALF_LIFE_D, now))
        return rows[:limit]

    def graph(self, limit: int = 40, now: datetime | None = None) -> dict:
        """Ilova ekrani uchun: eng kuchli neyronlar (0..1 og'irlik) va ular orasidagi bog'lar (indeks bo'yicha)."""
        now = now or _now()
        rows = self.top(400, now)
        durable = [r for r in rows if r["kind"] in DURABLE_KINDS][:max(12, limit - 12)]
        other = [r for r in rows if r["kind"] not in DURABLE_KINDS and int(r["fires"]) >= 3][:max(0, limit - len(durable))]
        top = durable + other
        idx = {int(r["id"]): i for i, r in enumerate(top)}
        nodes = [{"label": r["label"], "k": r["kind"],
                  "w": round(max(min(decay(float(r["weight"]), r["last_fire"], _hl(r["kind"]), now) / 10.0, 1.0),
                                 0.5 if r["kind"] in DURABLE_KINDS else 0), 2)} for r in top]
        links = []
        if idx:
            marks = ",".join("?" * len(idx))
            for s in self.db.query(f"SELECT a, b, weight FROM synapses WHERE a IN ({marks}) AND b IN ({marks})", list(idx) * 2):
                links.append({"a": idx[int(s["a"])], "b": idx[int(s["b"])], "w": round(min(float(s["weight"]) / 10.0, 1.0), 2)})
        return {"nodes": nodes, "links": links[:120]}

    def text(self, now: datetime | None = None) -> str:
        now = now or _now()
        st = self.stats()
        if st["neurons"] == 0:
            return ("Xotira tarmog'i hali bo'sh. Siz bilan gaplashgan sari mavzular takrorlansa, o'zi neyron yaratadi "
                    f"(kuzatilayotgan nomzodlar: {st['seeds']}).")
        lines = [f"Neyronlar: {st['neurons']} | Bog'lanishlar: {st['synapses']} | Nomzodlar: {st['seeds']}", "", "Eng faol tushunchalar:"]
        for r in self.top(8, now):
            w = decay(float(r["weight"]), r["last_fire"], _hl(r["kind"]), now)
            nf = int(self.db.query("SELECT COUNT(*) n FROM neuron_facts WHERE neuron_id=?", (int(r["id"]),))[0]["n"])
            lines.append(f"• {r['label']} ({r['kind']}, kuch {w:.1f}, {r['fires']} marta" + (f", {nf} ta fakt" if nf else "") + ")")
        links = self.strongest_links(6, now)
        if links:
            lines.append("\nEng kuchli bog'lanishlar:")
            for r in links:
                w = decay(float(r["weight"]), r["last_fire"], SYNAPSE_HALF_LIFE_D, now)
                lines.append(f"• {r['la']} ↔ {r['lb']} ({w:.2f})")
        lines.append("\nO'chirish: /brain forget <so'z>")
        return "\n".join(lines)
