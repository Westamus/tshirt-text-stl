#!/bin/bash
# Сборка AppImage «Текстовый принт → STL» (Linux x86_64).
#
# Использование:
#   packaging/build_appimage.sh [версия]   # по умолчанию — из git tag или "dev"
#
# Требования:
#   - Python с зависимостями: venv/bin/python (локально) или PYTHON_BIN=python3 (CI)
#   - mksquashfs (пакет squashfs-tools)
#   - сеть для скачивания appimagetool (кэшируется в build/)
#   - /dev/fuse для прямого запуска; иначе используется --appimage-extract-and-run
#
# Результат: dist/TextPrintSTL-v<версия>-x86_64.AppImage
set -euo pipefail

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(dirname "$DIR")"
cd "$ROOT"

NAME="TextPrintSTL"
VERSION="${1:-}"
if [ -z "$VERSION" ]; then
    VERSION="$(git describe --tags --abbrev=0 2>/dev/null | sed 's/^v//' || echo dev)"
fi
OUT="dist/${NAME}-v${VERSION}-x86_64.AppImage"

PY="${PYTHON_BIN:-}"
if [ -z "$PY" ]; then
    if [ -x "venv/bin/python" ]; then PY="venv/bin/python"; else PY="python3"; fi
fi
echo "[1/4] Python: $PY, версия: $VERSION"

# --- 1. PyInstaller-бинарь ---
if [ ! -f "dist/${NAME}" ]; then
    echo "[2/4] Сборка PyInstaller (dist/${NAME})..."
    "$PY" -m PyInstaller --noconfirm packaging/tshirt_print_app.spec
else
    echo "[2/4] dist/${NAME} уже есть — PyInstaller пропущен (удали файл для пересборки)"
fi

# --- 2. AppDir ---
echo "[3/4] Сборка AppDir..."
APPDIR="build/${NAME}.AppDir"
rm -rf "$APPDIR"
mkdir -p "$APPDIR/usr/bin"
cp "dist/${NAME}" "$APPDIR/usr/bin/"

# Иконка: PNG в корне AppDir (требование AppImage/dektop-file-utils)
if [ -f assets/icon512.png ]; then
    cp assets/icon512.png "$APPDIR/${NAME}.png"
elif [ -f assets/icon.png ]; then
    cp assets/icon.png "$APPDIR/${NAME}.png"
fi

cat > "$APPDIR/${NAME}.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Текстовый принт → STL
GenericName=Text to STL
Comment=Текстовые принты для 3D-печати: высота букв, выступ, кириллица
Exec=${NAME}
Icon=${NAME}
Categories=Graphics;3DGraphics;
Terminal=false
EOF

cat > "$APPDIR/AppRun" <<'APPEOF'
#!/bin/sh
DIR="$(dirname "$(readlink -f "$0")")"
exec "$DIR/usr/bin/TextPrintSTL" "$@"
APPEOF
chmod +x "$APPDIR/AppRun" "$APPDIR/usr/bin/${NAME}"

# --- 3. appimagetool ---
TOOL="build/appimagetool-x86_64.AppImage"
if [ ! -f "$TOOL" ]; then
    echo "[4/4] Скачиваю appimagetool (continuous)..."
    curl -sL -o "$TOOL" \
        "https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-x86_64.AppImage"
    chmod +x "$TOOL"
else
    echo "[4/4] appimagetool уже скачан (build/)"
fi

# --- 4. AppImage ---
TOOL_ARGS=""
if [ ! -e /dev/fuse ] || [ "${FORCE_EXTRACT:-0}" = "1" ]; then
    TOOL_ARGS="--appimage-extract-and-run"
fi
rm -f "$OUT"
ARCH=x86_64 "$TOOL" $TOOL_ARGS "$APPDIR" "$OUT"
echo "Готово: $OUT ($(du -h "$OUT" | cut -f1))"