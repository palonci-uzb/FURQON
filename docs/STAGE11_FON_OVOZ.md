# 11: «Hey Furqon» fonda (ekran o'chiq bo'lsa ham)

Telefonning o'zida ishlaydi (Porcupine, internet kerak emas). Standart **o'chiq**. Istalgan payt o'chiriladi.

## Bir martalik sozlash
1. https://console.picovoice.ai ga kiring, **AccessKey** nusxalang.
2. Console > Porcupine > wake word: **Hey Furqon**, til: English (yoki Uzbek bo'lsa o'sha), platforma: **Android**. Yuklangan faylni `hey_furqon.ppn` deb qayta nomlang.
3. Faylni `android/app/src/main/assets/hey_furqon.ppn` ga qo'ying va GitHub'ga yuboring (APK qayta quriladi).
4. Ilovada pastdagi **Hey Furqon** tugmasini bosing: mikrofon ruxsati, AccessKey (bir marta) va bildirishnoma ruxsati so'raladi.
5. Android 14+: «to'liq ekran bildirishnomalari» ruxsatini bering (sozlamalar o'zi ochiladi).
6. Telefon sozlamalarida FURQON uchun batareya cheklovini o'chiring (Xiaomi, Samsung, Oppo'da shart).

## O'chirish
- Ilovada **Hey Furqon: yoqiq** tugmasini bosing, yoki
- Doimiy bildirishnomadagi **O'chirish** tugmasi. Xizmat to'xtaydi va mikrofon to'liq bo'shaydi.

## Qanday ishlaydi
- `WakeService`: foreground xizmat (mikrofon turi), Porcupine so'zni tinglaydi.
- So'z aniqlansa: mikrofon bo'shatiladi, ekran yoqiladi, `HomeActivity` buyruqni tinglaydi (telefon ovoz tanishi, internet kerak) va javobni ovozda o'qiydi.
- Suhbat tugagach xizmat tinglashga qaytadi. Pauza 45 soniyadan oshmaydi.

## Cheklovlar
- Android 14+: telefon qayta yoqilgach xizmat o'zi ishga tushmaydi. Ilovani bir marta oching, u qayta yoqadi.
- Tizim xizmatni o'ldirsa (ayniqsa Xiaomi/Samsung), ilovani oching.
- Mikrofon belgisi (yashil nuqta) tinglab turganda doim ko'rinadi.
- Qo'ng'iroq yoki boshqa ilova mikrofonni olsa, tinglash to'xtaydi.
- Qulflangan ekranda javob ekranda ko'rinadi va ovozda o'qiladi.
- `.ppn` fayl Porcupine versiyasiga mos bo'lishi kerak (hozir `porcupine-android:3.0.3`). Versiya xatosi chiqsa, xato matnini yuboring.
