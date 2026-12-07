"""Roles y comprobaciones de cableado entre IAs."""
from __future__ import annotations

ROLES = ("P", "C", "R1", "R2")


def Presentes(Proveedores):
    return {P.Rol: P for P in (Proveedores or [])
            if getattr(P, "Rol", "") in ROLES and P.Lista()}


def Faltantes(Proveedores, Requeridos=("C", "R1")):
    Presentes_ = Presentes(Proveedores)
    return [R for R in Requeridos if R not in Presentes_]


def PWebSinChat(Proveedores):
    """Devuelve la P web sin chat nombrado, o None."""
    for P in (Proveedores or []):
        if getattr(P, "Rol", "") != "P":
            continue
        if getattr(P, "Tipo", "") != "web" or not P.Lista():
            continue
        if not str(getattr(P, "ChatWeb", "") or "").strip():
            return P
    return None
