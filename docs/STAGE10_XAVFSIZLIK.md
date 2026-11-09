# 10-bosqich: xavfsizlik, zaxira, Render

## Eng muhim muammo: Render bepul tarifida disk vaqtinchalik
Server qayta ishga tushsa (yangi versiya, 15 daqiqalik uyqu, nosozlik) `data/furqon.db` **yo'qoladi**.
Shuning uchun ma'lumot ikki joyda saqlanadi:

| Joy | Qachon | Tiklash |
|---|---|---|
| Telegram (o'zingizga fayl) | har kuni 03:30 dan keyin va `/backup` bilan | faylni botga `/restore` sarlavhasi bilan yuborasiz |
| GitHub maxfiy repo | shu bilan birga | server toza ishga tushganda **o'zi tiklaydi** |

GitHub'ni yoqish (5 daqiqa):
1. GitHub'da **Private** repo oching (masalan `furqon-backup`). Ochiq repoga FURQON yozmaydi: rad etadi.
2. Settings > Developer settings > Fine-grained tokens: faqat shu repo, ruxsat "Contents: Read and write".
3. Render > Environment: `GITHUB_BACKUP_TOKEN` va `GITHUB_BACKUP_REPO=login/furqon-backup`.
4. Botda `/backup` yuboring: «GitHub ✓» chiqishi kerak.

Tekshirish: Render'da **Manual Deploy > Clear build cache & deploy**. Bot qayta ishga tushgach «♻️ GitHub zaxirasidan tiklandi» deb yozadi.

## Buyruqlar
- `/backup`: hozir zaxira olib, Telegram va GitHub'ga yuboradi.
- `/backups`: serverdagi zaxiralar (oxirgi 7 ta).
- `/restore`: zaxira faylini sarlavha `/restore` bilan yuboring. Bot faylni tekshiradi (butunlik, sxema, FURQON bazasimi), tiklashdan oldin joriy holatni `pre_restore_*` nomi bilan saqlab qo'yadi, keyin tiklaydi.
- `/security`: sozlamalar tekshiruvi (ega, HTTPS, /tick himoyasi, AI kalitlari soni, ko'prik kaliti, eski qurilmalar, zaxira, ruxsatsiz urinishlar). Maxfiy qiymatlarni ko'rsatmaydi.

## Himoya qatlamlari
- Faqat ega: begonalarga javob yo'q, `/restore` va `/backup` ham faqat egaga.
- So'rov cheklovi: `/api/*` va `/tick` uchun har mijozga daqiqada 240 (chat 40, ulanish 10). Oshsa 429 va `Retry-After`.
- Sarlavhalar: `nosniff`, `X-Frame-Options: DENY`, `no-referrer`, `/api` javoblari keshlanmaydi.
- So'rov hajmi 12 MB bilan cheklangan.
- Jurnalda bot token va API kalitlar yashirinadi (avvaldan).
- Zaxira faylida suhbatlar va qurilma ma'lumotlari bor: faqat Telegram'dagi shaxsiy chatingizga va maxfiy repoga ketadi.

## Render'ga qo'yish
1. Kodni GitHub'ga yuklang (`.env` yuklanmaydi, `.gitignore`da).
2. Render > New > **Blueprint** > repo. `render.yaml` o'qiladi.
3. Environment'ga: `TELEGRAM_BOT_TOKEN`, `OWNER_ID`, `GROQ_API_KEY` (+ boshqa AI kalitlar), `PUBLIC_URL`, ixtiyoriy `FURQON_BRIDGE_KEY`, `GITHUB_BACKUP_*`.
4. Bepul tarif 15 daqiqa jim tursa uxlaydi. FURQON o'zini har 10 daqiqada `PUBLIC_URL/health` orqali uyg'otadi. Ishonchliroq: cron-job.org dan `PUBLIC_URL/tick?key=TICK_SECRET` ni har daqiqada chaqiring.

## Ochiq qolgan cheklovlar (halol)
- Zaxira shifrlanmagan (maxfiy repo va shaxsiy chatga tayanadi).
- Eng yomon holat: oxirgi zaxiradan keyingi (24 soatgacha) ma'lumot yo'qolishi mumkin. Muhim paytdan oldin `/backup` bering.
- Kuzatuv (UsageStats) va «Hey Furqon» telefonda sinalmagan; Android kodi GitHub Actions'da birinchi marta kompilyatsiya qilinadi.
