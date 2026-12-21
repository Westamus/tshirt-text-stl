# Текстовый принт → STL

![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)
![Python](https://img.shields.io/badge/Python-3.10%2B-blue.svg)
![GUI](https://img.shields.io/badge/GUI-PySide6-41cd52.svg)
![Release](https://img.shields.io/github/v/release/Westamus/tshirt-text-stl)

**Text Print → STL** — настольное приложение для создания текстовых принтов для футболок: набираешь фразу на русском, задаёшь высоту букв и толщину рельефа — получаешь готовый к печати watertight STL для 3D-принтера.

![Скриншот приложения](docs/screenshot.png)

## Возможности

- **Поддержка кириллицы** — ввод через системный метод ввода (ibus/fcitx), список шрифтов автоматически фильтруется по наличию кириллических глифов
- **Живой предпросмотр** — рендер с масштабной линейкой 10 см и габаритами принта
- **Точные размеры** — высота буквы в см (пресеты 3/5/7/10/15/20 или своё значение), толщина рельефа в мм (по умолчанию 0.2 мм)
- **Многострочный текст**, межбуквенный и межстрочный интервалы, центрирование
- **Экспорт в STL** — watertight-мешь, размеры в миллиметрах (Cura, OrcaSlicer, PrusaSlicer — как есть)
- **CLI** — тот же движок доступен из командной строки
- Светлая/тёмная тема, автосохранение сессии, горячая клавиша **Ctrl+E** — экспорт

## Установка

Требования: Python 3.10+, Linux (X11/Wayland) или Windows 10/11 (x64). На Linux для кириллицы — ibus или другой метод ввода; на Windows Qt работает с системным IME нативно.

```bash
git clone https://github.com/Westamus/tshirt-text-stl.git
cd tshirt-text-stl
./install.sh
```

Скрипт создаст окружение `venv/`, поставит зависимости и добавит «Текстовый принт → STL» в меню приложений.

## Запуск

```bash
./run_app.sh
```

Или из меню приложений. Или напрямую:

```bash
venv/bin/python tshirt_print_app.py
```

> **Примечание для Linux:** приложение на Qt получает русский текст через ibus (`QT_IM_MODULE=ibus` выставляется автоматически). Если кириллица не печатается — проверь, что системный метод ввода запущен (`ibus-daemon`). Tkinter здесь сознательно не используется: он не принимает кириллицу через ibus (сломана XIM-интеграция), Qt работает с ibus нативно.

## Использование

1. Набери текст в поле (Enter — новая строка).
2. Выбери шрифт (в списке только шрифты с кириллицей).
3. Задай высоту буквы (см) и толщину (мм).
4. Смотри предпросмотр и габариты — жми **«Экспорт в STL»** или **Ctrl+E**.
5. Открой файл в слайсере и печатай: модель watertight, размеры в мм.

## Пошаговое руководство

Весь путь от идеи до футболки — по шагам, с фотографиями:

**1. Приложение** — набираем текст, выбираем шрифт, задаём высоту букв и толщину рельефа, экспортируем STL.

![Шаг 1: приложение](docs/guide/01-app.png)

**2. Cura** — открываем STL в слайсере, проверяем размеры и печатаем.

![Шаг 2: Cura](docs/guide/02-cura.png)

**3. Утюг** — переносим принт на футболку утюгом.

![Шаг 3: утюг](docs/guide/03-iron.jpg)

**4. Бумага** — аккуратно убираем бумагу после того, как прогладили.

![Шаг 4: бумага](docs/guide/04-paper.jpg)

**5. Селфи** — готово! Футболка с собственным принтом.

![Шаг 5: селфи](docs/guide/05-selfie.jpg)

## Linux

**Готовый AppImage** (Python ставить не нужно): скачайте **`TextPrintSTL-<версия>-x86_64.AppImage`** из [Releases](https://github.com/Westamus/tshirt-text-stl/releases), сделайте исполняемым и запустите:

```bash
chmod +x TextPrintSTL-*-x86_64.AppImage
./TextPrintSTL-*-x86_64.AppImage
```

Кириллица на Linux печатается через системный метод ввода (ibus/fcitx) — приложение получает её нативно.

## Windows

**Готовый exe** (Python ставить не нужно): скачайте **`TextPrintSTL-<версия>-win64.exe`** из [Releases](https://github.com/Westamus/tshirt-text-stl/releases) и запустите.

Из исходников — двойной клик по `run_app.bat` или вручную:

```powershell
python -m venv venv
venv\Scripts\pip install -r requirements.txt
venv\Scripts\python tshirt_print_app.py
```

Кириллица на Windows печатается через системный метод ввода (Microsoft Russian и другие) — дополнительная настройка не нужна.

## Командная строка

```bash
venv/bin/python text_to_stl.py "ПРИВЕТ МИР" --height-cm 5 --thickness-mm 2 -o privet.stl
venv/bin/python text_to_stl.py "Ёжик\nёжик" --font /usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf --height-mode cap
```

Ключи: `--height-cm` (высота буквы), `--thickness-mm` (рельеф), `--font` (путь к .ttf/.otf), `--tracking` (межбуквенный интервал, доли em), `--line-height`, `--height-mode bbox|cap`, `--curve-steps`, `--no-center`, `-o` (файл результата).

Как библиотека:

```python
from text_to_stl import text_to_stl

info = text_to_stl(text="Привет", height_cm=5.5, thickness_mm=0.2, out_path="out.stl")
print(info["size_mm"], info["watertight"], info["triangles"])
```

## Как это устроено

- **Движок** (`text_to_stl.py`): fontTools достаёт контуры глифов (включая дырки) → shapely собирает полигоны → trimesh экструдирует и триангулирует (mapbox_earcut, опционально manifold3d) → бинарный STL. Все размеры в миллиметрах.
- **GUI** (`tshirt_print_app.py`): PySide6 (Qt); предпросмотр рисуется Pillow и показывается как QPixmap. Скан шрифтов и экспорт STL — в фоновых потоках, интерфейс не зависает.
- **Проверка качества:** каждый экспорт перечитывается тримешем — `is_watertight`, габариты, число треугольников.

## Структура проекта

```
├── tshirt_print_app.py      # Qt GUI + предпросмотр
├── text_to_stl.py           # движок генерации STL (CLI + библиотека)
├── run_app.sh               # launcher (работает через симлинк из любой директории)
├── install.sh               # установка: venv + зависимости + запись меню
├── tshirt-print.desktop.in  # шаблон записи меню
├── run_app.bat              # launcher для Windows (из исходников)
├── requirements.txt
├── LICENSE
├── assets/
│   ├── icon.ico             # иконка приложения (exe для Windows)
│   ├── icon.png
│   └── icon512.png          # иконка 512px для AppImage/меню
├── packaging/
│   ├── tshirt_print_app.spec  # PyInstaller-спека (onefile, windowed)
│   └── build_appimage.sh      # сборка Linux-AppImage (PyInstaller → AppDir → appimagetool)
├── .github/workflows/
│   └── release.yml          # по тегу: Windows-exe + Linux-AppImage → GitHub Release
└── docs/
    ├── screenshot.png
    └── guide/               # фото пошагового руководства (шаги 1–5)
```

## License

[MIT](LICENSE) — см. файл LICENSE.