#!/usr/bin/env python3
"""
text_to_stl.py — генерация 3D-текста (STL) из строки с поддержкой кириллицы.

Стек: fontTools (контуры глифов) + shapely (полигоны/дырки) + trimesh (экструзия, STL).
Все размеры в МИЛЛИМЕТРАХ (STL безразмерен, слайсеры считают в мм).
Высота буквы задаётся в см, толщина — в мм.

Установка зависимостей:
    pip install fonttools shapely trimesh numpy mapbox_earcut
    (опционально: pip install manifold3d — более robust триангуляция)

CLI:
    python text_to_stl.py "ПРИВЕТ МИР" --height-cm 5 --thickness-mm 2 -o privet.stl
    python text_to_stl.py "Ёжик\nёжик" --font /usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf

Библиотека:
    from text_to_stl import text_to_stl
    info = text_to_stl(text="Привет", height_cm=5, thickness_mm=2, out_path="out.stl")
"""
from __future__ import annotations

import argparse
import glob
import os
import sys
from dataclasses import dataclass

import numpy as np
from fontTools.ttLib import TTFont
from fontTools.pens.recordingPen import DecomposingRecordingPen
from shapely.geometry import Polygon
import trimesh

# ---------------------------------------------------------------------------
# Поиск шрифтов с кириллицей (Linux + Windows)
# ---------------------------------------------------------------------------
CYRILLIC_FONT_CANDIDATES = [
    # Linux
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
    "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
    "/usr/share/fonts/truetype/freefont/FreeSansBold.ttf",
    "/usr/share/fonts/truetype/freefont/FreeSans.ttf",
    # Windows (все перечисленные содержат кириллицу)
    r"C:\Windows\Fonts\arial.ttf",
    r"C:\Windows\Fonts\verdana.ttf",
    r"C:\Windows\Fonts\tahoma.ttf",
    r"C:\Windows\Fonts\trebucet.ttf",
    r"C:\Windows\Fonts\times.ttf",
    r"C:\Windows\Fonts\segoeui.ttf",
    r"C:\Windows\Fonts\segoeuib.ttf",
]


def _font_glob_patterns() -> list[str]:
    """Шаблоны поиска TTF/OTF на текущей ОС."""
    if sys.platform.startswith("win"):
        pats = ["C:/Windows/Fonts/*.ttf", "C:/Windows/Fonts/*.otf"]
        local = os.environ.get("LOCALAPPDATA")
        if local:
            pats.append(os.path.join(local, "Microsoft", "Windows", "Fonts", "*.ttf"))
        return pats
    return ["/usr/share/fonts/**/*.ttf", "/usr/share/fonts/**/*.otf"]


def find_cyrillic_font() -> str:
    """Путь к TTF с кириллицей; при неудаче — перебор системных шрифтов по cmap."""
    for p in CYRILLIC_FONT_CANDIDATES:
        if os.path.isfile(p):
            return p
    for pat in _font_glob_patterns():
        for p in glob.glob(pat, recursive=True):
            try:
                f = TTFont(p, fontNumber=0, lazy=True)
                cm = f.getBestCmap()
                f.close()
                if cm and 0x0410 in cm:  # 'А'
                    return p
            except Exception:
                continue
    raise FileNotFoundError("Не найден TTF-шрифт с кириллицей")


# ---------------------------------------------------------------------------
# Контур глифа -> список колец (font units)
# ---------------------------------------------------------------------------
def _quad(p0, c, p1, n):
    t = np.linspace(0.0, 1.0, n + 1)[1:, None]
    return (1 - t) ** 2 * np.asarray(p0) + 2 * (1 - t) * t * np.asarray(c) + t**2 * np.asarray(p1)


def _cubic(p0, c1, c2, p1, n):
    t = np.linspace(0.0, 1.0, n + 1)[1:, None]
    return ((1 - t) ** 3 * np.asarray(p0) + 3 * (1 - t) ** 2 * t * np.asarray(c1)
            + 3 * (1 - t) * t**2 * np.asarray(c2) + t**3 * np.asarray(p1))


def glyph_rings(font: TTFont, char: str, curve_steps: int = 12) -> list[np.ndarray]:
    """Замкнутые кольца (Nx2, font units) для символа. TrueType quad + CFF cubic."""
    cmap = font.getBestCmap()
    gname = cmap.get(ord(char))
    if gname is None:
        raise ValueError(f"Шрифт не содержит символ {char!r} (U+{ord(char):04X})")
    pen = DecomposingRecordingPen(font.getGlyphSet())
    font.getGlyphSet()[gname].draw(pen)

    rings: list[list] = []
    cur: list = []
    start = None
    last = None

    def flush():
        nonlocal cur
        if len(cur) >= 3:
            rings.append(np.array(cur, dtype=float))
        cur = []

    for op, args in pen.value:
        if op == "moveTo":
            flush()
            start = last = args[0]
            cur = [start]
        elif op == "lineTo":
            cur.append(args[0])
            last = args[0]
        elif op == "qCurveTo":
            # args: (off1, ..., offk, on_end); между соседними off-curve
            # есть неявные on-curve точки = середины.
            pts = list(args)
            on_end = pts[-1]
            offs = pts[:-1]
            prev = last
            if len(offs) == 1:
                cur.extend(_quad(prev, offs[0], on_end, curve_steps))
            else:
                mids = [((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
                        for a, b in zip(offs, offs[1:])]
                for i, c in enumerate(offs[:-1]):
                    cur.extend(_quad(prev, c, mids[i], curve_steps))
                    prev = mids[i]
                cur.extend(_quad(prev, offs[-1], on_end, curve_steps))
            last = on_end
        elif op == "curveTo":
            c1, c2, p1 = args
            cur.extend(_cubic(last, c1, c2, p1, curve_steps))
            last = p1
        elif op in ("closePath", "endPath"):
            if cur and start is not None:
                if np.linalg.norm(np.asarray(cur[-1]) - np.asarray(start)) > 1e-9:
                    cur.append(start)
            flush()
            start = last = None
    flush()
    return [r for r in rings if len(r) >= 3]


def text_rings(text: str, font: TTFont, curve_steps: int = 12,
               tracking: float = 0.0):
    """Кольца всей строки в font units, сдвинутые по X (advance + tracking)."""
    cmap = font.getBestCmap()
    gs = font.getGlyphSet()
    x = 0.0
    all_rings: list[np.ndarray] = []
    for ch in text:
        gname = cmap.get(ord(ch))
        if gname is None:
            raise ValueError(f"Шрифт не содержит символ {ch!r}")
        for r in glyph_rings(font, ch, curve_steps):
            all_rings.append(r + np.array([x, 0.0]))
        x += gs[gname].width + tracking
    return all_rings, x


# ---------------------------------------------------------------------------
# Кольца -> полигоны с дырками (чёт/нечетная вложенность)
# ---------------------------------------------------------------------------
def rings_to_polygons(rings: list[np.ndarray]) -> list[Polygon]:
    polys = [Polygon(r) for r in rings if len(r) >= 3]
    n = len(polys)
    if n == 0:
        return []
    # глубина вложенности = число колец, полностью покрывающих данное
    # (covers, а не representative_point: реп. точка внешнего кольца может
    #  случайно попасть в область внутреннего контрга — например, в Д)
    depth = [0] * n
    for i in range(n):
        for j in range(n):
            if i != j and polys[j].covers(polys[i]):
                depth[i] += 1
    outers = [i for i in range(n) if depth[i] % 2 == 0]
    holes = [i for i in range(n) if depth[i] % 2 == 1]
    result = []
    # для каждого hole — outer минимальной площади среди покрывающих (ближайший родитель)
    hole_parent: dict[int, int] = {}
    for h in holes:
        covering = [o2 for o2 in outers if polys[o2].covers(polys[h])]
        if covering:
            hole_parent[h] = min(covering, key=lambda o2: polys[o2].area)
    for o in outers:
        my_holes = [h for h, p in hole_parent.items() if p == o]
        result.append(Polygon(polys[o].exterior.coords,
                              [polys[h].exterior.coords for h in my_holes]))
    return [p for p in result if not p.is_empty and p.area > 0]


# ---------------------------------------------------------------------------
# Основная функция
# ---------------------------------------------------------------------------
@dataclass
class TextSTLParams:
    text: str
    height_cm: float              # высота текста (см)
    thickness_mm: float           # толщина экструзии (мм)
    font_path: str | None = None  # None -> автопоиск шрифта с кириллицей
    curve_steps: int = 12         # сегментов на кривую (гладкость дуг)
    tracking: float = 0.0         # доп. межбуквенный интервал, доли em
    line_height: float = 1.35     # межстрочный интервал, в высотах текста
    center: bool = True           # центрировать по X/Y вокруг начала координат
    height_mode: str = "bbox"     # "bbox" — высота всего текста; "cap" — высота заглавных
    out_path: str = "text.stl"


def _reference_height_fu(font: TTFont, text: str) -> float | None:
    """Высота заглавной буквы в font units (для height_mode='cap')."""
    upem = font["head"].unitsPerEm
    os2 = font["OS/2"]
    if getattr(os2, "sCapHeight", 0):
        return float(os2.sCapHeight)
    cmap = font.getBestCmap()
    gs = font.getGlyphSet()
    for ch in text:
        if ch.isupper() and ord(ch) in cmap:
            rings = glyph_rings(font, ch)
            if rings:
                arr = np.vstack(rings)
                return float(arr[:, 1].max() - arr[:, 1].min())
    if ord("A") in cmap:
        rings = glyph_rings(font, "A")
        if rings:
            arr = np.vstack(rings)
            return float(arr[:, 1].max() - arr[:, 1].min())
    return None


def text_to_stl(params: TextSTLParams | None = None, **kwargs):
    if params is None:
        params = TextSTLParams(**kwargs)
    for k, v in kwargs.items():
        setattr(params, k, v)

    font_path = params.font_path or find_cyrillic_font()
    font = TTFont(font_path, fontNumber=0, lazy=True)
    upem = font["head"].unitsPerEm
    height_mm = params.height_cm * 10.0

    lines = params.text.split("\n")
    tracking_fu = params.tracking * upem

    # pass 1: rings всех строк в font units + общий bbox по Y
    line_data = []
    min_y = np.inf
    max_y = -np.inf
    for line in lines:
        if not line.strip():
            line_data.append(([], 0.0))
            continue
        rings, w = text_rings(line, font, params.curve_steps, tracking_fu)
        if rings:
            arr = np.vstack(rings)
            min_y = min(min_y, float(arr[:, 1].min()))
            max_y = max(max_y, float(arr[:, 1].max()))
        line_data.append((rings, w))
    if not np.isfinite(min_y) or max_y <= min_y:
        raise ValueError("Текст пуст")

    if params.height_mode == "cap":
        ref_fu = _reference_height_fu(font, params.text)
        if not ref_fu:
            raise ValueError("Не удалось определить высоту заглавной буквы")
    else:
        ref_fu = max_y - min_y
    scale = height_mm / ref_fu          # мм на font unit
    line_h_fu = params.line_height * ref_fu

    # pass 2: полигоны в мм, строки сверху вниз
    meshes = []
    for li, (rings, w) in enumerate(line_data):
        if not rings:
            continue
        y_shift = -li * line_h_fu - min_y   # верх первой строки на y=0... нормализуем ниже
        polys = rings_to_polygons(rings)
        x_off = -w / 2.0 if params.center else 0.0
        for poly in polys:
            ext = np.asarray(poly.exterior.coords) * scale
            ext[:, 0] += x_off * scale
            ext[:, 1] = ext[:, 1] * 1.0 + y_shift * scale
            holes = []
            for h in poly.interiors:
                hc = np.asarray(h.coords) * scale
                hc[:, 0] += x_off * scale
                hc[:, 1] = hc[:, 1] + y_shift * scale
                holes.append(hc)
            mm_poly = Polygon(ext, holes)
            if not mm_poly.is_valid:
                mm_poly = mm_poly.buffer(0)
                if mm_poly.is_empty:
                    continue
            if mm_poly.geom_type == "MultiPolygon":
                sub = list(mm_poly.geoms)
            else:
                sub = [mm_poly]
            for s in sub:
                if s.is_empty or s.area <= 1e-9:
                    continue
                try:
                    meshes.append(trimesh.creation.extrude_polygon(s, params.thickness_mm))
                except Exception as e:
                    raise RuntimeError(f"Экструзия провалилась: {e}") from e

    if not meshes:
        raise ValueError("Не получено ни одного полигона")

    scene = trimesh.util.concatenate(meshes)

    if params.center:
        b = scene.bounds
        scene.apply_translation([-(b[0][0] + b[1][0]) / 2, -(b[0][1] + b[1][1]) / 2, 0])
    scene.apply_translation([0, 0, -scene.bounds[0][2]])  # низ на Z=0

    scene.export(params.out_path)
    info = {
        "file": params.out_path,
        "font": font_path,
        "triangles": int(len(scene.faces)),
        "size_mm": [round(float(v), 2) for v in scene.extents],
        "watertight": bool(scene.is_watertight),
        "volume_mm3": round(float(scene.volume), 1),
    }
    font.close()
    return info


def main():
    ap = argparse.ArgumentParser(description="Генерация STL-текста с кириллицей")
    ap.add_argument("text", help='Текст; перенос строка — "\\n"')
    ap.add_argument("--height-cm", type=float, default=5.0, help="Высота буквы, см")
    ap.add_argument("--thickness-mm", type=float, default=2.0, help="Толщина, мм")
    ap.add_argument("--font", default=None, help="Путь к .ttf (кириллица)")
    ap.add_argument("-o", "--out", default="text.stl")
    ap.add_argument("--tracking", type=float, default=0.0, help="Интервал, доли em")
    ap.add_argument("--line-height", type=float, default=1.35)
    ap.add_argument("--height-mode", choices=["bbox", "cap"], default="bbox",
                    help="bbox — высота всего текста; cap — высота заглавной буквы")
    ap.add_argument("--curve-steps", type=int, default=12)
    ap.add_argument("--no-center", action="store_true")
    args = ap.parse_args()

    info = text_to_stl(
        text=args.text.replace("\\n", "\n"),
        height_cm=args.height_cm,
        thickness_mm=args.thickness_mm,
        font_path=args.font,
        tracking=args.tracking,
        line_height=args.line_height,
        height_mode=args.height_mode,
        curve_steps=args.curve_steps,
        center=not args.no_center,
        out_path=args.out,
    )
    for k, v in info.items():
        print(f"{k}: {v}")


if __name__ == "__main__":
    main()