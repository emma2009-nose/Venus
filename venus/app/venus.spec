# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller: compila Venus en un solo ejecutable (Linux o Windows).

Uso:
    pyinstaller --noconfirm --clean venus.spec

Variables de entorno:
    VENUS_CONSOLA=1  -> deja la consola visible (util para depurar el .exe)
"""
import os
from pathlib import Path

RAIZ = Path(SPECPATH).resolve()

DATOS = [
    # Prompts que la app lee del paquete ia (prompt_especial, prompt_ingles,
    # terminal_guia y el catalogo de prompts).
    (str(RAIZ / "ia" / "prompts"), "ia/prompts"),
    # Helper del ScreenCast: en Linux se lanza con /usr/bin/python3 y debe
    # existir junto al modulo control.py tambien en el build.
    (str(RAIZ / "ia" / "codigo" / "captura_screencast.py"), "ia/codigo"),
    (str(RAIZ / "ia" / "codigo" / "captura_wayland.py"), "ia/codigo"),
]

ICONO = RAIZ / "venus.ico"
ICONO = str(ICONO) if ICONO.is_file() else None
CONSOLA = os.environ.get("VENUS_CONSOLA") == "1"

a = Analysis(
    ["Venus.py"],
    pathex=[str(RAIZ)],
    binaries=[],
    datas=DATOS,
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "pytest",
        "pyflakes",
        "py_spy",
        "IPython",
        "matplotlib",
        "numpy",
        "pandas",
        "scipy",
        "tkinter.test",
        "test",
    ],
    noarchive=False,
    optimize=0,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="Venus",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=CONSOLA,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=ICONO,
)
