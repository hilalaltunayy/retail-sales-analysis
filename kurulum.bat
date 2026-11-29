@echo off
rem Ilk kurulum: proje klasorunde .venv olusturur ve gerekli paketleri yalnizca oraya kurar.
rem Global Python ortamina dokunmaz. Paketler zaten kuruluysa tekrar kurmaz.
rem Paketleri yeniden kurmak icin:  kurulum.bat /yenile
chcp 65001 >nul
setlocal
cd /d "%~dp0"

if exist ".venv\Scripts\python.exe" (
    echo Sanal ortam bulundu: .venv
    goto check
)
where py >nul 2>nul
if errorlevel 1 (
    echo Python bulunamadi. https://www.python.org adresinden Python 3.11 veya ustunu kurun.
    pause
    exit /b 1
)
echo Sanal ortam olusturuluyor (.venv)...
py -3 -m venv .venv
if errorlevel 1 (
    echo Sanal ortam olusturulamadi.
    pause
    exit /b 1
)
goto install

:check
if /i "%~1"=="/yenile" goto install
".venv\Scripts\python.exe" -c "import pandas, numpy, matplotlib, openpyxl, PySide6.QtWidgets" >nul 2>nul
if errorlevel 1 goto install
echo Gerekli paketler zaten kurulu; yeniden kurulum yapilmadi.
goto done

:install
echo Paketler kuruluyor (yalnizca .venv icine)...
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -r requirements.txt
if errorlevel 1 (
    echo Paket kurulumu basarisiz oldu. Internet baglantinizi kontrol edin.
    pause
    exit /b 1
)

:done
echo.
echo Kurulum tamamlandi. Uygulamayi baslatmak icin baslat_gui.bat dosyasini calistirin.
if /i not "%~2"=="/sessiz" pause
