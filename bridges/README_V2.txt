FURQON KO'PRIGI v2 - ikkala saytga o'rnatish (faqat egasining akkaunti)

1) Discipline (Flask, TOWARD_YOUR_DREAMS papkasi):
   python bridges/discipline/apply_discipline.py "YO'L\TOWARD_YOUR_DREAMS"
   (yoki APPLY_DISCIPLINE.bat). Keyin GitHub'ga push -> Render qayta deploy.
   Eslatma: Discipline'da akkauntingiz Telegram orqali (Mini App) kirgan bo'lishi kerak: ko'prik telegram_id bo'yicha topadi.
2) Grow Up (AIOS papkasi, api_server.py turgan joy):
   python bridges/aios/apply_aios.py "YO'L\AIOS"   (yoki APPLY_AIOS.bat). Push -> deploy.
3) Ikkala saytda Render muhit o'zgaruvchisi:  FURQON_BRIDGE_KEY = (tools/make_bridge_key.py bilan yasalgan kalit, 24+ belgi)
4) FURQON .env:
   DISCIPLINE_URL=https://toward-your-dreams.onrender.com
   AIOS_URL=https://grow-up-bbqc.onrender.com
   FURQON_BRIDGE_KEY=(xuddi shu kalit)
   AIOS_USER_ID / DISCIPLINE_USER_ID=sizning Telegram ID'ngiz
5) Telegramda: /mirror now (zaxira), /hisobot 14 (Discipline), /natija (Grow Up), /natija Listening 31 7.0
Sinov: bridges/aios/test_aios_bridge.py (AIOS papkasida), bridges/discipline/test_furqon_bridge.py (Discipline'da pytest).
