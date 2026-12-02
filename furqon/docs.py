"""Hujjat yaratish: PowerPoint, Word, Excel, PDF. AI tuzilmani JSON qilib beradi, shu yerda haqiqiy fayl yig'iladi.
Fayl serverda 3 soat turadi, tasodifiy havola orqali yuklab olinadi (havolani bilgan kishigina)."""
from __future__ import annotations

import json
import logging
import re
import secrets
import time
from pathlib import Path

log = logging.getLogger("furqon.docs")

KINDS = {"pptx": "PowerPoint", "docx": "Word", "xlsx": "Excel", "pdf": "PDF"}
KEEP_S = 3 * 3600
MAX_BYTES = 8_000_000
_KIND_WORDS = (
    ("pptx", re.compile(r"taqdimot|prezentatsiya|presentation|slayd|slide|powerpoint|pptx", re.I)),
    ("xlsx", re.compile(r"excel|jadval|xlsx|spreadsheet|byudjet jadval", re.I)),
    ("docx", re.compile(r"\bword\b|docx|hujjat|ariza|maqola|esse|referat|resume|rezyume|xat\b", re.I)),
    ("pdf", re.compile(r"\bpdf\b", re.I)),
)
_ASK = re.compile(r"tayyorla|yarat|yoz|qilib ber|chiqar|make|create|generate|tuz\b|tuzib", re.I)


def detect_kind(text: str) -> str | None:
    t = text or ""
    if len(t) > 400 or not _ASK.search(t):
        return None
    for kind, rx in _KIND_WORDS:
        if rx.search(t):
            return kind
    return None


PROMPTS = {
    "pptx": '{"title":"...","slides":[{"title":"...","bullets":["...","..."],"notes":"..."}]}  (6-10 slayd, birinchisi sarlavha, har birida 3-5 qisqa band)',
    "docx": '{"title":"...","sections":[{"heading":"...","paragraphs":["..."],"bullets":["..."]}]}',
    "pdf": '{"title":"...","sections":[{"heading":"...","paragraphs":["..."],"bullets":["..."]}]}',
    "xlsx": '{"title":"...","sheets":[{"name":"...","rows":[["Ustun1","Ustun2"],["...", 12]]}]}  (birinchi qator sarlavha; sonlar son bo\'lsin; formulani "=SUM(B2:B9)" ko\'rinishida yozish mumkin)',
}


def _parse(text: str) -> dict | None:
    m = re.search(r"\{.*\}", text or "", re.S)
    if not m:
        return None
    try:
        d = json.loads(m.group(0))
        return d if isinstance(d, dict) else None
    except ValueError:
        return None


def ask_spec(router, kind: str, request: str) -> dict | None:
    sysmsg = ("Sen hujjat tuzuvchisan. Foydalanuvchi so'roviga mos TO'LIQ, aniq mazmunli hujjat tuzilmasini FAQAT JSON qilib qaytar (boshqa matn yo'q). "
              "Til: so'rov tilida (odatda o'zbekcha). Uydirma faktlar yozma; bilmasang umumiy, to'g'ri ma'lumot ber. Shakl: " + PROMPTS[kind])
    try:
        res = router.chat([{"role": "system", "content": sysmsg}, {"role": "user", "content": request[:600]}],
                          "smart", max_tokens=3500, temperature=0.4)
    except Exception:  # noqa: BLE001
        log.exception("hujjat AI xatosi")
        return None
    return _parse(res.text)


def _s(v, n=400) -> str:
    return " ".join(str(v if v is not None else "").split())[:n]


def build(kind: str, spec: dict, path: Path) -> None:
    title = _s(spec.get("title") or "Hujjat", 120)
    if kind == "pptx":
        from pptx import Presentation
        from pptx.util import Pt
        prs = Presentation()
        slides = spec.get("slides") or []
        if not slides:
            raise ValueError("slaydlar yo'q")
        for i, sl in enumerate(slides[:20]):
            layout = prs.slide_layouts[0 if i == 0 else 1]
            s = prs.slides.add_slide(layout)
            s.shapes.title.text = _s(sl.get("title") or title, 100)
            body = s.placeholders[1]
            tf = body.text_frame
            bullets = [_s(b, 220) for b in (sl.get("bullets") or [])][:7]
            if i == 0:
                tf.text = bullets[0] if bullets else ""
            else:
                tf.text = bullets[0] if bullets else ""
                for b in bullets[1:]:
                    tf.add_paragraph().text = b
                for p in tf.paragraphs:
                    for r in p.runs:
                        r.font.size = Pt(22)
            if sl.get("notes"):
                s.notes_slide.notes_text_frame.text = _s(sl["notes"], 1000)
        prs.save(str(path))
    elif kind == "docx":
        from docx import Document
        d = Document()
        d.add_heading(title, 0)
        for sec in (spec.get("sections") or [])[:30]:
            if sec.get("heading"):
                d.add_heading(_s(sec["heading"], 120), 1)
            for p in sec.get("paragraphs") or []:
                d.add_paragraph(_s(p, 3000))
            for b in sec.get("bullets") or []:
                d.add_paragraph(_s(b, 500), style="List Bullet")
        d.save(str(path))
    elif kind == "xlsx":
        from openpyxl import Workbook
        from openpyxl.styles import Font
        wb = Workbook()
        wb.remove(wb.active)
        sheets = spec.get("sheets") or []
        if not sheets:
            raise ValueError("varaqlar yo'q")
        for sh in sheets[:6]:
            ws = wb.create_sheet(_s(sh.get("name") or "Varaq", 28).replace("/", "-").replace("\\", "-") or "Varaq")
            for r, row in enumerate((sh.get("rows") or [])[:500], 1):
                for c, v in enumerate((row if isinstance(row, list) else [row])[:30], 1):
                    cell = ws.cell(row=r, column=c, value=v if isinstance(v, (int, float)) else _s(v, 500))
                    if r == 1:
                        cell.font = Font(bold=True)
            for col in ws.columns:
                w = max((len(str(c.value)) for c in col if c.value is not None), default=8)
                ws.column_dimensions[col[0].column_letter].width = min(max(w + 2, 8), 50)
        wb.save(str(path))
    elif kind == "pdf":
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import getSampleStyleSheet
        from reportlab.pdfbase import pdfmetrics
        from reportlab.pdfbase.ttfonts import TTFont
        from reportlab.platypus import ListFlowable, ListItem, Paragraph, SimpleDocTemplate, Spacer
        from xml.sax.saxutils import escape
        st = getSampleStyleSheet()
        for cand in ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/dejavu/DejaVuSans.ttf"):
            if Path(cand).exists():
                pdfmetrics.registerFont(TTFont("DJ", cand))
                for k in ("Normal", "Title", "Heading1", "BodyText"):
                    st[k].fontName = "DJ"
                break
        flow = [Paragraph(escape(title), st["Title"]), Spacer(1, 12)]
        for sec in (spec.get("sections") or [])[:30]:
            if sec.get("heading"):
                flow.append(Paragraph(escape(_s(sec["heading"], 120)), st["Heading1"]))
            for p in sec.get("paragraphs") or []:
                flow += [Paragraph(escape(_s(p, 3000)), st["BodyText"]), Spacer(1, 6)]
            if sec.get("bullets"):
                flow.append(ListFlowable([ListItem(Paragraph(escape(_s(b, 500)), st["BodyText"])) for b in sec["bullets"]], bulletType="bullet"))
        SimpleDocTemplate(str(path), pagesize=A4, title=title).build(flow)
    else:
        raise ValueError("noma'lum tur")


def _safe_name(title: str, kind: str) -> str:
    base = re.sub(r"[^\w\-]+", "_", title, flags=re.UNICODE).strip("_")[:40] or "hujjat"
    return f"{base}.{kind}"


def cleanup(folder: Path) -> None:
    now = time.time()
    for f in folder.glob("*/*"):
        try:
            if now - f.stat().st_mtime > KEEP_S:
                f.unlink()
                f.parent.rmdir()
        except OSError:
            pass


def make(folder: Path, router, kind: str, request: str) -> tuple[str | None, str]:
    """(havola yo'li, xabar). Muvaffaqiyatda yo'l /api/v1/dl/<token>/<nom>."""
    if kind not in KINDS:
        return None, "Hujjat turi noma'lum (pptx, docx, xlsx, pdf)."
    if router is None or router.active_count() == 0:
        return None, "AI ulanmagan, hujjat tuzib bo'lmaydi."
    folder.mkdir(parents=True, exist_ok=True)
    cleanup(folder)
    spec = ask_spec(router, kind, request)
    if not spec:
        return None, "AI hujjat tuzilmasini bera olmadi. Qayta urinib ko'ring yoki aniqroq yozing."
    token = secrets.token_hex(16)
    d = folder / token
    d.mkdir()
    name = _safe_name(_s(spec.get("title"), 60), kind)
    path = d / name
    try:
        build(kind, spec, path)
    except Exception as e:  # noqa: BLE001
        log.exception("hujjat qurish xatosi")
        return None, f"Fayl yig'ilmadi: {type(e).__name__}"
    if path.stat().st_size > MAX_BYTES:
        path.unlink()
        return None, "Fayl juda katta chiqdi."
    return f"/api/v1/dl/{token}/{name}", f"{KINDS[kind]} fayli tayyor: «{_s(spec.get('title'), 60)}»"
