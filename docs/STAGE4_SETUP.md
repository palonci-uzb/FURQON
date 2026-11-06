# 4-bosqich: Android ilovani olish (GitHub orqali, tekin)

## Muhim, halol eslatma
APK bu yerda (Claude muhitida) kompilyatsiya qilinmagan: Android SDK/Gradle yuklab bo'lmadi. Sof Java mantiq (takrorlanish,
budilnik vaqti) JDK bilan sinalgan, ammo ilovaning o'zi **birinchi marta GitHub Actions'da yig'iladi**. Agar build qizil bo'lsa,
Actions'dagi `build-log` faylini menga yuboring, men tuzataman.

## A. APK yig'ish (Firebase'siz ham ishlaydi)
1. github.com'da **Private** yangi repo oching (masalan `furqon`). Private bo'lishi shart: ichida APK imzo kaliti bor.
2. `FURQON` papkasining hammasini repoga yuklang (`.env` ni yuklamang, u `.gitignore`da).
3. GitHub > Actions > "Android APK" avtomatik ishga tushadi (yoki "Run workflow"). 5-8 daqiqa.
4. Tayyor bo'lgach: repo > Releases > **latest** > `FURQON.apk`. Telefonda yuklab, "noma'lum manba"dan o'rnatishga ruxsat bering.
5. Keyingi yangilanishlar bir xil kalit bilan o'rnatiladi (eski ilova ustiga).

## B. Serverga ulash
1. Render'dagi `.env` ga `PUBLIC_URL=https://sizning-nomingiz.onrender.com` qo'shing.
2. Telegram botga `/pair` yozing: 6 xonali kod keladi.
3. Ilovada server manzili va kodni kiriting > **Ulash**. So'ng "Hammasini ketma-ket sozlash".
4. Botda `/devices` bilan ruxsatlar holatini ko'ring. `/alarm 06:30` yozing: telefonda o'rnatiladi.

## C. Push (ixtiyoriy, ilova yopiq bo'lsa ham serverdan signal)
Push'siz ham budilnik/eslatmalar telefonning o'zida jiringlaydi va har ~30 daqiqada sinxronlanadi.
1. console.firebase.google.com > yangi loyiha > Android ilova qo'shish, paket nomi: `com.furqon.app`.
2. `google-services.json` ni yuklab oling. Mazmunini GitHub repo > Settings > Secrets > `GOOGLE_SERVICES_JSON` ga qo'ying. Actions'ni qayta ishga tushiring.
3. Firebase > Project settings > Service accounts > yangi kalit (JSON). Mazmunini Render'da `FCM_SERVICE_ACCOUNT_JSON`, loyiha ID sini `FCM_PROJECT_ID` ga yozing.
4. Botda `/testpush`.

## D. Render uyg'oq turishi
cron-job.org (tekin): har 5 daqiqada `https://sizning-nomingiz.onrender.com/tick?key=<TICK_SECRET>` ni chaqirsin.

## E. Sinov ro'yxati (telefonda)
Test markazi: 10 soniyali bildirishnoma, 60 soniyali budilnik (ekran o'chiq), server tekshiruvi, YouTube ochish.
Agar budilnik jiringlamasa: "Telefoningiz" kartochkasidagi ishlab chiqaruvchi sozlamasini bajaring (Xiaomi/Samsung va boshqalar).
