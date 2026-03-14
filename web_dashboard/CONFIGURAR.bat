@echo off
chcp 65001 >nul
title Aguas Viena - Configuracao Inicial
color 0B

echo.
echo  ========================================
echo    Aguas Viena - Configuracao Inicial
echo  ========================================
echo.

cd /d "%~dp0"

:: --- Verifica Python ---
python --version >nul 2>&1
if errorlevel 1 (
    echo  [ERRO] Python nao encontrado!
    echo  Instale o Python 3.10+ em python.org
    echo  Marque "Add Python to PATH" na instalacao.
    echo.
    pause
    exit /b 1
)
echo  [OK] Python encontrado.

:: --- Cria venv ---
if not exist "venv\Scripts\python.exe" (
    echo.
    echo  Criando ambiente virtual...
    python -m venv venv
    if errorlevel 1 (
        echo  [ERRO] Falha ao criar venv.
        pause
        exit /b 1
    )
    echo  [OK] Ambiente virtual criado.
) else (
    echo  [OK] Ambiente virtual ja existe.
)

:: --- Instala dependencias ---
echo.
echo  Instalando dependencias...
venv\Scripts\pip.exe install -r requirements.txt -q
if errorlevel 1 (
    echo  [ERRO] Falha ao instalar dependencias.
    pause
    exit /b 1
)
echo  [OK] Dependencias instaladas.

:: --- Migracoes ---
echo.
echo  Aplicando migracoes do banco de dados...
venv\Scripts\python.exe manage.py migrate --run-syncdb
echo  [OK] Banco de dados pronto.

:: --- Coletar estaticos ---
echo.
echo  Coletando arquivos estaticos...
venv\Scripts\python.exe manage.py collectstatic --noinput -q
echo  [OK] Estaticos coletados.

:: --- Criar usuario admin ---
echo.
echo  ========================================
echo    Criar usuario administrador
echo  ========================================
echo.
set /p "CRIAR_USER=Deseja criar um usuario admin? (S/N): "
if /i "%CRIAR_USER%"=="S" (
    echo.
    set /p "ADM_USER=  Usuario: "
    set /p "ADM_EMAIL=  E-mail: "
    set /p "ADM_PASS=  Senha: "
    echo.
    set "DJANGO_SUPERUSER_USERNAME=%ADM_USER%"
    set "DJANGO_SUPERUSER_EMAIL=%ADM_EMAIL%"
    set "DJANGO_SUPERUSER_PASSWORD=%ADM_PASS%"
    venv\Scripts\python.exe manage.py createsuperuser --noinput 2>nul
    if errorlevel 1 (
        echo  [AVISO] Usuario ja pode existir ou houve erro.
    ) else (
        echo  [OK] Usuario criado com sucesso!
    )
)

echo.
echo  ========================================
echo    Configuracao concluida!
echo  ========================================
echo.
echo  Agora use INICIAR.bat para rodar o sistema.
echo.
pause
