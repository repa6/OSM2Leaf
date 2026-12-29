@echo off
rem leafmod dla Leafa ZE1 / for the Leaf ZE1: uruchomienie z Windows (WSL z Ubuntu). / Start from Windows (WSL with Ubuntu).
rem Pierwsze uruchomienie instaluje leafmod w WSL i pyta o haslo sudo. / The first run installs leafmod in WSL and asks for the sudo password.
chcp 65001 >nul
where wsl >nul 2>nul
if errorlevel 1 goto brakwsl
wsl --cd "%~dp0" -e bash -lc "bash instaluj.sh --bez-setup >/dev/null && { [ -f ~/leaf-ze1/leafmod-dane/ustawienia.json ] || ~/.local/bin/leafmod-ze1 setup; } && ~/.local/bin/leafmod-ze1"
pause
exit /b
:brakwsl
echo Brak WSL. Zainstaluj go poleceniem (PowerShell jako administrator): wsl --install -d Ubuntu
echo WSL is missing. Install it with (PowerShell as administrator): wsl --install -d Ubuntu
pause
