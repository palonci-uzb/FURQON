@echo off
chcp 65001 >nul
if "%~1"=="" ( echo Ishlatish: APPLY_AIOS.bat "C:\yo'l\AIOS" & exit /b 2 )
python "%~dp0aios\apply_aios.py" "%~1"
if errorlevel 1 exit /b 1
echo.
echo Sinash (AIOS papkasida):  python test_aios_bridge.py
copy /Y "%~dp0aios\test_aios_bridge.py" "%~1\test_aios_bridge.py" >nul
