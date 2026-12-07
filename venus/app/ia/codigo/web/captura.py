"""Reglas puras para decidir si un nodo es una respuesta nueva.

Se separan del puente para poder probarlas sin navegador. Valen para todos
los adaptadores: algunos selectores incluyen también el turno del usuario.
"""
from __future__ import annotations


def EsNueva(Actual, Cuenta, Antes, AntesTexto, Mensaje=""):
    """True si ``Actual`` parece una respuesta nueva y no el mensaje enviado."""
    Actual = (Actual or "").strip()
    if not Actual:
        return False
    Enviado = (Mensaje or "").strip()
    if Enviado and Actual == Enviado:
        return False
    if Actual == (AntesTexto or "").strip():
        return False
    return Cuenta > Antes or Actual != AntesTexto
