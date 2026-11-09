# 8-bosqich: Telefonni boshqarish (Device & Action Control)

## Nima qila oladi
Telegramdan o'z telefon(lar)ingizga buyruq berasiz:

| Buyruq | Natija |
|---|---|
| `/phone open YouTube` | ilovani ochadi |
| `/phone maps Chilonzor metro` yoki `/phone maps 41.31 69.28` | Google Maps'da ochadi |
| `/phone url https://...` | havolani ochadi (faqat https) |
| `/phone status` | batareya, tarmoq, ekran, Android versiyasi |
| `/phone msg Dori ichish` | telefonda xabar ko'rsatadi |
| `/phone home` · `/phone back` | Bosh ekran / Orqaga |
| `/phone screenshot` | ekran rasmini Telegramga yuboradi (alohida ruxsat + tasdiq) |
| `/phone 2 open Telegram` | ikkinchi telefonda (yoki alias: `/devname 2 Ofis`, `/phone Ofis status`) |

Oddiy gap ham ishlaydi: «Maps ni och», «ikkinchi telefonda YouTube ochib ber», «telefon holati», «skrinshot ol».
Oddiy gapdan kelgan buyruq HAR DOIM tugma bilan tasdiqlanadi (Ha, bajar / Yo'q).

## Xavfsizlik qatlamlari (hammasi bajarilishi shart)
1. **Global kalit** `/control on|off`. Standart: O'CHIQ. `off` darhol hamma kutilayotgan buyruqni bekor qiladi.
2. **Har telefon uchun alohida ruxsat**: `/control <telefon> on`.
3. **Telefondagi ilova kaliti**: ilovada «5. Masofaviy boshqaruv» yoqilmasa telefon hech narsa bajarmaydi. Yoqilganda doim «FURQON boshqaruv faol» bildirishnomasi turadi, undagi «To'xtatish» bir bosishda o'chiradi.
4. **Ekran rasmi** uchun yana alohida: `/control <telefon> screenshot on` (standart o'chiq) va har safar tasdiq. Rasm serverda SAQLANMAYDI: faqat Telegramga uzatiladi. Bank kabi himoyalangan oynalar qora chiqadi.
5. **Faqat whitelist** (8 ta amal). Tap/yozish/o'rnatish/shell kabi amal yo'q. Parametrlar serverda ham, telefonda ham alohida tekshiriladi (Python va Java qarorlari 48 ta vektorda bir xil ekani sinalgan).
6. **Muddat va limit**: buyruq 120 soniyadan keyin bajarilmaydi, tasdiqsiz buyruq 5 daqiqada bekor bo'ladi, telefon boshiga soatiga 20 ta.
7. **Jurnal**: `/phonelog`.
8. **Buyruqni faqat siz yaratasiz**: AI javobi, fayl, rasm ichidagi matn buyruqqa aylana olmaydi (sinov bor). Bot buyruq/tugma faqat egasidan qabul qiladi.
Push xabarida parametr yo'q (faqat buyruq raqami); parametrlar telefon tokeni bilan himoyalangan API'dan olinadi.

## Android'da nima kerak (bir marta)
- Ilovani yangilang (GitHub Actions yangi APK yig'adi) va «5. Masofaviy boshqaruv» ni yoqing (rozilik oynasi chiqadi).
- Fonda ilova ochish uchun «Boshqa ilovalar ustida ko'rsatish» ruxsati. U bo'lmasa ham ishlaydi, lekin telefonda bildirishnoma chiqadi va siz bosasiz.
- Ekran rasmi, Bosh ekran, Orqaga uchun «Maxsus imkoniyatlar» (Accessibility). Android 13+ da GitHub'dan o'rnatilgan ilova uchun avval: Sozlamalar > Ilovalar > FURQON > ⋮ > «Cheklangan sozlamalarga ruxsat berish».
- Ekran rasmi Android 11+ da ishlaydi.
- Buyruq tez yetishi uchun Firebase (FCM) sozlangan bo'lishi kerak. FCM'siz telefon buyruqni faqat ilova sinxronlaganda (~30 daqiqa) oladi va 120 soniya muddat o'tgan bo'ladi.

## Nima sinalgan va nima SINALMAGAN
- Server tomoni: `python tools\test_stage8.py` (41 oflayn sinov, haqiqiy Flask API va haqiqiy TelegramAPI kodi, soxta tarmoq).
- Java mantiq (`ControlLogic`): Python bilan 48 vektorda bir xil qaror.
- Android kodi: Android SDK bu yerda yo'q, shuning uchun yangi sinflar haqiqiy API imzolariga mos stublar bilan `javac` orqali tip-tekshiruvdan o'tgan, lekin **haqiqiy kompilyatsiya GitHub Actions'da, haqiqiy ishlash sizning telefoningizda birinchi marta bo'ladi**.
- Fonda ilova ochish Android 10+ da telefon markasiga bog'liq; ekran rasmi OEM'larda (Xiaomi, Samsung) farq qilishi mumkin. Birinchi sinovda natijani yuboring, kerak bo'lsa tuzataman.
