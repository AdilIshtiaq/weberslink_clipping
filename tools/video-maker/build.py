"""Build the single file to share: a Windows launcher with make_video.py inside.

    python build.py        # writes dist/Weberslink-Video.bat
"""

from pathlib import Path

MARKER = "#PYTHON-BELOW"

LAUNCHER = r"""@echo off
title Weberslink Video Maker
set "SELF=%~f0"
set "WORK=%USERPROFILE%\Weberslink Video"
if not exist "%WORK%\media" mkdir "%WORK%\media"
cd /d "%WORK%"
powershell -NoProfile -ExecutionPolicy Bypass -Command "$t=[IO.File]::ReadAllText($env:SELF); [IO.File]::WriteAllText($env:WORK+'\make_video.py', $t.Substring($t.LastIndexOf('#PYTHON-BELOW')))"
if not exist make_video.py goto failed
set "UV=%USERPROFILE%\.local\bin\uv.exe"
if not exist "%UV%" (
  echo First run: downloading the setup tool. This needs internet.
  powershell -NoProfile -ExecutionPolicy Bypass -Command "irm https://astral.sh/uv/install.ps1 | iex"
)
if not exist "%UV%" goto failed
if not exist script.txt echo [city market] Small shops are moving online.>script.txt
echo.
echo Write your video text, one scene per line. Then save (Ctrl+S) and close Notepad.
start /wait notepad script.txt
set "MUSIC="
if exist music.mp3 set "MUSIC=--music music.mp3"
echo Making your video. The first time takes a few minutes.
"%UV%" run --no-project --python 3.11 --with edge-tts --with imageio-ffmpeg --with httpx python make_video.py --media media --key-file pexels_key.txt -o video.mp4 %MUSIC% script.txt
if errorlevel 1 goto failed
echo Your video is in: %WORK%
start "" video.mp4
start "" explorer "%WORK%"
pause
exit /b 0
:failed
echo.
echo Something went wrong. Take a photo of this window and send it to your friend.
pause
exit /b 1
"""


def build() -> Path:
    here = Path(__file__).parent
    script = (here / "make_video.py").read_text(encoding="utf-8")
    target = here / "dist" / "Weberslink-Video.bat"
    target.parent.mkdir(exist_ok=True)
    text = f"{LAUNCHER}{MARKER}\n{script}"
    target.write_text(text, encoding="utf-8", newline="\r\n")
    return target


if __name__ == "__main__":
    print(build())
