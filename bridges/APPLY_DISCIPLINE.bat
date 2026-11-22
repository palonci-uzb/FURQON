@echo off
chcp 65001 >nul
if "%~1"=="" ( echo Ishlatish: APPLY_DISCIPLINE.bat "C:\yo'l\discipline" & exit /b 2 )
python "%~dp0discipline\apply_discipline.py" "%~1"
