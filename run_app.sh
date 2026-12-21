#!/bin/bash
# Запуск приложения «Текстовый принт → STL»
# Работает и при запуске напрямую, и через симлинк из любой директории
DIR="$(dirname "$(readlink -f "$0")")"
cd "$DIR"
exec venv/bin/python tshirt_print_app.py "$@"