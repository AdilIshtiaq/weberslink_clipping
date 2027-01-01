@echo off
title Weberslink Video Maker
cd /d "%~dp0"
set "UV=%USERPROFILE%\.local\bin\uv.exe"
if not exist "%UV%" (
  echo First run: downloading the setup tool. This needs internet.
  powershell -NoProfile -ExecutionPolicy Bypass -Command "irm https://astral.sh/uv/install.ps1 | iex"
)
if not exist "%UV%" goto failed
echo.
echo Write your video text, one scene per line. Save it, then close Notepad.
start /wait notepad script.txt
set "MUSIC="
if exist music.mp3 set "MUSIC=--music music.mp3"
echo Making your video. The first time takes a few minutes.
"%UV%" run --no-project --python 3.11 --with edge-tts --with imageio-ffmpeg --with httpx make_video.py --media media --key-file pexels_key.txt -o video.mp4 %MUSIC% script.txt
if errorlevel 1 goto failed
start "" video.mp4
exit /b 0
:failed
echo.
echo Something went wrong. Take a photo of this window and send it to your friend.
pause
exit /b 1
