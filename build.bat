@echo off
REM Optional: build yt-dl-vr.exe on your own PC instead of on GitHub.
REM Needs Python 3.10+ from python.org ("Add python.exe to PATH" ticked).
cd /d "%~dp0"

python -m pip install --upgrade pyinstaller tkinterdnd2
if errorlevel 1 goto fail

python -m PyInstaller --noconfirm --onefile --windowed --name yt-dl-vr --icon assets\icon.ico --add-data "assets;assets" --collect-all tkinterdnd2 --paths app app\launcher.py
if errorlevel 1 goto fail

echo.
echo Done: dist\yt-dl-vr.exe
echo Note: a local build does not update itself. Builds from GitHub do.
pause
exit /b 0

:fail
echo Build failed.
pause
exit /b 1
