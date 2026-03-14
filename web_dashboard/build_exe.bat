@echo off
echo ============================================
echo   Aguas Viena - Build Configurador (.exe)
echo ============================================
echo.

REM Usa o venv se existir, senao o sistema
if exist "venv\Scripts\python.exe" (
    set PY=venv\Scripts\python.exe
    set PIP=venv\Scripts\pip.exe
) else (
    set PY=python
    set PIP=pip
)

echo [1/3] Verificando PyInstaller...
%PIP% install pyinstaller --quiet
if errorlevel 1 (
    echo ERRO: Falha ao instalar pyinstaller.
    pause
    exit /b 1
)

echo [2/3] Compilando configurador.exe...
%PY% -m PyInstaller ^
    --onefile ^
    --windowed ^
    --name "AguasViena-Configurador" ^
    --clean ^
    configurador.py

if errorlevel 1 (
    echo ERRO: Falha na compilacao.
    pause
    exit /b 1
)

echo [3/3] Concluido!
echo.
echo Executavel gerado em: dist\AguasViena-Configurador.exe
echo.
echo Para distribuir, copie a pasta web_dashboard inteira
echo e coloque o .exe dentro dela. O usuario executa o .exe
echo e o configurador cuida do resto.
echo.
pause
