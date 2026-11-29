@echo off
rem Konsol menusunu proje sanal ortamiyla baslatir (PySide6 gerekmez).
chcp 65001 >nul
setlocal
cd /d "%~dp0"

set "PY=.venv\Scripts\python.exe"
if not exist "%PY%" (
    echo Sanal ortam bulunamadi. Once kurulum.bat dosyasini bir kez calistirin.
    pause
    exit /b 1
)
if not exist "data\processed\satislar.csv" (
    echo Veri dosyalari bulunamadi: data\processed\satislar.csv
    pause
    exit /b 1
)
"%PY%" -P cli.py
pause
