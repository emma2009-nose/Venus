"""Migración de carpetas que versiones anteriores dejaban en la carpeta personal.

Antes, la terminal trabajaba en `~/Venus/trabajo`. Ahora la carpeta de
trabajo vive dentro de la carpeta de datos (`~/.venus`). La migración mueve lo
que exista, nunca borra ni sobrescribe nada: si el destino ya tiene ese nombre,
se deja como está.

`~/venus-navegadores` no se migra: es la carpeta visible que necesitan los
navegadores snap (no pueden escribir en carpetas ocultas del home).
"""
from __future__ import annotations

import logging
import shutil
from pathlib import Path

from .config import DirDatos


def MoverContenido(Origen, Destino):
    """Mueve los hijos de Origen a Destino sin pisar nada. True si movió algo."""
    Origen = Path(Origen)
    Destino = Path(Destino)
    if not Origen.is_dir() or Origen.is_symlink():
        return False
    try:
        Destino.mkdir(parents=True, exist_ok=True)
    except OSError:
        logging.exception("No se pudo crear la carpeta destino %s", Destino)
        return False
    Movido = False
    for Hijo in list(Origen.iterdir()):
        Objetivo = Destino / Hijo.name
        if Objetivo.exists():
            continue
        try:
            shutil.move(str(Hijo), str(Objetivo))
            Movido = True
        except (OSError, shutil.Error):
            logging.warning("No se pudo mover %s a %s", Hijo, Objetivo)
    try:
        Origen.rmdir()  # solo si quedó vacía
    except OSError:
        pass
    return Movido


def MigrarCarpetasAntiguas(Casa=None, Datos=None):
    """Migra `~/Venus/trabajo` a la carpeta de datos.

    Devuelve la lista de movimientos hechos (para el log y las pruebas).
    """
    Casa = Path(Casa) if Casa else Path.home()
    Datos = Path(Datos) if Datos else Path(DirDatos)
    Pares = [
        (Casa / "Venus" / "trabajo", Datos / "trabajo"),
    ]
    Cambios = []
    for Origen, Destino in Pares:
        if MoverContenido(Origen, Destino):
            Cambios.append(f"{Origen} -> {Destino}")
        # `~/Venus` solo existía para la carpeta de trabajo: si quedó vacía, se va.
        if Origen.parent.name == "Venus":
            try:
                Origen.parent.rmdir()
            except OSError:
                pass
    for Cambio in Cambios:
        logging.info("Carpeta migrada: %s", Cambio)
    return Cambios
