@echo off
setlocal
title Travel Finder Launcher
cd /d "%~dp0"

echo =======================================================
echo          TRAVEL FINDER - DOCKER RUNNER
echo =======================================================
echo.
REM # ARCHITETTURA: Controllo preventivo del demone Docker per evitare crash sulla named pipe di Windows (WSL2/Hyper-V).
REM # TRADE-OFF: Polling a intervalli di 2s (max 60 tentativi = 120s) per gestire l'avvio a freddo di Docker Desktop senza bloccare indefinitamente lo script.
echo [1/4] Verifica disponibilita del demone Docker...
docker info >nul 2>&1
if not errorlevel 1 goto DOCKER_READY

echo Demone Docker non attivo. Avvio automatico di Docker Desktop in corso...
set "DOCKER_DIR=C:\Program Files\Docker\Docker"
set "DOCKER_BIN=%DOCKER_DIR%\Docker Desktop.exe"
if not exist "%DOCKER_BIN%" (
    echo [ERRORE] Eseguibile di Docker Desktop non trovato in: %DOCKER_BIN%
    mshta "javascript:alert('Travel Finder - Errore:\nDocker Desktop non trovato in:\n%DOCKER_BIN%');close();"
    exit /b 1
)

REM # ARCHITETTURA: Se disponibile, usa il collegamento ufficiale del menu Start per garantire l'avvio
REM # con i corretti privilegi del servizio Windows com.docker.service; altrimenti avvia con /D e /min.
if exist "%APPDATA%\Microsoft\Windows\Start Menu\Programs\Docker Desktop.lnk" (
    start "" "%APPDATA%\Microsoft\Windows\Start Menu\Programs\Docker Desktop.lnk"
) else (
    start "" /min /D "%DOCKER_DIR%" "%DOCKER_BIN%"
)

set /a docker_attempts=0
echo In attesa che il motore Docker sia pronto...
:WAIT_DOCKER
set /a docker_attempts+=1
if %docker_attempts% gtr 60 (
    echo.
    echo [ERRORE] Timeout nell'avvio del demone Docker (oltre 180s).
    echo Verifica che il backend di virtualizzazione (WSL2) funzioni correttamente.
    mshta "javascript:alert('Travel Finder - Errore:\nTimeout avvio demone Docker (>180s).\nVerifica che WSL2 sia operativo.');close();"
    exit /b 1
)

REM # ARCHITETTURA: Usa ping per il delay invece di timeout, poiché timeout si arresta con errore
REM # "ERROR: Input redirection is not supported" se eseguito in modalità headless/nascosta (VBScript WindowStyle=0).
ping -n 3 127.0.0.1 >nul
docker info >nul 2>&1
if errorlevel 1 (
    echo Attesa avvio motore Docker: tentativo %docker_attempts%/60...
    goto WAIT_DOCKER
)
echo.
echo Demone Docker agganciato ed operativo!

:DOCKER_READY
echo.
echo [2/4] Avvio dei container Docker in background...
docker compose up -d
if errorlevel 1 (
    echo [AVVISO] Primo tentativo di avvio non riuscito, riprovo tra 3s...
    ping -n 4 127.0.0.1 >nul
    docker compose up -d
)

echo.
echo [3/4] Verifica disponibilita del backend Travel Finder...
set /a attempts=0
:WAIT_API
set /a attempts+=1
if %attempts% gtr 45 (
    echo [ERRORE] Timeout: il backend Docker non risponde su porta 8000.
    echo Controlla con 'docker compose logs' per i dettagli.
    mshta "javascript:alert('Travel Finder - Errore:\nIl backend non risponde su porta 8000 dopo 90s.\nControlla docker compose logs.');close();"
    exit /b 1
)

curl.exe -s -f http://localhost:8000/api/v1/quota/ >nul 2>&1
if errorlevel 1 (
    ping -n 3 127.0.0.1 >nul
    goto WAIT_API
)

echo.
echo [4/4] Backend operativo! Apertura dell'interfaccia Web in Google Chrome...

REM # ARCHITETTURA: Rilevazione deterministica di Google Chrome per aprire esattamente il browser richiesto.
REM # Se Google Chrome e presente nei percorsi standard, viene lanciato direttamente con la URL di destinazione.
REM # Se assente, viene eseguito il fallback sul browser predefinito di sistema tramite Start-Process.
set "CHROME_BIN="
if exist "C:\Program Files\Google\Chrome\Application\chrome.exe" set "CHROME_BIN=C:\Program Files\Google\Chrome\Application\chrome.exe"
if not defined CHROME_BIN if exist "C:\Program Files (x86)\Google\Chrome\Application\chrome.exe" set "CHROME_BIN=C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"
if not defined CHROME_BIN if exist "%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe" set "CHROME_BIN=%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"

if defined CHROME_BIN (
    echo Avvio eseguibile: "%CHROME_BIN%"
    start "" "%CHROME_BIN%" "http://localhost:8000/ui/"
) else (
    echo Google Chrome non trovato in percorsi noti, avvio con browser predefinito...
    powershell -NoProfile -Command "Start-Process 'http://localhost:8000/ui/'"
)

echo.
echo =======================================================
echo  Travel Finder e ora attivo su http://localhost:8000/ui/
echo =======================================================
ping -n 3 127.0.0.1 >nul
exit

