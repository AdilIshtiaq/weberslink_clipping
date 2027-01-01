@echo off
title Weberslink
cd /d "%~dp0"
if not exist docker-compose.yml (
  echo The files are still inside the zip. Extract the whole zip first, then run START.
  goto stop
)
where docker >nul 2>nul
if errorlevel 1 (
  echo Docker Desktop is needed. Install it from the page that opens, restart the PC,
  echo then double-click START again.
  start "" https://www.docker.com/products/docker-desktop/
  goto stop
)
docker info >nul 2>nul
if not errorlevel 1 goto ready
echo Starting Docker Desktop...
start "" "%ProgramFiles%\Docker\Docker\Docker Desktop.exe"
set TRIES=0
:waitdocker
timeout /t 5 /nobreak >nul
docker info >nul 2>nul
if not errorlevel 1 goto ready
set /a TRIES+=1
if %TRIES% lss 36 goto waitdocker
echo Docker did not start. Open Docker Desktop, wait until it says it is running, then run START again.
goto stop
:ready
if exist .env goto run
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\windows-setup.ps1
if not exist .env goto failed
echo.
echo Notepad opens your settings. Paste your two keys after these names:
echo    ASSEMBLY_AI_API_KEY=    from https://www.assemblyai.com
echo    GOOGLE_API_KEY=         from https://aistudio.google.com/apikey
echo Then save (Ctrl+S) and close Notepad.
start /wait notepad .env
:run
echo.
echo Starting Weberslink. The first time can take 30 minutes or more.
docker compose up -d --build
if errorlevel 1 goto failed
echo Waiting for the website...
set TRIES=0
:waitsite
timeout /t 5 /nobreak >nul
curl -s -o nul http://localhost:3107
if not errorlevel 1 goto open
set /a TRIES+=1
if %TRIES% lss 60 goto waitsite
goto failed
:open
start "" http://localhost:3107
echo Weberslink is running at http://localhost:3107
goto stop
:failed
echo.
echo Something went wrong. Take a photo of this window and send it to your friend.
:stop
pause
