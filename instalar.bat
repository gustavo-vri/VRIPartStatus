@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo ============================================
echo   VRI PartStatus - instalacao
echo ============================================
where py >nul 2>nul
if errorlevel 1 (
  echo.
  echo Python nao encontrado.
  echo Instale o Python 3.11 ou superior em https://www.python.org/downloads/
  echo e marque a opcao "Add python.exe to PATH". Depois rode este arquivo de novo.
  pause
  exit /b 1
)
py -3 -m venv .venv
if errorlevel 1 ( echo Falha ao criar o ambiente virtual. & pause & exit /b 1 )
.venv\Scripts\python.exe -m pip install --upgrade pip
.venv\Scripts\python.exe -m pip install -r requirements.txt
if errorlevel 1 ( echo Falha ao instalar as dependencias. Verifique a internet/proxy. & pause & exit /b 1 )
echo.
echo Instalacao concluida! Use "executar.bat" para abrir o programa.
pause
