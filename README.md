# Текстовый принт → STL

![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)
![Python](https://img.shields.io/badge/Python-3.10%2B-blue.svg)
![GUI](https://img.shields.io/badge/GUI-PySide6-41cd52.svg)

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

Требования: Python 3.10+, Linux (X11/Wayland), ibus или другой метод ввода для кириллицы.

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
├── requirements.txt
├── LICENSE
└── docs/
    └── screenshot.png
```

## License

[MIT](LICENSE) — см. файл LICENSE.