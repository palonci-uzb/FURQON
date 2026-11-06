# FURQON Android ilova API shartnomasi (v1)

Bu hujjat 4-bosqichda yoziladigan Android ilova uchun. Server (Render) bu API'ni 3-bosqichdan beri taqdim etadi.
Hamma so'rov HTTPS, JSON. Server vaqti UTC, format `2026-11-04T09:30:00Z`.

## 1. Ulash (bir marta)

1. Telegram botda `/pair` yoziladi, 6 xonali kod keladi (10 daqiqa, bir marta).
2. Ilova yuboradi:

```
POST /api/v1/register
{"code":"123456","name":"Mening telefonim","platform":"android","fcm_token":"...","caps":{"notifications":true,...}}
```
Javob `201`: `{"ok":true,"device_id":"a1b2c3d4e5f6","token":"<uzun maxfiy>","tz":"Asia/Tashkent"}`.
`token` ilovada **Android Keystore** orqali shifrlab saqlanadi, qolgan hamma so'rovda `Authorization: Bearer <token>`.
Xato: `403 invalid_code`, `429 too_many_attempts` (10 daqiqada 8 ta xato kod).

## 2. Qurilma holati

```
POST /api/v1/device        {"fcm_token":"yangi","caps":{"notifications":true,"exact_alarm":true,"battery_unrestricted":false,...}}
POST /api/v1/heartbeat     {}
```
`caps` kalitlari: `notifications`, `exact_alarm`, `battery_unrestricted`, `full_screen`, `overlay`, `accessibility`,
`microphone`, `usage_access`. Ilova ruxsat o'zgargan zahoti (va har ishga tushganda) yuboradi.
`exact_alarm: true` bo'lsa, server shu qurilmaga budilnik push'ini YUBORMAYDI (telefonning o'zi jiringlatadi).
FCM token yangilansa (`onNewToken`) darhol `/device` ga yuboring.

## 3. Sinxronlash (budilnik + eslatmalar)

```
GET /api/v1/sync
-> {"ok":true,"version":"a1b2c3d4e5f6",
    "alarms":[{"id":3,"label":"Bomdod","hour":5,"minute":0,"repeat":"daily","snooze_min":5,"next_fire":"..."}],
    "reminders":[{"id":12,"title":"Dentist","body":"","priority":"normal","due":"2026-11-05T04:00:00Z","repeat":""}],
    "tz":"Asia/Tashkent","server_time":"..."}
```
`repeat`: `""` (bir marta) | `daily` | `weekdays` | `weekly:0,2` (Du=0 ... Yak=6) | `monthly`.
`version` kontent xeshi: budilnik yoki eslatma o'zgarsa o'zgaradi (bir xil bo'lsa qayta o'rnatish shart emas).
`reminders` faqat keyingi 14 kun ichidagilar.

Ilova hammasini telefonning O'ZIDA o'rnatadi (budilnik: `AlarmManager.setAlarmClock`, eslatma:
`setExactAndAllowWhileIdle`), shuning uchun internet yoki FCM bo'lmasa ham vaqtida jiringlaydi. Har sinxronlashda
oldingi o'rnatilganlar to'liq almashtiriladi. Sinxronlash: ilova ochilganda, FCM `sync` signalida
(`{"kind":"sync","version":"..."}`), telefon qayta yoqilganda va har ~30 daqiqada.

Takrorlanmaslik: bir xil bildirishnoma ham mahalliy, ham push orqali kelishi mumkin. Ilova `title|due` kalit
bo'yicha bir marta ko'rsatadi.

## 4. Bildirishnomalar

**FCM data xabari** (ilova yopiq bo'lsa ham yetadi, ilova o'zi bildirishnomani chizadi):
`{"id":"12","kind":"reminder|alarm|info","title":"...","body":"...","priority":"normal|high","due":"...","nag":"0|1"}`
Hamma qiymat string. `kind=alarm` yoki `priority=high` bo'lsa kanal `IMPORTANCE_HIGH`, tovush bilan.

**So'rov (FCM bo'lmasa yoki zaxira):**
```
GET /api/v1/pending -> {"ok":true,"items":[{"id":12,"kind":"reminder","title":"...","body":"...","priority":"normal","due":"..."}]}
```

**Tasdiqlash (majburiy)**: foydalanuvchi bosganda yoki bildirishnoma yopilganda:
```
POST /api/v1/ack {"id":12,"action":"read"}                 # o'qildi/bajarildi
POST /api/v1/ack {"id":12,"action":"snooze","minutes":10}  # keyinroq
```
Tasdiqlanmagan muhim bildirishnoma 5 daqiqadan keyin qayta yuboriladi (3 martagacha), keyin Telegramga ham xabar boradi
(`/fallback`).

## 5. Ilova ruxsat oqimi (4-bosqichda quriladi)

| Imkoniyat | Android ruxsati | Qanday so'raladi |
|---|---|---|
| Bildirishnoma | `POST_NOTIFICATIONS` (13+) | oddiy tizim oynasi |
| Aniq budilnik | `SCHEDULE_EXACT_ALARM` / `USE_EXACT_ALARM` | tizim sozlamasi sahifasi |
| Fonda ishlash | `REQUEST_IGNORE_BATTERY_OPTIMIZATIONS` | tizim oynasi + ishlab chiqaruvchi sozlamasi (Xiaomi, Samsung...) |
| To'liq ekran budilnik | `USE_FULL_SCREEN_INTENT` (14+) | tizim sozlamasi sahifasi |
| Boshqa ilovalar ustida | `SYSTEM_ALERT_WINDOW` | tizim sozlamasi sahifasi |
| Boshqa ilovalarni boshqarish | Accessibility Service | foydalanuvchi qo'lda yoqadi (Android majburan) |
| Mikrofon | `RECORD_AUDIO` | oddiy tizim oynasi |

Har biri ilova ichida alohida kartochka: nima uchun kerak, "Ruxsat berish" tugmasi, holati (✅/⚠). Holat `caps` orqali
serverga boradi va botda `/devices` ko'rsatadi.
