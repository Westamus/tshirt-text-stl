#!/bin/bash
# Установка «Текстовый принт → STL»: venv, зависимости, запись в меню приложений
set -euo pipefail
DIR="$(dirname "$(readlink -f "$0")")"
cd "$DIR"

if [ ! -d venv ]; then
    echo "== Создаю виртуальное окружение venv/"
    python3 -m venv venv
fi

echo "== Ставлю зависимости"
venv/bin/pip install --upgrade pip >/dev/null
venv/bin/pip install -r requirements.txt

echo "== Добавляю запись в меню приложений"
mkdir -p "$HOME/.local/share/applications"
sed "s|@DIR@|$DIR|g" tshirt-print.desktop.in > "$HOME/.local/share/applications/tshirt-print.desktop"
command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database "$HOME/.local/share/applications" 2>/dev/null || true

echo
echo "Готово. Запуск: ./run_app.sh  или меню «Текстовый принт → STL»"