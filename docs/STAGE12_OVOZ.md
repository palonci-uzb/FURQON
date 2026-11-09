# 12: Aniq ovozli buyruq

Muammo: telefonning o'zbekcha ovoz tanishi gapni buzib yozardi, AI esa buzilgan matnni olardi.

## Yangi yo'l
1. Mikrofon tugmasi (yoki «Hey Furqon») bosilganda ilova gapni **o'zi yozib oladi**: gap boshlanishini kutadi,
   1,1 soniya jimlikda to'xtaydi (shovqinli xonada ham moslashadi).
2. Ovoz serverga (`POST /api/v1/stt`) yuboriladi, server uni **Gemini** bilan matnga aylantiradi.
   So'rovga sizning ilovalaringiz nomi qo'shiladi, shuning uchun «Telegram», «YouTube» kabi nomlar to'g'ri yoziladi.
3. Matn oddiy xabar kabi AI va buyruq tahlilchisidan o'tadi («Telegramni och» ilovani ochadi).
4. Telefon ilovani nomi bilan topolmasa, eng yaqin nomni qidiradi («teligram» = Telegram). Noaniq bo'lsa ochmaydi.

## Zaxira
Server ovoz tanishi ishlamasa (kalit yo'q, limit, tarmoq xatosi), ilova 1-2 daqiqaga telefonning o'z ovoz tanishiga o'tadi.

## Sozlash
- Kerak: Render'da `GEMINI_API_KEY`.
- Model: `providers.yaml` dagi gemini `stt:` qatori.
- Maxfiylik: ovoz Google Gemini'ga yuboriladi. Serverda saqlanmaydi. Bepul reja shartlariga ko'ra Google bepul so'rovlarni
  mahsulotini yaxshilashda ishlatishi mumkin.

## Sinov
`python tools/test_stt.py`, `python tools/test_android_logic.py` (VoiceLogic: gap aniqlash, WAV, ilova nomi).
