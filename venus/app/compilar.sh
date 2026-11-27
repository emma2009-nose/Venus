#!/usr/bin/env bash
# Compila Venus en Linux como un unico ejecutable: dist/Venus
#
# Uso:
#   ./compilar.sh
#
# Variables:
#   PYTHON=/ruta/a/python3   (por defecto python3)
#   VENUS_CONSOLA=1          (deja la consola visible para depurar)
set -euo pipefail
cd "$(dirname "$0")"

PYTHON="${PYTHON:-python3}"
VENV=".venv-compilar"

if [ ! -x "$VENV/bin/python" ]; then
    echo "== Creando entorno de compilacion en $VENV =="
    "$PYTHON" -m venv "$VENV"
fi

echo "== Instalando dependencias y PyInstaller =="
"$VENV/bin/python" -m pip install --upgrade pip
"$VENV/bin/python" -m pip install -r requirements.txt pyinstaller

echo "== Compilando =="
"$VENV/bin/python" -m PyInstaller --noconfirm --clean venus.spec

echo
echo "Listo: $(pwd)/dist/Venus"
