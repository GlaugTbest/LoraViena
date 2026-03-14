@echo off
chcp 65001 >nul
title Aguas Viena - Sistema IoT
color 0B

echo.
echo  ========================================
echo       Aguas Viena - Sistema IoT
echo  ========================================
echo.

cd /d "%~dp0"

:: --- Verifica venv ---
if not exist "venv\Scripts\python.exe" (
    echo  [ERRO] Ambiente nao configurado!
    echo  Execute CONFIGURAR.bat primeiro.
    echo.
    pause
    exit /b 1
)

:: --- Inicia a ponte serial (em segundo plano) ---
echo  Iniciando ponte serial (LoRa -^> Firebase)...
start "" /B venv\Scripts\python.exe manage.py serial_bridge
echo  [OK] Ponte serial rodando em segundo plano.
echo.

:: --- Inicia o servidor ---
echo  Iniciando servidor na porta 8000...
echo  Acesse: http://localhost:8000
echo.
echo  Para acessar de outro dispositivo da rede,
echo  use o IP desta maquina (ex: http://192.168.x.x:8000)
echo.
echo  Pressione Ctrl+C para encerrar tudo.
echo  ========================================
echo.

venv\Scripts\python.exe manage.py runserver 0.0.0.0:8000
