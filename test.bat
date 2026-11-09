@echo off
chcp 65001 >nul
call .venv\Scripts\activate.bat
echo === 1) Oflayn sinov: 1-bosqich ===
python tools\test_stage1.py
if errorlevel 1 ( echo 1-BOSQICH SINOVI YIQILDI & pause & exit /b 1 )
echo.
echo === 2) Oflayn sinov: 2-bosqich (AI Router) ===
python tools\test_stage2.py
if errorlevel 1 ( echo 2-BOSQICH SINOVI YIQILDI & pause & exit /b 1 )
echo.
echo === 3) Oflayn sinov: 3-bosqich (Notification Center) ===
python tools\test_stage3.py
if errorlevel 1 ( echo 3-BOSQICH SINOVI YIQILDI & pause & exit /b 1 )
echo.
echo === 3b) Android mantiqi: Java va Python solishtiruvi ===
python tools\test_android_logic.py
if errorlevel 1 ( echo ANDROID MANTIQ SINOVI YIQILDI & pause & exit /b 1 )
echo.
echo === 3c) Oflayn sinov: 5-bosqich (Memory) ===
python tools\test_stage5.py
if errorlevel 1 ( echo 5-BOSQICH SINOVI YIQILDI & pause & exit /b 1 )
echo.
echo === 3d) Oflayn sinov: 6-bosqich (Life Tracker) ===
python tools\test_stage6.py
if errorlevel 1 ( echo 6-BOSQICH SINOVI YIQILDI & pause & exit /b 1 )
echo.
echo === 3e) Oflayn sinov: 7-bosqich (Connectors) ===
python tools\test_stage7.py
if errorlevel 1 ( echo 7-BOSQICH SINOVI YIQILDI & pause & exit /b 1 )
echo.
echo === 3f) Oflayn sinov: 8-bosqich (Device Control) ===
python tools\test_stage8.py
if errorlevel 1 ( echo 8-BOSQICH SINOVI YIQILDI & pause & exit /b 1 )
echo.
echo === 3g) Oflayn sinov: 9-bosqich (Mind) ===
python tools\test_stage9.py
if errorlevel 1 ( echo 9-BOSQICH SINOVI YIQILDI & pause & exit /b 1 )
echo.
echo === 3h) Oflayn sinov: 9.1 (kun rejasi, AI amallari, ilova chati) ===
python tools\test_stage9b.py
if errorlevel 1 ( echo 9.1 SINOVI YIQILDI & pause & exit /b 1 )
echo.
echo === 3i) Oflayn sinov: 9.2 (ilovalar ro'yxati, statistika, miya grafi) ===
python tools\test_stage9c.py
if errorlevel 1 ( echo 9.2 SINOVI YIQILDI & pause & exit /b 1 )
echo.
echo === 3j) Oflayn sinov: 10 (zaxira, tiklash, xavfsizlik) ===
python tools\test_stage10.py
if errorlevel 1 ( echo 10 SINOVI YIQILDI & pause & exit /b 1 )
echo.
echo === 3k) Oflayn sinov: ovozni matnga aylantirish (STT) ===
python tools\test_stt.py
if errorlevel 1 ( echo STT SINOVI YIQILDI & pause & exit /b 1 )
echo.
echo === 4) Token va sozlamalarni tekshirish ===
python run.py --check
echo.
echo === 5) Jonli AI sinovi (kamida bitta kalit kerak) ===
python run.py --ai-test "Salom! Bir jumlada o'zingni tanishtir."
echo.
echo === 6) Model nomlarini tekshirish ===
python tools\list_models.py
pause
