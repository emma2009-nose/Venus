"""Registro de chats web con nombre.

Cada chat de una IA web se guarda con un nombre único por sitio y su URL.
La memoria del chat la mantiene el sitio; aquí solo se conserva a dónde ir.
"""
from __future__ import annotations

import json
import logging
from datetime import datetime
from pathlib import Path

RUTA = Path.home() / ".venus" / "web_chats.json"
LARGO_MAX = 60


class ErrorChats(RuntimeError):
    pass


def _Leer():
    try:
        with open(RUTA, "r", encoding="utf-8") as F:
            Datos = json.load(F)
    except (OSError, ValueError):
        return {"version": 1, "chats": []}
    if not isinstance(Datos, dict):
        return {"version": 1, "chats": []}
    Datos.setdefault("chats", [])
    return Datos


def _Escribir(Datos):
    RUTA.parent.mkdir(parents=True, exist_ok=True)
    Temporal = RUTA.with_suffix(".tmp")
    with open(Temporal, "w", encoding="utf-8") as F:
        json.dump(Datos, F, ensure_ascii=False, indent=2)
        F.write("\n")
    Temporal.replace(RUTA)


def _Clave(Nombre):
    return " ".join(str(Nombre or "").split()).strip()


def NombreValido(Nombre):
    Nombre = _Clave(Nombre)
    if not Nombre:
        raise ErrorChats("El chat necesita un nombre.")
    if len(Nombre) > LARGO_MAX:
        raise ErrorChats(f"El nombre no puede pasar de {LARGO_MAX} caracteres.")
    if Nombre in (".", ".."):
        raise ErrorChats("Nombre no válido.")
    return Nombre


def Listar(Sitio=None):
    Chats = _Leer().get("chats", [])
    if Sitio:
        Chats = [C for C in Chats if C.get("sitio") == Sitio]
    return sorted(Chats, key=lambda C: C.get("nombre", "").lower())


def Obtener(Nombre, Sitio=None):
    Nombre = _Clave(Nombre).lower()
    for Chat in _Leer().get("chats", []):
        if Chat.get("nombre", "").lower() != Nombre:
            continue
        if Sitio and Chat.get("sitio") != Sitio:
            continue
        return Chat
    return None


def Crear(Nombre, Sitio, Url=""):
    Nombre = NombreValido(Nombre)
    if Obtener(Nombre, Sitio):
        raise ErrorChats(f"Ya existe un chat «{Nombre}» en {Sitio}.")
    Datos = _Leer()
    Datos.setdefault("chats", []).append({
        "nombre": Nombre,
        "sitio": str(Sitio or ""),
        "url": str(Url or ""),
        "creado": datetime.now().isoformat(timespec="seconds"),
        "ultimo": "",
    })
    _Escribir(Datos)
    return Obtener(Nombre, Sitio)


def ActualizarUrl(Nombre, Url, Sitio=None):
    Nombre = _Clave(Nombre).lower()
    Datos = _Leer()
    for Chat in Datos.get("chats", []):
        if Chat.get("nombre", "").lower() != Nombre:
            continue
        if Sitio is not None and Chat.get("sitio") != Sitio:
            continue
        Chat["url"] = str(Url or "")
        Chat["ultimo"] = datetime.now().isoformat(timespec="seconds")
        _Escribir(Datos)
        return Chat
    return None


def MarcarUso(Nombre, Sitio=None):
    Chat = Obtener(Nombre, Sitio) or {}
    return ActualizarUrl(Nombre, Chat.get("url", ""), Sitio)


def Borrar(Nombre, Sitio=None):
    Nombre = _Clave(Nombre).lower()
    Datos = _Leer()
    Antes = len(Datos.get("chats", []))
    Datos["chats"] = [
        C for C in Datos.get("chats", [])
        if not (C.get("nombre", "").lower() == Nombre
                and (Sitio is None or C.get("sitio") == Sitio))]
    if len(Datos["chats"]) != Antes:
        _Escribir(Datos)
        return True
    return False

def Renombrar(Viejo, Nuevo, Sitio=None):
    """Cambia el nombre de un chat conservando su URL y sus fechas."""
    Viejo = _Clave(Viejo)
    Nuevo = NombreValido(Nuevo)
    Datos = _Leer()
    Chats = Datos.get("chats", [])
    Objetivo = None
    for Chat in Chats:
        if Chat.get("nombre", "").lower() != Viejo.lower():
            continue
        if Sitio is not None and Chat.get("sitio") != Sitio:
            continue
        Objetivo = Chat
        break
    if Objetivo is None:
        raise ErrorChats(f"No existe el chat «{Viejo}».")
    for Chat in Chats:
        if Chat is Objetivo:
            continue
        if Chat.get("nombre", "").lower() != Nuevo.lower():
            continue
        if Sitio is not None and Chat.get("sitio") != Sitio:
            continue
        raise ErrorChats(
            f"Ya existe un chat «{Nuevo}» en {Sitio or 'este sitio'}.")
    if Objetivo.get("nombre") != Nuevo:
        Objetivo["nombre"] = Nuevo
        _Escribir(Datos)
    return Objetivo
