@echo off
chcp 65001 >nul
echo === FURQON: o'rnatish ===
where python >nul 2>nul
if errorlevel 1 (
  echo Python topilmadi. python.org dan 3.10 yoki yangisini o'rnating ("Add to PATH" ni belgilang).
  pause & exit /b 1
)
if not exist .venv (
  echo Virtual muhit yaratilmoqda...
  python -m venv .venv
)
call .venv\Scripts\activate.bat
python -m pip install --upgrade pip >nul
pip install -r requirements.txt
if errorlevel 1 ( echo Kutubxonalar o'rnatilmadi. & pause & exit /b 1 )
if not exist .env (
  copy .env.example .env >nul
  echo.
  echo .env fayli yaratildi. Uni Notepad bilan oching va TELEGRAM_BOT_TOKEN, SETUP_PIN ni to'ldiring.
  notepad .env
)
echo.
echo Tayyor. Keyingi qadam: test.bat, keyin start.bat
pause
