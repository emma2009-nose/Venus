"""Configuración de pytest para la app Venus.

Se ejecuta desde la raíz (`venus/app`). Añade esa raíz a ``sys.path`` para
que los tests puedan hacer ``import ia.codigo...`` sin instalar el paquete.
"""
import os
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

# Variables que cambian el nivel o el presupuesto: los tests no deben heredar
# la configuración de la máquina de quien los ejecuta.
_VARIABLES = ("VENUS_NIVEL", "VENUS_NIVEL_LOCAL", "VENUS_NIVEL_API")


@pytest.fixture(autouse=True)
def sin_entorno(monkeypatch):
    """Aísla cada test del entorno VENUS_* del usuario."""
    for Nombre in _VARIABLES:
        monkeypatch.delenv(Nombre, raising=False)
    for Nombre in list(os.environ):
        if Nombre.startswith("VENUS_TOPE_"):
            monkeypatch.delenv(Nombre, raising=False)
    yield
