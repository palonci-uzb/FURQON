# 7-bosqich: Connectors (AIOS, Discipline, Exercise)

## Nima qiladi
- **AIOS**: FURQON'dagi lug'at (ma'nosi bor, maxfiy emas) avtomatik AIOS'ning «FURQON» kategoriyasiga tushadi. `/aiosinfo` AIOS holatini ko'rsatadi (so'zlar, takrorlash, streak, XP, zaif joylar). AI shu ma'lumotni suhbatda ham biladi.
- **Discipline**: `/task 21:00 Ingliz takrori`, `/tasks`, `/taskdone 12`. Discipline javob bermasa (Render uxlab yotgan) vazifa navbatga tushadi va o'zi qayta yuboriladi.
- **Exercise**: loyihani yuborganingizdan keyin ulanadi. FURQON tomoni tayyor: `/log 45 daqiqa sport qildim` yozuvlari `workout.add` bo'lib navbatga tushadi (EXERCISE_URL qo'yilsa).

## Qanday ishlaydi (xavfsizlik)
Ilovalar Telegram initData yoki sessiya bilan kirishadi, FURQON esa ularni ishlata olmaydi. Shuning uchun **imzolangan server-server ko'prik**:
- har so'rov HMAC-SHA256 bilan imzolanadi (usul, yo'l+query, tana, foydalanuvchi, vaqt, nonce);
- tana/yo'l o'zgartirilsa imzo buziladi; 5 daqiqadan eski va takrorlangan so'rov rad etiladi;
- kalit (`FURQON_BRIDGE_KEY`, 24+ belgi) yo'q bo'lsa ko'prik loyiha tomonida butunlay **o'chiq** (404);
- foydalanuvchi Telegram ID orqali topiladi va loyihaning o'z ruxsat tekshiruvidan o'tadi (AIOS: `access.is_allowed`, Discipline: `users.telegram_id` bog'langan bo'lishi kerak);
- ko'prik faqat ro'yxatdagi amallarni biladi (ping, summary, vocab/add, tasks, complete, workouts). Boshqa hech narsa ochilmagan.
- parol/token/kalit ko'rinishidagi so'zlar hech qachon yuborilmaydi.

Yuborish ishonchli: outbox jadvali (migratsiya 7), har amalga idem-kalit, backoff (30 s → 6 soat), 8 urinishdan keyin «muvaffaqiyatsiz» va Telegram xabari. 4 ketma-ket xatodan keyin 2 daqiqa to'xtaydi (osilib qolmaslik uchun). `/connectors retry` muvaffaqiyatsizlarni qayta navbatga qo'yadi.

## O'rnatish (5 qadam)
1. Kalit: `python tools\make_bridge_key.py` (ekranda ko'rinadi, hech qayerga yozilmaydi).
2. **AIOS**: `bridges\APPLY_AIOS.bat "C:\yo'l\AIOS"` → AIOS papkasida `python test_aios_bridge.py` (17 ta sinov o'tishi kerak) → GitHub'ga push.
3. **Discipline**: `bridges\APPLY_DISCIPLINE.bat "C:\yo'l\discipline"` → Discipline papkasida `pytest tests/test_furqon_bridge.py` → push.
4. Render'da AIOS va Discipline muhit o'zgaruvchisi: `FURQON_BRIDGE_KEY=<kalit>`. Redeploy.
5. FURQON `.env`: `FURQON_BRIDGE_KEY`, `AIOS_URL=https://aios-sening.onrender.com`, `DISCIPLINE_URL=...`. Botda `/connectors`.

Patch skriptlari xavfsiz: zaxira nusxa (`*.furqon.bak`) oladi, ikki marta ishlatsa buzmaydi, kutilgan joy topilmasa hech narsa o'zgartirmaydi, `--undo` bilan qaytaradi.

Discipline akkaunti Telegram bilan bog'langan bo'lishi kerak (Mini App orqali bir marta kiring), aks holda ko'prik 403 qaytaradi.

## Nima sinalgan va nima SINALMAGAN
- FURQON tomoni: `python tools\test_stage7.py` (32 ta oflayn sinov).
- AIOS ko'prigi: **haqiqiy AIOS kodi va serveriga** qarshi sinalgan (17 ta, shu jumladan keep-alive xatosi topilib tuzatilgan). `AIOS_DIR` bilan FURQON klienti ham haqiqiy HTTP orqali sinalgan.
- Discipline ko'prigi: kod yozilgan va patch skripti nusxada ishlatib ko'rilgan, lekin **Discipline'ni bu yerda ishga tushirib bo'lmadi** (flask_sqlalchemy o'rnatib bo'lmadi). `tests/test_furqon_bridge.py` sizning kompyuteringizda `pytest` bilan birinchi marta ishga tushadi. Yiqilsa, xatoni yuboring, tuzataman.
- Render uyqudan uyg'onish (30-60 s) simulyatsiya qilingan (timeout/qayta urinish), haqiqiy Render'da sinalmagan.
