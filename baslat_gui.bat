@echo off
rem Masaustu uygulamasini proje sanal ortamiyla baslatir. Paket kurmaz.
chcp 65001 >nul
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo Sanal ortam bulunamadi. Once kurulum.bat dosyasini bir kez calistirin.
    pause
    exit /b 1
)
if not exist "data\processed\satislar.csv" (
    echo Veri dosyalari bulunamadi: data\processed\satislar.csv
    echo README.md dosyasindaki "Veriyi yeniden uretme" adimlarini izleyin.
    pause
    exit /b 1
)
".venv\Scripts\python.exe" -P gui.py
if errorlevel 1 (
    echo.
    echo Uygulama bir hatayla kapandi. Ayrintilar: logs\app.log
    pause
)
