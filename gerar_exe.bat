@echo off
cd /d "%~dp0"
REM Gera um executavel (pasta dist\VRI_PartStatus) para distribuir sem instalar Python.
.venv\Scripts\python.exe -m pip install pyinstaller
.venv\Scripts\python.exe -m PyInstaller --noconfirm --windowed --name VRI_PartStatus --icon assets\icone.ico --add-data "assets;assets" --collect-all customtkinter app.py
echo Executavel em dist\VRI_PartStatus\VRI_PartStatus.exe
pause
