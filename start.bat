@echo off
title XTAM Loader · NOC Bogota
color 0A
echo.
echo  ========================================
echo   XTAM Loader · NOC Bogota Tool
echo  ========================================
echo.

:: Check if Python is installed
python --version >nul 2>&1
if errorlevel 1 (
    echo  [ERROR] Python no encontrado.
    echo  Instala Python 3.10+ desde https://python.org
    pause
    exit /b 1
)

:: Install dependencies if needed
echo  Verificando dependencias...
pip install -r requirements.txt --quiet

echo.
echo  Iniciando servidor en http://localhost:8000
echo  Presiona Ctrl+C para detener.
echo.

:: Open browser after 2 seconds
start /b cmd /c "timeout /t 2 /nobreak >nul && start http://localhost:8000"

:: Start FastAPI
python backend/main.py

pause
