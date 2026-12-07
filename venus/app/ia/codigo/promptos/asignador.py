"""Bootstrap: P elige la variante de prompt de cada rol al primer mensaje."""
from __future__ import annotations

import json
import logging

from . import catalogo
from .. import capacidades, limites

VARIANTES = ("corta", "completa")


def _Roster(Nodos):
    Lineas = []
    for Rol in ("P", "C", "R1", "R2"):
        Nodo = Nodos.get(Rol)
        if Nodo is None:
            continue
        Cap = capacidades.De(Nodo.Proveedor)
        Lineas.append(
            f"{Rol}: {Cap['modelo']} | {getattr(Nodo.Proveedor, 'Tipo', '?')} "
            f"| ~{Cap['contexto'] // 1000}k | código {Cap['codigo']}/5")
    return "\n".join(Lineas)


def _Fallback(Nodos, Nivel):
    Variante = limites.varianteDe(Nivel)
    return {Rol: Variante for Rol in Nodos if Rol in ("P", "C", "R1", "R2")}


def Fallback(Nodos, Nivel="apiGratis"):
    """Variantes deterministas, sin llamar a ninguna IA."""
    return _Fallback(Nodos, Nivel)


def _Validar(Datos, Nodos):
    if not isinstance(Datos, dict):
        return None
    Crudo = Datos.get("variantes")
    if not isinstance(Crudo, dict):
        return None
    Salida = {}
    for Rol in ("P", "C", "R1", "R2"):
        Valor = str(Crudo.get(Rol, "")).lower().strip()
        Salida[Rol] = Valor if Valor in VARIANTES else None
    if not any(Salida.values()):
        return None
    return Salida


def Repartir(Nodos, Modo, Nivel="apiGratis"):
    """Devuelve {rol: "corta"|"completa"}; nunca lanza."""
    Fallback = _Fallback(Nodos, Nivel)
    NodoP = Nodos.get("P")
    if NodoP is None:
        return Fallback
    Sistema = (
        "Eres P. Modelos disponibles:\n" + _Roster(Nodos) + "\n\n"
        "Elige variante de prompt por rol: corta o completa. Responde solo "
        'JSON: {"variantes":{"P":"completa","C":"corta","R1":"corta",'
        '"R2":"corta"}}'
    )
    try:
        Salida = NodoP.Completar(
            [{"role": "user", "content": "Reparte los prompts."}],
            MaxTokens=160, SistemaExtra=Sistema, IgnorarPrompts=True)
        Datos = json.loads(_Json(Salida))
        Validado = _Validar(Datos, Nodos)
        if Validado:
            for Rol, Valor in Validado.items():
                if Valor:
                    Fallback[Rol] = Valor
            return Fallback
    except Exception:
        logging.exception("No se pudo repartir prompts; se usa el fallback")
    return Fallback


def _Json(Texto):
    Texto = (Texto or "").strip()
    Inicio, Fin = Texto.find("{"), Texto.rfind("}")
    return Texto[Inicio:Fin + 1] if 0 <= Inicio < Fin else Texto
