# FURQON AI OS v1.0 (10-bosqich: Security)

Shaxsiy AI operatsion tizimi.

**1-bosqich:** tuzilma, baza, Telegram bot (faqat egasiga), **inbox**, health server.
**3-bosqich (shu):** Notification Center: eslatma, budilnik, Android ilova uchun server tomoni (pastda).
**2-bosqich:** AI Router. Bir nechta bepul AI provayderi zanjir bo'lib ishlaydi: biri limitga yetsa yoki xato bersa,
keyingisiga o'zi o'tadi. Botga yozsangiz AI javob beradi, suhbatni eslab turadi, rasm tashlasangiz o'qiydi.

## 3-bosqich: Notification Center

Bildirishnoma va budilnik **Android ilova** uchun (4-bosqichda quriladi). Baza va mantiq Render'da, ilova faqat
ko'rsatadi va jiringlatadi. Ilova hali yo'q paytda Telegram vaqtinchalik kanal bo'lib turadi, shuning uchun hozir ham sinab ko'rish mumkin.

- **Eslatma:** `/remind ertaga 9:00 Dentist`, `/remind 30 daqiqadan keyin Choy`, `/remind har kuni 07:00 Suv ich`,
  `/remind har dushanba va juma 19:00 Sport`, `/remind 05.12 10:00 Imtihon`. `/reminders`, `/cancel <raqam>`
- **Budilnik:** `/alarm 06:30`, `/alarm ish kunlari 06:30 Uyg'on`, `/alarms`, `/alarm off|on|del <raqam>`.
  Budilnik telefonning O'ZIDA o'rnatiladi (internet yo'q bo'lsa ham jiringlaydi), server faqat manba. Aniq budilnik ruxsati
  bo'lmagan qurilmaga server zaxira push yuboradi.
- **Yetkazish:** FCM push (ilova yopiq bo'lsa ham), FCM bo'lmasa ilova so'rov orqali oladi. Xato bo'lsa 1, 2, 5, 15, 60 daqiqada qayta uriniladi.
  Eski token o'zi tozalanadi. 48 soatdan eski eslatma jiringlamaydi. Server uzoq o'chiq tursa takrorlanuvchi eslatma uzilmaydi.
- **Tasdiqlanmasa:** muhim bildirishnoma 5 daqiqadan keyin qayta yuboriladi (3 marta), keyin Telegramga ham yoziladi (`/fallback on|off`).
- **Qurilma ulash:** `/pair` bir martalik 6 xonali kod beradi, ilova `/api/v1/register` bilan ulanadi. Kalit bazada hash holida, `/unpair` darhol o'chiradi. Kodni taxmin qilish cheklangan.
- **Diagnostika (Discipline'dagi muammo takrorlanmasligi uchun):** `/testpush` har qurilmaga yetkazish natijasini va xatosini ko'rsatadi,
  `/devices` qaysi ruxsat yetishmayotganini aytadi (bildirishnoma, aniq budilnik, fonda ishlash).
- **Ilova shartnomasi:** `docs/ANDROID_API.md`

### Render'da ishga tushirish uchun (4-bosqichdan oldin kerak emas)

1. Render'da `/tick` manzilini har 1 daqiqada chaqiradigan tashqi xizmat (cron-job.org, bepul): `https://<sening-servering>.onrender.com/tick?key=<TICK_SECRET>`.
   Bu Render'ni uyg'oq tutadi va eslatmalarni vaqtida yuboradi.
2. Firebase push uchun (4-bosqich bilan birga): Firebase loyihasi yaratib, service account JSON'ni `FCM_SERVICE_ACCOUNT_JSON` ga qo'yasan.

## 2-bosqich: yangi imkoniyatlar

- **Fallback zanjiri:** `providers.yaml` dagi tartib bo'yicha. 429 (limit), 5xx, timeout, bo'sh javob, noto'g'ri kalit,
  model topilmasligi: har biri uchun alohida "dam olish" (cooldown) muddati. Dam olayotgan provayder qayta-qayta chaqirilmaydi.
- **Darajalar:** `smart` (kuchli) ishlamasa `fast`ga tushadi. Rasm uchun `vision`.
- **Yangi provayder qo'shish:** `providers.yaml` ga blok nusxalash. Kod o'zgarmaydi. 40 taga ham yetadi.
- **Statistika:** har chaqiruv bazaga yoziladi (`/stats`, `/providers`).
- **Suhbat xotirasi:** oxirgi 12 xabar kontekst bo'ladi. `/reset` tozalaydi. (Uzoq muddatli xotira 5-bosqichda.)
- **Rasm o'qish:** rasm (lug'at, natija, xato skrinshoti) yuborsangiz matnni ko'chiradi va tahlil qiladi.
  Natija inbox elementining `meta.ai_text` ida saqlanadi. 5-bosqichda shundan lug'atlar olinadi.
- **Buyruqlar:** `/providers` `/stats` `/model smart|fast` `/reset` `/meta on|off`

## AI kalitlarini olish (hammasi bepul tarif)

`.env` ga yozing. Bo'sh qolgan provayder o'zi o'chadi. Kamida bittasi kerak.

| Provayder | .env nomi |
|---|---|
| Groq (console.groq.com) | `GROQ_API_KEY` |
| Google AI Studio (Gemini) | `GEMINI_API_KEY` |
| Cerebras | `CEREBRAS_API_KEY` |
| OpenRouter | `OPENROUTER_API_KEY` |
| Mistral | `MISTRAL_API_KEY` |
| GitHub Models (token) | `GITHUB_MODELS_TOKEN` |

Har provayderdan o'z nomingizdagi bitta akkaunt kaliti yetarli. Bir provayderda ko'p akkaunt ochib limitni aylanib o'tmang:
bu ularning qoidasini buzadi va bloklanishga olib keladi. Zanjirni kengaytirish uchun **boshqa provayderlarni** qo'shing.

**Model nomlari tez eskiradi.** `python tools\list_models.py` har provayderdagi haqiqiy modellarni ko'rsatadi
va `providers.yaml` dagilarni tekshiradi. "YO'Q" chiqqanini yangilang.

## Windows (cmd) bo'yicha ishga tushirish

1. ZIP'ni oching, papkaga kiring: `cd FURQON`
2. `setup.bat`: virtual muhit va kutubxonalar o'rnatiladi, `.env` ochiladi
3. `.env` ichida to'ldiring:
   - `TELEGRAM_BOT_TOKEN`: BotFather'dan **yangi** token
   - `SETUP_PIN`: o'zingiz o'ylab topgan parol (masalan `Furqon-4821`)
4. `test.bat`: oflayn sinovlar (150 dan ortiq), token tekshiruvi, jonli AI sinovi va model nomlari tekshiruvi
5. `start.bat`: bot ishga tushadi
6. Telegram'da botga `/claim <SETUP_PIN>` yuboring. Shundan keyin faqat siz buyruq bera olasiz
7. `/status`, `/providers`, `/stats` ni sinab ko'ring. Oddiy matn yozing: AI javob beradi. Rasm tashlang: o'qib beradi

Qo'lda (cmd): `python -m venv .venv`, `.venv\Scripts\activate`, `pip install -r requirements.txt`,
`python tools\test_stage1.py`, `python tools\test_stage2.py`, `python run.py`, `python run.py --ai-test "salom"`

## 5-bosqich: Memory (xotira)

Siz yuborgan hamma narsa (matn, rasm, matnli fayl) inbox'ga tushadi, so'ng tahlil qilinadi:

- **Lug'at ro'yxati** (`word - ma'no`, jadval, raqamlangan qatorlar, `3 – EDUCATION` sarlavhasi) AI'siz darhol lug'atga qo'shiladi.
- **Natija, xato, fakt** AI orqali ajratiladi (har 2 daqiqada, bir nechta xabar bitta so'rovda, shuning uchun limit tejaladi).
- **Boyitish:** har so'z uchun ma'no, misol va *oddiy muqobillar* (crucial uchun important) AI bilan to'ldiriladi.
- **Almashtirish tavsiyasi:** yozgan gapingizda oddiy muqobil bo'lsa: `💡 "important" o'rniga "crucial" ni ishlatib ko'r`. Bir so'z uchun 12 soatda 1 marta, xabarda ko'pi bilan 2 ta. O'chirish: `/suggest off`.
- **Takrorlash (Leitner):** `/review`, 5 ta so'z, ma'noni yozasiz. To'g'ri bo'lsa quti oshadi (1, 3, 7, 14, 30 kun). So'zni gapda ishlatsangiz ham hisoblanadi.
- **Natija bo'yicha maslahat:** yangi natija topilsa, xotiraga tayanib qisqa tahlil va motivatsiya keladi.
- **AIOS eksporti:** `data/aios_export/` (yoki `AIOS_EXPORT_DIR`) ichida `vocab.json`, `vocab.csv`, `vocab.md` har o'zgarishda yangilanadi. `/aios` fayllarni Telegram'ga yuboradi.
- AI javoblari uchun xotira konteksti (faktlar, natijalar, xatolar, yodlanayotgan so'zlar) system prompt'ga qisqa qilib qo'shiladi.

Buyruqlar: `/memory /vocab /addword /forgetword /known /review /skip /stop /results /mistakes /facts /remember /forgetfact /process /aios /suggest`

Cheklovlar (halol):
- AIOS loyihangizning papkasi serverdan (Render) ko'rinmaydi. Hozir eksport fayllari tayyor turadi, bevosita yozish 7-bosqichdagi connector bilan bo'ladi.
- Tavsiya faqat inglizcha matnda va faqat AI bergan "oddiy muqobil"lar ro'yxatiga tayanadi. Grammatik tuzilmalarni (masalan "if + would") hali aniqlamaydi.
- Ovozli xabar, PDF va Word fayllar hali o'qilmaydi (saqlanadi). Rasmdagi matnni vision orqali o'qiydi.
- Parol, token, karta raqamiga o'xshash matn xotiraga yozilmaydi.

## 6-bosqich: Life Tracker, Strategist, Analyst

**Yozish.** Oddiy xabar yozing, bot o'zi tushunadi (AI'siz, limitni sarflamaydi): `7 soat uxladim`, `ingliz 90 daqiqa o'qidim`,
`kecha 45 daqiqa sport qildim`, `kayfiyat 4, energiya 3`, `2 litr suv`, `5 soat dars qildim va 30 daqiqa sport qildim`.
Savol (`?`), uzun yoki kalit so'zsiz matn yozilmaydi. Xato yozilsa: `/undo`.

**Odatlar:** `/habit add Ingliz tili 5` (haftasiga 5 marta), `/habit done ingliz [kecha]`, `/habits`. Seriya (🔥) hisoblanadi.
Xabarda odat nomi va "qildim/bajardim" bo'lsa, o'zi belgilanadi.
**Maqsadlar:** `/goal add IELTS Listening 9.0 | 20.12` (muddat: `2026-12-20`, `20.12`, `45 kun`). IELTS maqsadining joriy qiymati xotiradagi oxirgi natijadan olinadi.

**Tahlilchi (`/week`, `/week 30`):** uyqu, o'qish, sport, kayfiyat, odatlar, lug'at progressi, oxirgi natija va xulosalar. Bog'liqlik
(uyqu bilan kayfiyat va h.k.) faqat 5+ kun ma'lumot va kuchli aloqada ko'rsatiladi hamda "sabab emas, bog'liqlik" deb yoziladi.
Hisob-kitob Python'da, AI sonlarni to'qimaydi.
**Strateg:** `/plan` (maqsad muddati, o'qish normasi, takrorlash, takroriy xato, odat seriyasi, kam uyqu ogohlantirishi),
`/strategy` (haftalik tahlil + AI strategiyasi), `/plan tez` (AI'siz), `/checkin`, `/target study 90`.

**Rejali xabarlar** (`/briefing on`, standart holatda o'chiq): 07:00 reja, 21:30 kun yakuni, yakshanba 20:00 haftalik tahlil.
Vaqt: `/briefing morning 06:30`, `/briefing weekly yakshanba 19:00`. Har xabar kuniga bir marta; server uxlab qolsa, 3 soatdan eski
xabar yuborilmaydi. To'liq matn Telegram'ga, qisqasi (qurilma ulangan bo'lsa) ilovaga bildirishnoma bo'lib boradi.
Render uxlamasligi uchun cron-job.org `/tick` ni chaqirsa, bu xabarlar ham, xotira tahlili ham o'sha paytda ishlaydi.

Cheklovlar: yozuvlar hozircha uyqu, o'qish, sport, suv, kayfiyat, energiya turlari bilan cheklangan (pul, ovqat keyinroq qo'shiladi).
Tabiiy matn faqat o'zbekcha va inglizcha naqshlarni taniydi. Tahlil tibbiy maslahat emas.

## Xavfsizlik

- Tokenlar faqat `.env` da, u `.gitignore`da. Chatda ko'ringan eski token va kalitlarni bekor qiling.
- Begona odam yozsa bot javob bermaydi, faqat jurnalga `unauthorized` yoziladi.
- Jurnalda tokenlar avtomatik yashiriladi.

## Tuzilma

```
run.py                 ishga tushirish (python run.py --check: faqat tekshirish)
furqon/config.py       sozlamalar
furqon/db.py           SQLite, versiyali migratsiyalar, inbox, backup
furqon/telegram_api.py Telegram API o'rami
furqon/bot.py          bot: ega tekshiruvi, buyruqlar, inbox
furqon/health.py       /health va /tick (Render uchun)
furqon/timeparse.py    o'zbekcha vaqt iboralari ("ertaga 9:00", "har kuni 07:00")
furqon/life/           hayot: parse (tabiiy matn), store, analyst (tahlil), strategist (reja), center (rejali xabarlar)
furqon/memory/         xotira: store, extract (AI), suggest (almashtirish tavsiyasi), review (takrorlash), export (AIOS), center (orqa fon)
furqon/notify/         store.py (baza), push.py (FCM), dispatcher.py (yetkazish), api.py (ilova API), commands.py
docs/ANDROID_API.md    ilova va server API shartnomasi
android/               Android ilova (Java, Gradle) - GitHub Actions APK yig'adi
.github/workflows/     android.yml: APK build
docs/STAGE4_SETUP.md   APK ni GitHub orqali olish, Firebase, cron-job.org
tools/test_android_logic.py  Java takrorlanish mantiqi == Python (404 vektor)
tools/test_stage3.py   3-bosqich oflayn sinovi (50 ta)
tools/test_stage5.py   5-bosqich oflayn sinovi (47 ta)
tools/test_stage6.py   6-bosqich oflayn sinovi (46 ta)
furqon/ai/             router.py (fallback), providers.py (yaml), persona.py (FURQON shaxsiyati)
providers.yaml         AI provayderlar ro'yxati
tools/test_stage1.py   1-bosqich oflayn sinovi
tools/test_stage2.py   2-bosqich oflayn sinovi (soxta tarmoq bilan 429/500/timeout)
tools/list_models.py   provayderlardagi model nomlarini tekshirish
```

## Keyingi bosqichlar

~~2 AI Router~~ · ~~3 Notification Center~~ · ~~4 Android APK~~ · ~~5 Memory~~ (tayyor) · 6 Life Tracker/Strategist ·
7 Connectorlar (AIOS, Discipline, Exercise) · 8 Device & Action Control · 9 Ovoz · 10 Xavfsizlik, backup, Render.

Inbox'dagi elementlar (`status = new`) 2–7 bosqichlarda tahlil qilinadi: lug'atlar AIOS'ga qo'shiladi,
natijalar va xatolar o'rganiladi, yozgan gaplaringizdagi oddiy so'zlar o'rniga yodlagan lug'atlaringiz taklif qilinadi.


## 7-bosqich: Connectors
AIOS va Discipline bilan imzolangan ko'prik. Batafsil: `docs/STAGE7_CONNECTORS.md`.
Buyruqlar: `/connectors`, `/sync`, `/task`, `/tasks`, `/taskdone`, `/aiosinfo`, `/aioscat`.
Loyiha tomonidagi kod: `bridges/` (AIOS va Discipline uchun patch + sinov).


## 8-bosqich: Telefonni boshqarish
Ilova/xarita/havola ochish, holat, xabar, Bosh ekran/Orqaga, ekran rasmi: xavfsizlik qatlamlari bilan. Batafsil: `docs/STAGE8_CONTROL.md`.
Buyruqlar: `/control`, `/phone`, `/devname`, `/phonelog`, `/yes`, `/no`.

## 9-bosqich: Aql (shaxsiy AI)
Xarakter egangizga moslashadi, xatolardan saboq oladi, neyron grafi (Hebb) o'sadi, skill'lar va ovozli xabar. Batafsil: `docs/STAGE9_MIND.md`.

## 9.1: Erkin suhbat va kun rejasi
Ohangga moslashuv, buyruqsiz tushunish, daftar rasmidan kun rejasi, Discipline tahriri, orb dizaynli ilova ekrani. `docs/STAGE9_1_SUHBAT.md`.

## 9.2: yangi ekran va ilovalar kuzatuvi
Qarang: `docs/STAGE9_2_EKRAN.md`. Buyruqlar: `/apps`, `/usage`.

## 10-bosqich: xavfsizlik, zaxira, Render
Qarang: `docs/STAGE10_XAVFSIZLIK.md`. Buyruqlar: `/backup`, `/backups`, `/restore`, `/security`. Render uchun `render.yaml`.

## 11: «Hey Furqon» fonda
Ekran o'chiq bo'lsa ham tinglaydi (Porcupine), istalgan payt o'chiriladi. `docs/STAGE11_FON_OVOZ.md`.
