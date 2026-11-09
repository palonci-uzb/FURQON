# 9.1: Erkin suhbat, kun rejasi, ilova ichidagi yangi ko'rinish

## Nima o'zgardi (fikr-mulohazangiz asosida)
1. **Shovqin kamaydi.** 👍/👎 tugmalari va «xatoni yozib qo'ydim» xabari standart **o'chiq**. FURQON baribir jim o'rganadi (`/lessons`). Yoqish: `/feedback on`.
2. **Ohangga moslashadi.** Har xabarda uslub sezilib, shunga moslanadi: «brooo juda zo'r g'oyaku 😎🔥» desangiz, jonli va emojili javob; rasmiy yozsangiz, xotirjam. Persona qayta yozildi: o'z fikri bor, taklif beradi, ma'lumot yetmasa 1-2 aniq savol beradi, xushomad qilmaydi.
3. **Buyruq yozmasdan tushunadi.** AI oddiy gapdan ma'noni oladi («ertaga 9 da dentist eslat», «Gym boshladim») va tizim haqiqiy buyruqni bajaradi. Xavfsizlik:
   - o'qish (`/today`, `/tasks`...): erkin,
   - past xavfli yozish (`/remind`, `/task`, `/log`, `/addword`, `/kun`...): bajariladi, **natijani tizim o'zi** xabar qiladi (AI «qildim» deya olmaydi),
   - telefon boshqaruvi, `/control`, skill yaratish, o'chirish: bu yo'l bilan **hech qachon**.
   - faqat sizning o'z xabaringizdan; rasm, fayl yoki xotira matnidan emas.
4. **Kun rejasi (daftar rasmi).** Daftaringiz rasmini yuboring:
   - AI faqat yozilganini ko'chiradi, **hisobni Python qiladi**. Sizning daftaringizda topilgan: «Namoz 5 × 20 daq = 1 soat 40 daq, daftarda 1 soat ayirilgan; haqiqiy bo'sh vaqt 2 soat emas, 1 soat 20 daqiqa».
   - Takrorlanadigan narsalarning (namoz x5, choy x3) aniq vaqtini, uyg'onish va uyqu vaqtini so'raydi.
   - Jadval tuzadi, bitta tasdiq so'raydi, so'ng **Discipline'dagi akkauntingizga** vazifa qilib yozadi (Discipline uxlab yotsa, navbatga qo'yadi).
   - «Gym boshladim / tugatdim» desangiz: kechiksangiz keyingi bloklar suriladi (qat'iy vaqtlilar, masalan namoz, joyida qoladi), Discipline'dagi vazifa vaqti yangilanadi, tugatganda belgilanadi (XP o'zining mantig'i bilan), keyingi blokni taklif qiladi.
   - `/kun`, `/kun boshla|tugadi [nom]`, `/kun skip nom`, `/kun reja <matn>`, `/kun sync`, `/kun bekor`.
5. **Discipline akkaunti ichida tahrirlash.** Ko'prikka `PATCH/DELETE /api/furqon/tasks/<id>` qo'shildi. Faqat o'sha foydalanuvchining vazifasi (Telegram identifikatori bo'yicha). Bajarilgan vazifani o'chirmaydi (XP buzilmasin). Boshqa foydalanuvchilarni ko'ra olmaydi va tahrirlay olmaydi. **Parol saqlanmaydi**: «akkaunt»ga kirish Telegram identifikatori orqali, Discipline'ni bir marta Mini App'da ochgan bo'lishingiz kifoya.
6. **Ilova: yangi asosiy ekran.** Tungi osmon, «نور» nurli shar (tinglaganda ovozga javob beradi, o'ylaganda aylanadi, gapirganda nafas oladi), **«Ulangan va kuzatilayotgan ilovalar»** (Discipline, Grow Up; «Tizim holati» o'rniga), bugungi reja, tezkor tugmalar, erkin chat, mikrofon (telefon ovoz tanishi) va javobni ovozda o'qish (telefon TTS). Sozlamalar/sinov markazi: ⚙ tugmasi (eski ekran).

## Halol cheklovlar
- Android kodi shu muhitda kompilyatsiya qilinmadi (Android SDK yo'q). Faqat sintaksis va toza mantiq (`ChatLogic`) JDK bilan sinaldi. Birinchi haqiqiy kompilyatsiya GitHub Actions'da bo'ladi.
- Ovoz tanish va ovozda o'qish **telefonning o'z Google xizmatlariga** bog'liq: o'zbekcha qo'llab-quvvatlanmasa, ilova buni aytadi va matn rejimida qoladi.
- Ilova chatida hozircha rasm yuborish yo'q (daftar rasmini Telegram orqali yuboring).
- Discipline ko'prigining yangi PATCH/DELETE sinovlari yozildi, lekin bu muhitda ishga tushirilmadi (flask_sqlalchemy yo'q): `pytest tests/test_furqon_bridge.py`.
- Grow Up (AIOS) ichida tahrirlash (so'z o'chirish va h.k.) hali yo'q: hozir o'qish va so'z qo'shish.
- Erkin suhbat sifati sizning AI kalitlaringizga bog'liq; bu muhitda soxta AI bilan sinaldi.
