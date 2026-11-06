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
echo === 4) Token va sozlamalarni tekshirish ===
python run.py --check
echo.
echo === 5) Jonli AI sinovi (kamida bitta kalit kerak) ===
python run.py --ai-test "Salom! Bir jumlada o'zingni tanishtir."
echo.
echo === 6) Model nomlarini tekshirish ===
python tools\list_models.py
pause
