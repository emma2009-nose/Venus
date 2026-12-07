"""Registro de procesos hijos de Venus para cerrarlos al salir.

Los subprocess que abren navegadores, terminales o el puente web quedan
vivos si la app se cierra a medias. Aquí se registran y se terminan en
grupo (start_new_session) para no dejar huérfanos.
"""
from __future__ import annotations

import atexit
import logging
import os
import signal
import subprocess
import threading

_Cerrojo = threading.Lock()
_Activos = {}


def Registrar(Proceso, Grupo=False):
    with _Cerrojo:
        _Activos[Proceso] = bool(Grupo)
    return Proceso


def Olvidar(Proceso):
    with _Cerrojo:
        _Activos.pop(Proceso, None)


def _Matar(Proceso, Grupo, Sig):
    if Proceso.poll() is not None:
        return
    try:
        if Grupo and os.name != "nt":
            os.killpg(os.getpgid(Proceso.pid), Sig)
        else:
            Proceso.terminate()
    except (ProcessLookupError, PermissionError, OSError):
        try:
            Proceso.kill()
        except OSError:
            pass


def Terminar(Proceso, Grupo=False, Espera=2):
    if Proceso.poll() is not None:
        return
    _Matar(Proceso, Grupo, signal.SIGTERM)
    try:
        Proceso.wait(timeout=Espera)
        return
    except subprocess.TimeoutExpired:
        pass
    _Matar(Proceso, Grupo, signal.SIGKILL)
    try:
        Proceso.wait(timeout=1)
    except subprocess.TimeoutExpired:
        logging.warning("procesos: no se pudo cerrar el PID %s", Proceso.pid)


def CerrarTodos():
    with _Cerrojo:
        Pendientes = list(_Activos.items())
        _Activos.clear()
    for Proceso, Grupo in Pendientes:
        try:
            Terminar(Proceso, Grupo)
        except Exception:
            logging.exception("procesos: fallo al cerrar el PID %s", Proceso.pid)


def Ejecutar(Comando, input=None, timeout=None, **Argumentos):
    """Como subprocess.run, pero registrado para cerrarse al salir."""
    for Clave in ("capture_output", "stdout", "stderr", "stdin", "text"):
        Argumentos.pop(Clave, None)
    Proceso = subprocess.Popen(
        Comando,
        stdin=subprocess.PIPE if input is not None else subprocess.DEVNULL,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        start_new_session=(os.name != "nt"),
        **Argumentos)
    Registrar(Proceso, Grupo=(os.name != "nt"))
    try:
        try:
            Salida, Error = Proceso.communicate(input, timeout=timeout)
        except subprocess.TimeoutExpired:
            Terminar(Proceso, Grupo=(os.name != "nt"))
            raise
    finally:
        Olvidar(Proceso)
    return subprocess.CompletedProcess(Comando, Proceso.returncode,
                                       Salida, Error)


atexit.register(CerrarTodos)
