# 9.2: yangi bosh ekran, ulangan ilovalar, kuzatuv, neyronlar, «Hey Furqon»

## Ekran
- **Keng ekran** (planshet, telefon yotiq, 700 dp dan keng): 3 ustun. Chapda menyu, markazda shar + suhbat + tugmalar, o'ngda soat, kun hikmati, **Ulangan / kuzatilayotgan ilovalar** («Tizim holati» o'rniga) va Tezkor amallar.
- **Tor ekran** (telefon tik): bitta ustun, ilovalar shar ostida gorizontal qator bo'lib turadi.
- Orqa fon: kod bilan chizilgan tungi sahna (oy, tog'lar, yoritilgan masjid, ko'ldagi aks). Haqiqiy rasm emas.
- **Neyronlar** shar atrofida suzib turadi (serverdagi eng kuchli 40 ta). Javob kelganda ishlatilgan neyronlar yonadi: oltin = savoldagi tushuncha, ko'k = unga bog'liq xotira.

## Ilovalar (Grow Up, Discipline va boshqalar)
- Ro'yxat serverda: `/apps` (ko'rish), `/apps add <nom> <paket yoki https-havola>`, `/apps del <nom>`, `/apps watch|unwatch <nom>`.
- Ilova telefonda o'rnatilgan bo'lsa **haqiqiy ikonkasi** chiqadi va bossangiz o'zi ochiladi. O'rnatilmagan bo'lsa va havola bo'lsa, FURQON ichidagi veb-oynada ochiladi (login saqlanadi, faqat shu sayt).
- Standart: Grow Up (`uz.growup.app`, `GROWUP_URL`) va Discipline (`DISCIPLINE_URL`). Keyin o'zingiz qo'shasiz.

## Kuzatuv (maxfiylik chegarasi)
- Ruxsat: Sozlamalar > Ruxsatlar > «Ilovalar kuzatuvi» (Android'ning Foydalanish statistikasi).
- Faqat ro'yxatda `watch` bo'lgan ilovalarning **bugungi vaqti va ochilishlar soni** yuboriladi. Ichidagi mazmun, ekran, xabarlar o'qilmaydi. Server ham ro'yxatda yo'q paketni qabul qilmaydi.
- `/usage` yoki suhbatda: «bugun Grow Up'ga qancha vaqt sarfladim?». AI bu raqamlarni tahlil va maslahat uchun ishlatadi.
- AI tashqi API ekanini hisobga olib, tashqariga faqat shu qisqa xulosa ketadi.

## Ovoz
- **«Hey Furqon»** (pastdagi tugma, standart o'chiq). Ekran ochiq turganda telefonning ovoz tanishi bilan tinglaydi. «Hey Furqon» desangiz buyruqni tinglaydi; «Hey Furqon, bugungi reja» desangiz to'g'ridan-to'g'ri bajaradi. Javob ovozda o'qiladi.
- Cheklov: Google ovoz tanishi internet ishlatadi va ba'zi telefonlarda har qayta ishga tushganda qisqa signal beradi. Fon rejimi (ekran o'chiq bo'lsa ham) 11-bosqichda: `docs/STAGE11_FON_OVOZ.md`.
- «Modelni o'zgartir», «tezroq javob ber» desangiz AI `/model fast|smart` ni o'zi bajaradi. Boshqa sozlamalar faqat buyruq bilan.
- Javob chiqayotganda shar «nafas oladi». TTS balandlik bermagani uchun bu sun'iy animatsiya.

## Nima sinalgan
Server: `tools/test_stage9c.py` (10 ta). Android sof mantiq (`WakeLogic`, `UsageLogic`): `tools/test_android_logic.py`. Ekran kodi (`HomeActivity`, `SkyView`, `NeuronView`...) hali kompilyatsiya qilinmagan: Android SDK bu yerda yo'q, GitHub Actions'da birinchi marta qurilganda xato chiqsa, shu xatoni yuboring.
