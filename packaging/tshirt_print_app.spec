# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec: портативный exe «Текстовый принт → STL» (onefile, windowed).

Сборка (из корня проекта):
    pyinstaller --noconfirm packaging/tshirt_print_app.spec
Результат:
    dist/TextPrintSTL.exe
"""
import os

from PyInstaller.utils.hooks import collect_submodules

ROOT = os.path.dirname(SPECPATH)  # корень проекта (spec лежит в packaging/)

hiddenimports = [
    # Динамические зависимости: грузятся рантаймом, анализатор их не видит
    "mapbox_earcut",
    "manifold3d",  # опционален: если не установлен — PyInstaller молча пропустит
    "shapely.geometry",
    "fontTools.ttLib",
    "fontTools.pens.recordingPen",
]
hiddenimports += collect_submodules("trimesh.exchange")
hiddenimports += collect_submodules("fontTools.pens")

icon_path = os.path.join(ROOT, "assets", "icon.ico")

a = Analysis(
    [os.path.join(ROOT, "tshirt_print_app.py")],
    pathex=[ROOT],
    binaries=[],
    datas=[],
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "tkinter",       # GUI теперь на Qt
        "matplotlib",
        "scipy",
        "pandas",
        "PyQt5",
        "PyQt6",
        "PySide2",
    ],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="TextPrintSTL",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=icon_path if os.path.isfile(icon_path) else None,
)