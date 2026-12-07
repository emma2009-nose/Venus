"""Catálogo de prompts: resuelve rutas y variantes del árbol ia/prompts."""
from __future__ import annotations

import json
import logging
from pathlib import Path

RUTA = Path(__file__).resolve().parents[2] / "prompts"
_CACHE = {"mtime": None, "datos": None}

_DEFECTO = {"version": 0, "modos": {}, "global": {}, "prioridades": {}}


def Cargar():
    """Catálogo con caché por mtime (hot reload implícito)."""
    Ruta = RUTA / "catalogo.json"
    try:
        Mtime = Ruta.stat().st_mtime
    except OSError:
        return _DEFECTO
    if _CACHE["datos"] is None or _CACHE["mtime"] != Mtime:
        try:
            with open(Ruta, "r", encoding="utf-8") as F:
                Datos = json.load(F)
            _CACHE["datos"] = Datos if isinstance(Datos, dict) else _DEFECTO
        except (OSError, ValueError):
            logging.exception("No se pudo leer el catálogo de prompts")
            _CACHE["datos"] = _DEFECTO
        _CACHE["mtime"] = Mtime
    return _CACHE["datos"]


def Modo(Nombre):
    Modos = Cargar().get("modos") or {}
    return Modos.get(Nombre) or Modos.get("profesor") or {}


def Global(Clave, Sub=None):
    Datos = Cargar().get("global") or {}
    if Sub:
        return (Datos.get(Sub) or {}).get(Clave, "")
    return Datos.get(Clave, "")


def RutaDe(Base, Variante=None):
    """Ruta del archivo de un prompt, probando la variante y el plano."""
    if not Base:
        return None
    if Variante:
        Ruta = RUTA / f"{Base}.{Variante}.txt"
        if Ruta.is_file():
            return Ruta
    Ruta = RUTA / f"{Base}.txt"
    return Ruta if Ruta.is_file() else None


def Leer(Base, Variante=None):
    Ruta = RutaDe(Base, Variante)
    if Ruta is None:
        return ""
    try:
        return Ruta.read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def Variantes(Base):
    """Variantes disponibles de un prompt (corta, completa, extensa)."""
    Salida = []
    for Variante in ("corta", "completa", "extensa"):
        if (RUTA / f"{Base}.{Variante}.txt").is_file():
            Salida.append(Variante)
    return Salida
