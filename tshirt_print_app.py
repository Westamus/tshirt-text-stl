#!/usr/bin/env python3
"""
tshirt_print_app.py — приложение для создания текстовых принтов для футболок.
GUI на PySide6 (Qt) — корректно печатает кириллицу через ibus (QT_IM_MODULE=ibus).

Возможности:
  • ввод текста (многострочный, кириллица)
  • выбор шрифта из системных с поддержкой кириллицы
  • настройка высоты буквы (см) и толщины (мм)
  • живой предпросмотр с масштабной линейкой и размерами
  • экспорт в STL (watertight-меши, точные размеры в мм)
  • автосохранение сессии, Ctrl+E, светлая/тёмная тема

Запуск:
    venv/bin/python tshirt_print_app.py
"""
from __future__ import annotations

import glob
import json
import os
import sys

# Qt берёт ввод через ibus (QT_IM_MODULE=ibus) — так печатается кириллица на Linux.
# На Windows/macOS Qt использует системный IME нативно, переменная не нужна.
if sys.platform.startswith("linux"):
    os.environ.setdefault("QT_IM_MODULE", "ibus")

from PySide6.QtCore import Qt, QThread, QTimer, Signal
from PySide6.QtGui import QPixmap, QImage, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QLabel, QTextEdit, QComboBox,
    QDoubleSpinBox, QPushButton, QFrame, QVBoxLayout, QHBoxLayout,
    QRadioButton, QCheckBox, QButtonGroup, QFileDialog, QMessageBox,
    QStatusBar, QSizePolicy,
)
from PIL import Image, ImageDraw, ImageFont

# Backend (генерация STL)
from text_to_stl import text_to_stl, find_cyrillic_font

def _session_file() -> str:
    """Где лежит session.json: рядом с исходниками; в собранном PyInstaller-бандле — в домашнем каталоге."""
    if getattr(sys, "frozen", False):
        base = os.path.join(os.path.expanduser("~"), ".tshirt_text_stl")
        try:
            os.makedirs(base, exist_ok=True)
        except OSError:
            base = os.path.dirname(os.path.abspath(__file__))
        return os.path.join(base, "session.json")
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "session.json")


SESSION_FILE = _session_file()

# ---------------------------------------------------------------------------
# Темы (цвета для Qt-QSS и рендера предпросмотра)
# ---------------------------------------------------------------------------
THEMES = {
    "light": {
        "bg": "#f5f6f8", "panel": "#ffffff", "fg": "#1a1d21", "muted": "#6b7280",
        "accent": "#2563eb", "accent_fg": "#ffffff", "border": "#d1d5db",
        "preview_bg": "#ffffff", "canvas_bg": "#eef0f3", "chip": "#e5e7eb",
        "chip_active": "#2563eb", "status_bg": "#e8eaed",
    },
    "dark": {
        "bg": "#1a1d21", "panel": "#22262b", "fg": "#e8eaed", "muted": "#9aa0a6",
        "accent": "#3b82f6", "accent_fg": "#ffffff", "border": "#3c4043",
        "preview_bg": "#2a2e33", "canvas_bg": "#1a1d21", "chip": "#3c4043",
        "chip_active": "#3b82f6", "status_bg": "#2a2e33",
    },
}

HEIGHT_PRESETS = [3, 5, 7, 10, 15, 20]  # см
SAMPLE_TEXT = "ПРИВЕТ\nМИР"


def build_qss(t: dict) -> str:
    """Стиль-лист по цветам темы."""
    return f"""
    QMainWindow, QWidget {{ background: {t['bg']}; color: {t['fg']}; }}
    QFrame#leftPanel {{ background: {t['panel']}; border: 1px solid {t['border']}; border-radius: 10px; }}
    QLabel {{ color: {t['fg']}; background: transparent; }}
    QLabel#title {{ font-size: 15px; font-weight: bold; }}
    QLabel#subtitle {{ color: {t['muted']}; font-size: 11px; }}
    QLabel#fieldLabel {{ color: {t['fg']}; font-size: 12px; }}
    QLabel#muted {{ color: {t['muted']}; font-size: 11px; }}
    QLabel#dimLabel {{ color: {t['muted']}; font-size: 12px; }}
    QLabel#preview {{ background: {t['canvas_bg']}; border: 1px solid {t['border']}; border-radius: 10px; }}
    QLabel#sample {{ color: {t['muted']}; font-size: 16px; }}
    QTextEdit {{ background: {t['panel']}; color: {t['fg']}; border: 1px solid {t['border']};
                 border-radius: 6px; padding: 6px; font-size: 14px;
                 selection-background-color: {t['accent']}; }}
    QComboBox, QDoubleSpinBox {{ background: {t['chip']}; color: {t['fg']};
                 border: 1px solid {t['border']}; border-radius: 6px; padding: 5px; }}
    QComboBox:focus, QDoubleSpinBox:focus {{ border: 1px solid {t['accent']}; }}
    QComboBox::drop-down {{ border: none; }}
    QPushButton {{ background: {t['chip']}; color: {t['fg']}; border: none;
                   border-radius: 6px; padding: 8px 12px; }}
    QPushButton:hover {{ background: {t['border']}; }}
    QPushButton#exportBtn {{ background: {t['accent']}; color: {t['accent_fg']};
                   font-weight: bold; font-size: 14px; padding: 13px; border-radius: 8px; }}
    QPushButton#exportBtn:hover {{ background: {t['accent']}; }}
    QPushButton#exportBtn:disabled {{ background: {t['chip']}; color: {t['muted']}; }}
    QPushButton#chip {{ padding: 5px 9px; font-size: 12px; }}
    QRadioButton, QCheckBox {{ color: {t['fg']}; background: transparent; }}
    QStatusBar {{ background: {t['status_bg']}; color: {t['muted']}; }}
    """


# ---------------------------------------------------------------------------
# Поиск шрифтов с кириллицей
# ---------------------------------------------------------------------------
def _font_family_name(path: str) -> str:
    try:
        from fontTools.ttLib import TTFont
        f = TTFont(path, fontNumber=0, lazy=True)
        name = f["name"]
        for nid in (16, 1):
            rec = name.getName(nid, 3, 1, 0x409)
            if rec:
                f.close()
                return rec.toUnicode()
        f.close()
    except Exception:
        pass
    return os.path.splitext(os.path.basename(path))[0]


def _font_roots() -> list[str]:
    """Каталоги шрифтов в зависимости от ОС (Linux + Windows)."""
    if sys.platform.startswith("win"):
        roots = [r"C:\Windows\Fonts"]
        local = os.environ.get("LOCALAPPDATA")
        if local:
            roots.append(os.path.join(local, "Microsoft", "Windows", "Fonts"))
        return roots
    return [
        "/usr/share/fonts",
        os.path.expanduser("~/.fonts"),
        os.path.expanduser("~/.local/share/fonts"),
        "/usr/local/share/fonts",
    ]


def scan_cyrillic_fonts() -> list[tuple[str, str]]:
    roots = _font_roots()
    paths = []
    for r in roots:
        if os.path.isdir(r):
            paths += glob.glob(os.path.join(r, "**/*.ttf"), recursive=True)
            paths += glob.glob(os.path.join(r, "**/*.otf"), recursive=True)
    paths = sorted(set(paths))

    from fontTools.ttLib import TTFont
    result = []
    for p in paths:
        try:
            f = TTFont(p, fontNumber=0, lazy=True)
            cm = f.getBestCmap()
            ok = cm and 0x0410 in cm  # 'А'
            fam = _font_family_name(p) if ok else None
            f.close()
            if ok and fam:
                result.append((fam, p))
        except Exception:
            continue
    seen = {}
    for fam, p in result:
        if fam not in seen:
            seen[fam] = p
    return sorted(seen.items(), key=lambda kv: kv[0].lower())


# ---------------------------------------------------------------------------
# Предпросмотр (Pillow) — рендер в PIL Image + метаданные размеров
# ---------------------------------------------------------------------------
def render_preview(text: str, font_path: str, height_cm: float, thickness_mm: float,
                   tracking: float, line_height: float, align: str,
                   canvas_w: int, canvas_h: int, theme: dict):
    meta = {"width_mm": 0.0, "height_mm": 0.0, "lines": 0}
    if not text.strip():
        img = Image.new("RGB", (max(canvas_w, 10), max(canvas_h, 10)), theme["canvas_bg"])
        return img, meta

    base_px = 200
    try:
        font = ImageFont.truetype(font_path, base_px)
    except Exception:
        font = ImageFont.load_default()

    lines = text.split("\n")
    meta["lines"] = len(lines)

    tmp = Image.new("RGBA", (10, 10))
    td = ImageDraw.Draw(tmp)
    line_metrics = []
    max_w = 0
    track_px = tracking * base_px
    for ln in lines:
        if not ln.strip():
            line_metrics.append((0, 0, base_px * line_height))
            continue
        w = 0
        for ch in ln:
            bb = td.textbbox((0, 0), ch, font=font)
            w += (bb[2] - bb[0]) + track_px
        w = max(w - track_px, 0)
        bb = td.textbbox((0, 0), ln, font=font)
        h = bb[3] - bb[1]
        max_w = max(max_w, w)
        line_metrics.append((w, h, base_px * line_height))

    total_h = sum(m[2] for m in line_metrics)
    if max_w <= 0 or total_h <= 0:
        img = Image.new("RGB", (max(canvas_w, 10), max(canvas_h, 10)), theme["canvas_bg"])
        return img, meta

    ref_h_px = 0
    for ln, (w, h, lh) in zip(lines, line_metrics):
        if ln.strip():
            bb = td.textbbox((0, 0), ln, font=font)
            ref_h_px = bb[3] - bb[1]
            break
    if ref_h_px <= 0:
        ref_h_px = base_px
    mm_per_px = (height_cm * 10.0) / ref_h_px
    meta["width_mm"] = max_w * mm_per_px
    meta["height_mm"] = total_h * mm_per_px

    pad = 60
    rw = int(max_w) + pad * 2
    rh = int(total_h) + pad * 2
    img = Image.new("RGBA", (rw, rh), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    depth_px = max(1, int(thickness_mm * 3))
    y = pad
    fg_hex = theme["fg"]
    rgb = tuple(int(fg_hex[i:i + 2], 16) for i in (1, 3, 5))
    for ln, (w, h, lh) in zip(lines, line_metrics):
        if not ln.strip():
            y += lh
            continue
        if align == "center":
            x = pad + (max_w - w) / 2
        elif align == "right":
            x = pad + (max_w - w)
        else:
            x = pad
        for k in range(depth_px, 0, -1):
            d.text((x + k * 0.6, y - h / 2 + k * 0.6), ln, font=font, fill=(0, 0, 0, 60))
        d.text((x, y - h / 2), ln, font=font, fill=rgb + (255,))
        y += lh

    scale = min((canvas_w - 40) / rw, (canvas_h - 80) / rh, 1.0)
    nw, nh = int(rw * scale), int(rh * scale)
    img = img.resize((max(nw, 1), max(nh, 1)), Image.LANCZOS)

    bg = Image.new("RGB", (canvas_w, canvas_h), theme["canvas_bg"])
    ox = (canvas_w - nw) // 2
    oy = (canvas_h - nh) // 2 - 20
    bg.paste(img, (ox, oy), img)

    bd = ImageDraw.Draw(bg)
    ruler_mm = 100
    ruler_px = ruler_mm / mm_per_px * scale
    if 40 < ruler_px < canvas_w - 40:
        rx = (canvas_w - ruler_px) / 2
        ry = canvas_h - 36
        muted_hex = theme["muted"]
        mrgb = tuple(int(muted_hex[i:i + 2], 16) for i in (1, 3, 5))
        bd.line([(rx, ry), (rx + ruler_px, ry)], fill=mrgb, width=2)
        bd.line([(rx, ry - 5), (rx, ry + 5)], fill=mrgb, width=2)
        bd.line([(rx + ruler_px, ry - 5), (rx + ruler_px, ry + 5)], fill=mrgb, width=2)
        try:
            rfont = ImageFont.truetype(font_path, 16)
        except Exception:
            rfont = ImageFont.load_default()
        bd.text((rx + ruler_px / 2 - 20, ry - 24), "10 см", font=rfont, fill=mrgb)

    return bg, meta


def pil_to_pixmap(img: Image.Image) -> QPixmap:
    """PIL Image (RGB/RGBA) -> QPixmap."""
    if img.mode != "RGBA":
        img = img.convert("RGBA")
    data = img.tobytes("raw", "RGBA")
    qimg = QImage(data, img.width, img.height, img.width * 4, QImage.Format.Format_RGBA8888)
    return QPixmap.fromImage(qimg.copy())


# ---------------------------------------------------------------------------
# Фоновые потоки
# ---------------------------------------------------------------------------
class ScanThread(QThread):
    done = Signal(list)

    def run(self):
        self.done.emit(scan_cyrillic_fonts())


class ExportThread(QThread):
    done = Signal(dict)
    failed = Signal(str)

    def __init__(self, params: dict, parent=None):
        super().__init__(parent)
        self.params = params

    def run(self):
        try:
            self.done.emit(text_to_stl(**self.params))
        except Exception as e:
            self.failed.emit(str(e))


# ---------------------------------------------------------------------------
# Главное окно
# ---------------------------------------------------------------------------
class TextPrintApp(QMainWindow):
    def __init__(self):
        super().__init__()
        self.theme_name = "light"
        self.t = THEMES[self.theme_name]
        self.fonts: list[tuple[str, str]] = []
        self.font_index: dict[str, str] = {}
        self._preview_timer = QTimer(self)
        self._preview_timer.setSingleShot(True)
        self._preview_timer.setInterval(150)
        self._preview_timer.timeout.connect(self.update_preview)
        self._export_thread = None
        self._pending_font = None

        self.setWindowTitle("Текстовый принт → STL")
        self.resize(1120, 720)
        self.setMinimumSize(900, 600)

        self._build_ui()
        self._apply_theme()
        self._load_session()
        self._bind_shortcuts()

        # скан шрифтов в фоне
        self._scan_thread = ScanThread(self)
        self._scan_thread.done.connect(self._on_fonts_scanned)
        self._scan_thread.start()

        QTimer.singleShot(0, self.update_preview)

    # -- UI --
    def _label(self, text, obj_name):
        lb = QLabel(text)
        lb.setObjectName(obj_name)
        return lb

    def _build_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        outer = QHBoxLayout(central)
        outer.setContentsMargins(12, 12, 12, 12)
        outer.setSpacing(12)

        # левая панель
        self.left_panel = QFrame()
        self.left_panel.setObjectName("leftPanel")
        self.left_panel.setFixedWidth(340)
        outer.addWidget(self.left_panel)
        lp = QVBoxLayout(self.left_panel)
        lp.setContentsMargins(16, 16, 16, 16)
        lp.setSpacing(8)

        title = QLabel("Текстовый принт для футболки")
        title.setObjectName("title")
        lp.addWidget(title)
        sub = QLabel("кириллица · STL · точные размеры")
        sub.setObjectName("subtitle")
        lp.addWidget(sub)
        lp.addSpacing(6)

        # текст
        lp.addWidget(self._label("Текст", "fieldLabel"))
        self.txt = QTextEdit()
        self.txt.setPlaceholderText("Введите текст… (Enter — новая строка)")
        self.txt.setFixedHeight(90)
        self.txt.textChanged.connect(self._schedule_preview)
        lp.addWidget(self.txt)

        row = QHBoxLayout()
        self.btn_sample = QPushButton("Пример")
        self.btn_sample.setObjectName("chip")
        self.btn_sample.clicked.connect(self._insert_sample)
        self.btn_clear = QPushButton("Очистить")
        self.btn_clear.setObjectName("chip")
        self.btn_clear.clicked.connect(self._clear_text)
        row.addWidget(self.btn_sample)
        row.addWidget(self.btn_clear)
        row.addStretch()
        lp.addLayout(row)
        lp.addSpacing(4)

        # шрифт
        lp.addWidget(self._label("Шрифт", "fieldLabel"))
        self.font_cb = QComboBox()
        self.font_cb.currentIndexChanged.connect(self._schedule_preview)
        lp.addWidget(self.font_cb)
        self.font_sample = QLabel("Аа Бб Вв")
        self.font_sample.setObjectName("sample")
        lp.addWidget(self.font_sample)
        lp.addSpacing(4)

        # высота
        lp.addWidget(self._label("Высота буквы", "fieldLabel"))
        hrow = QHBoxLayout()
        self.height_sp = QDoubleSpinBox()
        self.height_sp.setRange(1.0, 30.0)
        self.height_sp.setSingleStep(0.5)
        self.height_sp.setDecimals(1)
        self.height_sp.setSuffix(" см")
        self.height_sp.setValue(5.5)
        self.height_sp.valueChanged.connect(self._schedule_preview)
        hrow.addWidget(self.height_sp)
        hrow.addStretch()
        lp.addLayout(hrow)
        prow = QHBoxLayout()
        prow.setSpacing(4)
        for h in HEIGHT_PRESETS:
            b = QPushButton(str(h))
            b.setObjectName("chip")
            b.setFixedWidth(38)
            b.clicked.connect(lambda _=False, v=h: self._set_height(v))
            prow.addWidget(b)
        prow.addStretch()
        lp.addLayout(prow)
        lp.addSpacing(4)

        # толщина
        lp.addWidget(self._label("Толщина (глубина выдавливания)", "fieldLabel"))
        trow = QHBoxLayout()
        self.thick_sp = QDoubleSpinBox()
        self.thick_sp.setRange(0.1, 15.0)
        self.thick_sp.setSingleStep(0.1)
        self.thick_sp.setDecimals(2)
        self.thick_sp.setSuffix(" мм")
        self.thick_sp.setValue(0.2)
        self.thick_sp.valueChanged.connect(self._schedule_preview)
        trow.addWidget(self.thick_sp)
        trow.addStretch()
        lp.addLayout(trow)
        lp.addSpacing(4)

        # доп. настройки (сворачиваемые)
        self.adv_button = QPushButton("Дополнительно ▸")
        self.adv_button.setObjectName("chip")
        self.adv_button.setCheckable(True)
        self.adv_button.toggled.connect(self._toggle_advanced)
        lp.addWidget(self.adv_button)

        self.adv_frame = QFrame()
        self.adv_frame.setObjectName("advFrame")
        self.adv_frame.setVisible(False)
        av = QVBoxLayout(self.adv_frame)
        av.setContentsMargins(0, 4, 0, 4)
        av.setSpacing(6)

        av.addWidget(self._label("Межбуквенный интервал (доли em)", "muted"))
        self.track_sp = QDoubleSpinBox()
        self.track_sp.setRange(-0.2, 0.5)
        self.track_sp.setSingleStep(0.01)
        self.track_sp.setDecimals(2)
        self.track_sp.valueChanged.connect(self._schedule_preview)
        av.addWidget(self.track_sp)

        av.addWidget(self._label("Межстрочный интервал", "muted"))
        self.lineh_sp = QDoubleSpinBox()
        self.lineh_sp.setRange(1.0, 2.5)
        self.lineh_sp.setSingleStep(0.05)
        self.lineh_sp.setDecimals(2)
        self.lineh_sp.setValue(1.35)
        self.lineh_sp.valueChanged.connect(self._schedule_preview)
        av.addWidget(self.lineh_sp)

        av.addWidget(self._label("Высота буквы считается по", "muted"))
        mrow = QHBoxLayout()
        self.rb_bbox = QRadioButton("весь текст")
        self.rb_cap = QRadioButton("заглавные")
        self.rb_bbox.setChecked(True)
        grp = QButtonGroup(self)
        grp.addButton(self.rb_bbox)
        grp.addButton(self.rb_cap)
        self.rb_bbox.toggled.connect(self._schedule_preview)
        self.rb_cap.toggled.connect(self._schedule_preview)
        mrow.addWidget(self.rb_bbox)
        mrow.addWidget(self.rb_cap)
        mrow.addStretch()
        av.addLayout(mrow)

        self.center_cb = QCheckBox("Центрировать текст")
        self.center_cb.setChecked(True)
        self.center_cb.toggled.connect(self._schedule_preview)
        av.addWidget(self.center_cb)
        lp.addWidget(self.adv_frame)

        # тема
        self.btn_theme = QPushButton("🌙 Тёмная тема")
        self.btn_theme.setObjectName("chip")
        self.btn_theme.clicked.connect(self._toggle_theme)
        lp.addWidget(self.btn_theme)

        lp.addStretch()

        # экспорт (внизу)
        self.export_btn = QPushButton("⬇  Экспорт в STL")
        self.export_btn.setObjectName("exportBtn")
        self.export_btn.clicked.connect(self._export)
        lp.addWidget(self.export_btn)
        self.status_label = QLabel("Готов к работе")
        self.status_label.setObjectName("muted")
        lp.addWidget(self.status_label)

        # правая область — предпросмотр
        right = QVBoxLayout()
        right.setSpacing(6)
        self.preview = QLabel()
        self.preview.setObjectName("preview")
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        right.addWidget(self.preview, 1)

        dimbar = QHBoxLayout()
        self.dim_label = QLabel("")
        self.dim_label.setObjectName("dimLabel")
        dimbar.addWidget(self.dim_label)
        dimbar.addStretch()
        self.hint_label = QLabel("Ctrl+E — экспорт")
        self.hint_label.setObjectName("muted")
        dimbar.addWidget(self.hint_label)
        right.addLayout(dimbar)

        outer.addLayout(right, 1)

        # статус-бар
        self.statusbar = QStatusBar()
        self.setStatusBar(self.statusbar)
        self.statusbar.showMessage("Готов к работе")

    # -- тема --
    def _apply_theme(self):
        self.t = THEMES[self.theme_name]
        self.setStyleSheet(build_qss(self.t))
        self.btn_theme.setText("☀ Светлая тема" if self.theme_name == "dark" else "🌙 Тёмная тема")

    def _toggle_theme(self):
        self.theme_name = "dark" if self.theme_name == "light" else "light"
        self._apply_theme()
        self.update_preview()

    # -- шрифты --
    def _on_fonts_scanned(self, fonts):
        self.fonts = fonts
        self.font_index = {fam: p for fam, p in fonts}
        names = [fam for fam, _ in fonts]
        self.font_cb.blockSignals(True)
        self.font_cb.clear()
        self.font_cb.addItems(names)
        target = None
        if self._pending_font and self._pending_font in names:
            target = self._pending_font
        else:
            for n in names:
                if "dejavu" in n.lower() and "bold" in n.lower():
                    target = n
                    break
        if target is None and names:
            target = names[0]
        if target:
            self.font_cb.setCurrentText(target)
        self.font_cb.blockSignals(False)
        self.statusbar.showMessage(f"Шрифтов с кириллицей: {len(names)}")
        self.update_preview()

    def _current_font_path(self) -> str:
        fam = self.font_cb.currentText()
        p = self.font_index.get(fam)
        if p:
            return p
        try:
            return find_cyrillic_font()
        except Exception:
            return ""

    # -- предпросмотр --
    def _schedule_preview(self):
        self._preview_timer.start()

    def update_preview(self):
        w = max(self.preview.width(), 200)
        h = max(self.preview.height(), 150)
        text = self.txt.toPlainText()
        img, meta = render_preview(
            text, self._current_font_path(),
            self.height_sp.value(), self.thick_sp.value(),
            self.track_sp.value(), self.lineh_sp.value(), "center",
            w, h, self.t)
        self.preview.setPixmap(pil_to_pixmap(img))
        if meta["width_mm"] > 0:
            self.dim_label.setText(
                f"Размер принта: {meta['width_mm'] / 10:.1f} × {meta['height_mm'] / 10:.1f} см"
                f"  ·  толщина {self.thick_sp.value():.2f} мм")
        else:
            self.dim_label.setText("Введите текст для предпросмотра")
        has_text = bool(text.strip())
        self.export_btn.setEnabled(has_text and self._export_thread is None)
        if meta["width_mm"] > 300:
            self.statusbar.showMessage(
                f"⚠ Ширина {meta['width_mm'] / 10:.0f} см — возможно, не влезет на футболку")

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._schedule_preview()

    def closeEvent(self, event):
        # корректно останавливаем фоновые потоки, чтобы не ронять Qt при закрытии
        self._save_session()
        for th in (getattr(self, "_scan_thread", None), getattr(self, "_export_thread", None)):
            if th is not None and th.isRunning():
                th.wait(3000)
        event.accept()

    # -- действия --
    def _insert_sample(self):
        self.txt.setPlainText(SAMPLE_TEXT)

    def _clear_text(self):
        self.txt.clear()

    def _set_height(self, v):
        self.height_sp.setValue(v)

    def _toggle_advanced(self, checked):
        self.adv_frame.setVisible(checked)
        self.adv_button.setText("Дополнительно ▾" if checked else "Дополнительно ▸")

    def _bind_shortcuts(self):
        sc = QShortcut(QKeySequence("Ctrl+E"), self)
        sc.activated.connect(self._export)

    def _export(self):
        if self._export_thread is not None:
            return
        text = self.txt.toPlainText()
        if not text.strip():
            QMessageBox.warning(self, "Пустой текст", "Введите текст для экспорта.")
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Сохранить STL", "print.stl", "STL файлы (*.stl);;Все файлы (*)")
        if not path:
            return
        if not path.lower().endswith(".stl"):
            path += ".stl"
        self._export_thread = ExportThread(dict(
            text=text,
            height_cm=self.height_sp.value(),
            thickness_mm=self.thick_sp.value(),
            font_path=self._current_font_path() or None,
            tracking=self.track_sp.value(),
            line_height=self.lineh_sp.value(),
            height_mode="cap" if self.rb_cap.isChecked() else "bbox",
            center=self.center_cb.isChecked(),
            out_path=path,
        ), self)
        self._export_thread.done.connect(self._export_done)
        self._export_thread.failed.connect(self._export_failed)
        self.export_btn.setEnabled(False)
        self.export_btn.setText("Экспорт…")
        self.statusbar.showMessage("Генерация STL…")
        self._export_thread.start()

    def _export_done(self, info):
        self._export_thread = None
        self.export_btn.setText("⬇  Экспорт в STL")
        self.export_btn.setEnabled(bool(self.txt.toPlainText().strip()))
        self.statusbar.showMessage(
            f"Сохранено: {os.path.basename(info['file'])} · "
            f"{info['size_mm'][0] / 10:.1f}×{info['size_mm'][1] / 10:.1f} см · "
            f"watertight={info['watertight']}")
        self._save_session()
        QMessageBox.information(
            self, "Готово",
            f"STL сохранён:\n{info['file']}\n\n"
            f"Размер: {info['size_mm'][0]:.1f} × {info['size_mm'][1]:.1f} × {info['size_mm'][2]:.1f} мм\n"
            f"Треугольников: {info['triangles']}\n"
            f"Watertight: {info['watertight']}")
        self.update_preview()

    def _export_failed(self, err):
        self._export_thread = None
        self.export_btn.setText("⬇  Экспорт в STL")
        self.export_btn.setEnabled(bool(self.txt.toPlainText().strip()))
        self.statusbar.showMessage("Ошибка экспорта")
        QMessageBox.critical(self, "Ошибка экспорта", err)

    # -- сессия --
    def _save_session(self):
        try:
            data = {
                "text": self.txt.toPlainText(),
                "font": self.font_cb.currentText(),
                "height_cm": self.height_sp.value(),
                "thickness_mm": self.thick_sp.value(),
                "tracking": self.track_sp.value(),
                "line_height": self.lineh_sp.value(),
                "height_mode": "cap" if self.rb_cap.isChecked() else "bbox",
                "center": self.center_cb.isChecked(),
                "theme": self.theme_name,
            }
            with open(SESSION_FILE, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
        except Exception:
            pass

    def _load_session(self):
        try:
            with open(SESSION_FILE, encoding="utf-8") as f:
                data = json.load(f)
        except Exception:
            return
        if data.get("text"):
            self.txt.setPlainText(data["text"])
        if data.get("height_cm"):
            self.height_sp.setValue(data["height_cm"])
        if data.get("thickness_mm"):
            self.thick_sp.setValue(data["thickness_mm"])
        if data.get("tracking") is not None:
            self.track_sp.setValue(data["tracking"])
        if data.get("line_height"):
            self.lineh_sp.setValue(data["line_height"])
        if data.get("height_mode") == "cap":
            self.rb_cap.setChecked(True)
        if "center" in data:
            self.center_cb.setChecked(data["center"])
        if data.get("theme") in THEMES:
            self.theme_name = data["theme"]
        self._pending_font = data.get("font")
        self._apply_theme()


# ---------------------------------------------------------------------------
def main():
    import sys
    app = QApplication(sys.argv)
    app.setApplicationName("Текстовый принт → STL")
    win = TextPrintApp()
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()