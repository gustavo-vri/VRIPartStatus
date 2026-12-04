@echo off
chcp 65001 >nul
cd /d "%~dp0"
REM Cria uma tarefa no Agendador do Windows que roda todo dia as 06:47.
REM O programa so trabalha ate concluir a verificacao do mes; nos demais dias sai na hora.
REM Rodar diariamente permite completar o mes mesmo com as cotas diarias das APIs.
schtasks /Create /TN "VRI PartStatus - verificacao mensal" /TR "\"%~dp0.venv\Scripts\python.exe\" \"%~dp0app.py\" --auto" /SC DAILY /ST 06:47 /F
if errorlevel 1 ( echo Nao foi possivel criar a tarefa. Tente executar como administrador. ) else ( echo Tarefa criada. Relatorios em: %~dp0relatorios )
echo Para remover: schtasks /Delete /TN "VRI PartStatus - verificacao mensal" /F
pause
