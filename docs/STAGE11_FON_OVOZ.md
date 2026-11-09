# 11: «Hey Furqon» fonda (ekran o'chiq bo'lsa ham)

Telefonning o'zida ishlaydi (sherpa-onnx kalit so'z aniqlagichi). Internet, akkaunt va AccessKey kerak emas.
Standart **o'chiq**. Istalgan payt o'chiriladi.

## Kerakli fayllar
- `android/app/libs/sherpa-onnx-X.Y.Z.aar` (kutubxona; versiyasi muhim emas, papkadagi `.aar` o'zi topiladi)
- `android/app/src/main/assets/kws/` ichida:
  - `encoder-….onnx`, `decoder-….onnx`, `joiner-….onnx` (model arxividan; `.int8.onnx` bo'lsa shuni oling)
  - `tokens.txt`, `bpe.model` (model arxividan)
  - `keywords.txt` (quyida yasaladi)

## keywords.txt yasash (bir marta, kompyuterda)
```
pip install sentencepiece
python tools/make_keywords.py
```
Skript `assets/kws/` dagi `tokens.txt` va `bpe.model` ni o'qib, shu papkada `keywords.txt` yaratadi.
Natijani GitHub'ga yuboring.

## Ishlatish
1. Ilovada pastdagi **Hey Furqon** tugmasini bosing (mikrofon va bildirishnoma ruxsatlari so'raladi).
2. Android 14+: «to'liq ekran bildirishnomalari» ruxsatini bering (sozlamalar o'zi ochiladi).
3. Telefon sozlamalarida FURQON uchun batareya cheklovini o'chiring (Xiaomi, Samsung, Oppo'da shart).

## O'chirish
- Ilovada **Hey Furqon: yoqiq** tugmasini bosing, yoki
- Doimiy bildirishnomadagi **O'chirish** tugmasi. Xizmat to'xtaydi va mikrofon to'liq bo'shaydi.

## Sezgirlikni sozlash
`WakeService.java` boshidagi ikki son:
- `KEYWORDS_THRESHOLD` (hozir 0.25): aniqlamasa kamaytiring (0.15), tez-tez xato ishga tushsa oshiring (0.35).
- `KEYWORDS_SCORE` (hozir 1.5): aniqlamasa oshiring (2.5).
Yana `tools/make_keywords.py` dagi `PHRASES` ga o'zingiz aytadigan talaffuzni qo'shib, skriptni qayta ishga tushirish mumkin.

## Qanday ishlaydi
- `WakeService`: foreground xizmat (mikrofon turi). Mikrofondan 16 kHz tovush olinib, modelga beriladi.
- So'z aniqlansa: mikrofon bo'shatiladi, ekran yoqiladi, `HomeActivity` buyruqni tinglaydi (telefon ovoz tanishi, internet kerak) va javobni ovozda o'qiydi.
- Suhbat tugagach xizmat tinglashga qaytadi. Pauza 45 soniyadan oshmaydi.

## Cheklovlar
- Android 14+: telefon qayta yoqilgach xizmat o'zi ishga tushmaydi. Ilovani bir marta oching, u qayta yoqadi.
- Tizim xizmatni o'ldirsa (ayniqsa Xiaomi/Samsung), ilovani oching.
- Mikrofon belgisi (yashil nuqta) tinglab turganda doim ko'rinadi.
- Qo'ng'iroq yoki boshqa ilova mikrofonni olsa, tinglash to'xtaydi.
- Qulflangan ekranda javob ekranda ko'rinadi va ovozda o'qiladi.
- Model inglizcha o'qitilgan, «Furqon» talaffuzi uchun aniqlik sinab sozlanadi.
