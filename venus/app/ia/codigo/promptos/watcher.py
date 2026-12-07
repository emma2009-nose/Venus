"""Vigilancia ligera de prompts (mtime) para hot reload."""
from __future__ import annotations

import threading
import time
from pathlib import Path

from . import catalogo


def _Foto(Raiz):
    Datos = {}
    try:
        for Ruta in Path(Raiz).rglob("*.txt"):
            try:
                Datos[str(Ruta)] = Ruta.stat().st_mtime
            except OSError:
                pass
        for Ruta in Path(Raiz).glob("*.json"):
            try:
                Datos[str(Ruta)] = Ruta.stat().st_mtime
            except OSError:
                pass
    except OSError:
        pass
    return Datos


class Vigilante:
    """Compara mtimes cada N segundos y avisa del cambio."""

    def __init__(self, AlCambio=None, Intervalo=1.5):
        self.AlCambio = AlCambio
        self.Intervalo = Intervalo
        self._Parar = threading.Event()
        self._Hilo = None
        self._Foto = _Foto(catalogo.RUTA)

    def Iniciar(self):
        if self._Hilo is not None:
            return
        self._Hilo = threading.Thread(target=self._Bucle, daemon=True)
        self._Hilo.start()

    def Parar(self):
        self._Parar.set()

    def _Bucle(self):
        while not self._Parar.wait(self.Intervalo):
            Foto = _Foto(catalogo.RUTA)
            if Foto != self._Foto:
                self._Foto = Foto
                catalogo.Cargar()
                if callable(self.AlCambio):
                    try:
                        self.AlCambio()
                    except Exception:
                        pass
