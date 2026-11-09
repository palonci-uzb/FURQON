"""AI ma'noni tushunadi: egasi oddiy gapirsa («ertaga 9 da dentist eslat»), AI javob oxiriga [[amal: /remind ...]] qo'shadi,
tizim uni TEKSHIRIB, haqiqiy buyruq sifatida bajaradi va natijani o'zi xabar qiladi.

Xavfsizlik darajalari:
- O'QISH (/today, /tasks ...): hamma vaqt.
- YOZISH, qaytariladigan va past xavfli (/remind, /task, /log, /addword ...): bajariladi, natija ko'rsatiladi.
- Telefon boshqaruvi, skill yaratish, /control, o'chirish: bu yo'l bilan HECH QACHON (alohida tasdiq yo'li bor).
Amal faqat egasining o'z xabaridan keladi; fayl/rasm/xotira matnidan emas."""
from __future__ import annotations

import re

READ = {"/today", "/week", "/tasks", "/brain", "/memory", "/vocab", "/goals", "/habits", "/alarms", "/reminders",
        "/facts", "/mistakes", "/results", "/aiosinfo", "/plan", "/strategy", "/apps", "/usage"}
NOARG = {"/apps", "/usage"}      # faqat ko'rish: argumentli (qo'shish/o'chirish) variantini AI orqali bajarmaymiz
ONLY_ARGS = {"/model": {"smart", "fast"}}   # faqat shu qiymatlar bilan
WRITE = {"/remind", "/alarm", "/log", "/addword", "/remember", "/task", "/mood", "/sleep", "/energy", "/kun"}
ALLOWED = READ | WRITE | set(ONLY_ARGS)
MAX_PER_REPLY = 3
MARK = re.compile(r"\[\[\s*amal\s*:\s*(/[a-z]{2,12})(?:\s+([^\]\n]{0,200}))?\s*\]\]", re.I)

CATALOG = (
    "AMALLAR (egang oddiy gapirib buyruq berishi mumkin; sen ma'noni tushunib, javobingning ENG OXIRIGA, har amal uchun "
    "alohida qatorda [[amal: /buyruq argument]] yoz. Tizim uni bajaradi va natijani o'zi xabar qiladi, sen «bajardim» dema. "
    "Aniq bo'lmasa amal yozma, avval so'ra. Bitta javobda 3 tadan ko'p emas.)\n"
    "Eslatma: /remind <vaqt> <matn> (ertaga 9:00 Dentist; 30 daqiqadan keyin Choy; har kuni 07:00 Suv ich)\n"
    "Budilnik: /alarm <vaqt> · Vazifa (Discipline): /task <vaqt yoki sana> <nom> [N daqiqa] (21:00 Ingliz tili; ertaga 09:30 Sport 45 daqiqa)\n"
    "Kundalik yozuv: /log <matn> · /sleep 7 · /mood 4 · /energy 3 · So'z: /addword crucial - muhim · Fakt: /remember <matn>\n"
    "Kun rejasi: /kun (ko'rish) · /kun boshla <nom> · /kun tugadi <nom> (egang «Gym boshladim» desa)\n"
    "Ko'rish: /today /week /tasks /goals /habits /alarms /reminders /facts /mistakes /results /brain /memory /vocab /apps /usage (ilovalar va ishlatish vaqti)\n"
    "AI darajasi: /model smart (sifatliroq) yoki /model fast (tezroq): egang «modelni o'zgartir», «tezroq javob ber» desa\n"
    "Telefonni boshqarish, o'chirish yoki boshqa sozlamani o'zgartirish uchun amal YOZMA."
)


def extract(text: str) -> tuple[str, list[tuple[str, str]]]:
    """Javobdan amal belgilarini ajratadi. Qaytaradi: (ko'rinadigan matn, [(buyruq, argument)])."""
    acts: list[tuple[str, str]] = []
    for m in MARK.finditer(text or ""):
        cmd = m.group(1).lower()
        arg = " ".join((m.group(2) or "").split())[:200]
        if cmd in ONLY_ARGS and arg.lower() not in ONLY_ARGS[cmd]:
            continue
        if cmd in ALLOWED and not (cmd in NOARG and arg) and "[[" not in arg and (cmd, arg) not in acts and len(acts) < MAX_PER_REPLY:
            acts.append((cmd, arg))
    clean = MARK.sub("", text or "")
    clean = re.sub(r"\n{3,}", "\n\n", clean).strip()
    return clean, acts
