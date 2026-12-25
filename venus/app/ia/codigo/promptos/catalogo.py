"""Catálogo de prompts: resuelve rutas y variantes del árbol ia/prompts."""
from __future__ import annotations

import json
import logging
import os
from pathlib import Path

RUTA = Path(__file__).resolve().parents[2] / "prompts"
_CACHE = {"mtime": None, "datos": None}

_DEFECTO = {"version": 0, "modos": {}, "global": {}, "prioridades": {}}


def RutaOverrides():
    """Carpeta de overrides oficiales declarados del usuario."""
    Entorno = os.environ.get("VENUS_DIR_OVERRIDES")
    if Entorno:
        return Path(Entorno)
    try:
        from venus import config
        Base = Path(config.DirDatos) / "prompts" / "overrides"
    except Exception:
        Base = Path.home() / ".venus" / "prompts" / "overrides"
    return Base


def RutaOverride(Base, Variante=None):
    """Ruta que tendría un override para Base (aunque aún no exista)."""
    if not Base:
        return None
    Nombre = f"{Base}.{Variante}.txt" if Variante else f"{Base}.txt"
    return RutaOverrides() / Nombre


def _RutaOverrideExistente(Base, Variante=None):
    if not Base:
        return None
    for Nombre in (
            f"{Base}.{Variante}.txt" if Variante else f"{Base}.txt",
            f"{Base}.txt"):
        Ruta = RutaOverrides() / Nombre
        if Ruta.is_file():
            return Ruta
        if Nombre == f"{Base}.txt":
            break
    return None


def ListarOverrides():
    """Lista las rutas relativas de los overrides activos."""
    Base = RutaOverrides()
    try:
        return sorted(
            str(Ruta.relative_to(Base)).replace(os.sep, "/")
            for Ruta in Base.rglob("*.txt") if Ruta.is_file())
    except OSError:
        return []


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


def LeerConOrigen(Base, Variante=None):
    """(texto, origen, es_override) resolviendo primero el override declarado."""
    Override = _RutaOverrideExistente(Base, Variante)
    if Override is not None:
        try:
            Texto = Override.read_text(encoding="utf-8").strip()
        except OSError:
            Texto = ""
        if Texto:
            try:
                Origen = "overrides/" + str(
                    Override.relative_to(RutaOverrides())).replace(os.sep, "/")
            except ValueError:
                Origen = str(Override)
            return Texto, Origen, True
    Ruta = RutaDe(Base, Variante)
    if Ruta is None:
        return "", "", False
    try:
        Texto = Ruta.read_text(encoding="utf-8").strip()
    except OSError:
        return "", "", False
    try:
        Origen = str(Ruta.relative_to(RUTA)).replace(os.sep, "/")
    except ValueError:
        Origen = str(Ruta)
    return Texto, Origen, False


def LeerOficial(Base, Variante=None):
    """Lee el archivo oficial ignorando overrides (para defaults y tests)."""
    Ruta = RutaDe(Base, Variante)
    if Ruta is None:
        return ""
    try:
        return Ruta.read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def GuardarOverride(Base, Texto, Variante=None):
    """Guarda un override activo. Devuelve la ruta escrita."""
    Ruta = RutaOverride(Base, Variante)
    Ruta.parent.mkdir(parents=True, exist_ok=True)
    Ruta.write_text((Texto or "").strip() + "\n", encoding="utf-8")
    return Ruta


def BorrarOverride(Base, Variante=None):
    """Borra el override exacto (variante si se indica, o el plano)."""
    Ruta = RutaOverride(Base, Variante)
    try:
        Ruta.unlink(missing_ok=True)
    except OSError:
        return False
    return True


def Leer(Base, Variante=None):
    return LeerConOrigen(Base, Variante)[0]


def Variantes(Base):
    """Variantes disponibles de un prompt (corta, completa, extensa)."""
    Salida = []
    for Variante in ("corta", "completa", "extensa"):
        if (RUTA / f"{Base}.{Variante}.txt").is_file():
            Salida.append(Variante)
    return Salida
