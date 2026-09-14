@echo off
setlocal
title Travel Finder Launcher
cd /d "%~dp0"

echo =======================================================
echo          TRAVEL FINDER - DOCKER RUNNER
echo =======================================================
echo.
echo [1/3] Avvio dei container Docker in background...
docker compose up -d

echo.
echo [2/3] Verifica disponibilita del backend Travel Finder...
set /a attempts=0
:WAIT_API
set /a attempts+=1
if %attempts% gtr 30 (
    echo [ERRORE] Timeout: il backend Docker non risponde su porta 8000.
    echo Controlla con 'docker compose logs' per i dettagli.
    pause
    exit /b 1
)

curl -s -f http://localhost:8000/api/v1/quota/ >nul 2>&1
if errorlevel 1 (
    timeout /t 1 /nobreak >nul
    goto WAIT_API
)

echo.
echo [3/3] Backend operativo! Apertura dell'interfaccia Web...
start http://localhost:8000/ui/
echo.
echo =======================================================
echo  Travel Finder e ora attivo su http://localhost:8000/ui/
echo =======================================================
timeout /t 2 >nul
exit
