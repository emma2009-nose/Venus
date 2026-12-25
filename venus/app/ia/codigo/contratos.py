"""Contratos compartidos para los agentes de terminal/local.

El modo web no usa este módulo. Aquí vive una sola copia de las reglas
comunes para que AgenteTerminal y AgenteVenus local no se desincronicen.
"""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

from .promptos import catalogo


# Reglas compartidas por los agentes local y de terminal. Viven en el
# catálogo oficial para que no haya una copia en código y otra en prompts.
REGLAS_TERMINAL = catalogo.Leer("agentes/reglas_terminal")

CONTRATO_LOCAL = catalogo.Leer("agentes/contrato_local")


def _Escritorio():
    """Ruta real del escritorio, respetando xdg-user-dir."""
    try:
        Salida = subprocess.run(
            ["xdg-user-dir", "DESKTOP"], capture_output=True, text=True,
            timeout=2, check=False)
        Ruta = (Salida.stdout or "").strip()
        if Ruta and Path(Ruta).is_dir():
            return Ruta
    except Exception:
        pass
    for Nombre in ("Escritorio", "Desktop"):
        Ruta = Path.home() / Nombre
        if Ruta.is_dir():
            return str(Ruta)
    return str(Path.home())


def EntornoLocal():
    """Bloque de entorno para el agente local (nunca para web)."""
    return (
        "[ENTORNO LOCAL]\n"
        f"Sistema: {os.name}\n"
        f"Escritorio real: {_Escritorio()}\n"
        "No uses ~/Desktop salvo que el usuario lo pida explícitamente."
    )
