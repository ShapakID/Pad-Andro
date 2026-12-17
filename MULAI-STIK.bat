@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Phone Stick - HP jadi stik laptop

where py >nul 2>nul
if %errorlevel%==0 (
  set "PY=py -3"
) else (
  where python >nul 2>nul
  if errorlevel 1 (
    echo Python belum terpasang. Mencoba memasangnya otomatis lewat winget...
    where winget >nul 2>nul
    if errorlevel 1 (
      echo winget tidak ditemukan. Install Python 3.10+ dari python.org,
      echo centang "Add python.exe to PATH", lalu dobel-klik file ini lagi.
      pause
      exit /b 1
    )
    winget install --id Python.Python.3.12 -e --accept-source-agreements --accept-package-agreements
    where py >nul 2>nul
    if errorlevel 1 (
      echo Python terpasang tapi belum terbaca di jendela ini.
      echo Tutup jendela ini, lalu dobel-klik MULAI-STIK.bat sekali lagi.
      pause
      exit /b 1
    )
    set "PY=py -3"
  ) else (
    set "PY=python"
  )
)

echo Menyiapkan Phone Stick...
echo Kalau Windows minta izin administrator buat driver gamepad virtual, itu dari vgamepad/ViGEmBus. Izinkan saja.
echo.
%PY% -m pip install --upgrade vgamepad qrcode
if errorlevel 1 (
  echo.
  echo Install vgamepad/qrcode gagal. Stik tetap dicoba jalan dengan mode cadangan yang tersedia.
  echo.
)

echo.
echo Menyalakan penerima. Scan QR yang muncul pakai HP yang satu WiFi dengan laptop ini.
echo Berhenti: tekan Ctrl+C di jendela ini.
echo.
%PY% server.py
echo.
echo Penerima berhenti.
pause
