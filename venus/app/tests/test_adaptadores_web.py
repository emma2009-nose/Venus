"""Contrato mínimo de todos los adaptadores web (empaquetados y de usuario)."""
import json
import re
from pathlib import Path

import pytest

DIRS = [Path(__file__).resolve().parents[1] / "ia" / "codigo" / "web" / "adaptadores",
        Path.home() / ".venus" / "ias" / "web_adaptadores"]
RUTAS = sorted(P for D in DIRS if D.is_dir() for P in D.glob("*.json"))


@pytest.mark.parametrize("Ruta", RUTAS, ids=lambda P: f"{P.parent.name}/{P.name}")
def test_contrato_adaptador(Ruta):
    Datos = json.loads(Ruta.read_text(encoding="utf-8"))
    assert Datos.get("sitio")
    assert Datos.get("url_nueva", "").startswith("http")
    assert Datos.get("entrada", "").strip()
    assert Datos.get("respuesta", "").strip()
    Chats = Datos.get("chats") or {}
    if Chats.get("url_re"):
        re.compile(Chats["url_re"])
