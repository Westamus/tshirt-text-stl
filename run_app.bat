@echo off
rem Запуск «Текстовый принт → STL» на Windows из исходников
cd /d "%~dp0"

where python >nul 2>nul
if errorlevel 1 (
    echo Python не найден. Установите Python 3.10+ с python.org ^(галочка "Add to PATH"^) и запустите снова.
    pause
    exit /b 1
)

if not exist venv (
    echo == Создаю виртуальное окружение venv\ ==
    python -m venv venv
    if errorlevel 1 (
        echo Ошибка создания venv
        pause
        exit /b 1
    )
)

echo == Ставлю зависимости ==
venv\Scripts\python -m pip install --upgrade pip >nul
venv\Scripts\python -m pip install -r requirements.txt
if errorlevel 1 (
    echo Ошибка установки зависимостей
    pause
    exit /b 1
)

echo == Запускаю ==
venv\Scripts\python tshirt_print_app.py