@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
echo Чудо Обувь
echo 1. Запуск PostgreSQL через Docker Desktop
echo 2. Локальный просмотр без сервера
echo 3. Выйти
choice /C 123 /N /M "Выберите 1, 2 или 3 "
if errorlevel 3 exit /b 0
if errorlevel 2 goto offline
set "mode=--docker"
goto setup
:offline
set "mode=--offline"
:setup
set "app_python=.venv\Scripts\python.exe"
if exist "%app_python%" goto packages
echo Подготовка окружения Python...
py -3 -m venv .venv
if not errorlevel 1 goto packages
python -m venv .venv
if errorlevel 1 goto fail
:packages
"%app_python%" -c "raise SystemExit(__import__('sys').version_info < (3, 10))"
if errorlevel 1 goto fail
"%app_python%" -c "import PyQt5.QtWidgets, psycopg2" 2>nul
if not errorlevel 1 goto start
echo Установка зависимостей. Для первого запуска требуется интернет.
"%app_python%" -m pip install -r requirements.txt
if errorlevel 1 goto fail
:start
"%app_python%" -m src %mode%
if errorlevel 1 goto fail
exit /b 0
:fail
echo Запуск прерван. Проверьте наличие Python 3.10 или новее и сообщение об ошибке выше.
echo Подробная инструкция находится в docs\setup.md
pause
exit /b 1
