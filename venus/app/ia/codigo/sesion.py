"""Preflight de sesión: qué IAs hay, qué pueden hacer y qué conviene avisar.

Se ejecuta una vez por conversación (antes de la primera llamada) y devuelve
un informe que el orquestador registra y puede mostrar. No cambia ningún rol
ni toca prompts: solo describe, avisa y sugiere.
"""
from __future__ import annotations

import logging

from . import capacidades
from .proveedores import CargarTodas

ORDEN = ("P", "C", "R1", "R2")


def _PorRol(Proveedores):
    Mapa = {}
    for P in Proveedores:
        Rol = getattr(P, "Rol", "")
        Mapa.setdefault(Rol, P)
    return Mapa


def _WebPropia(Proveedor):
    return (getattr(Proveedor, "Tipo", "") == "web"
            and (getattr(Proveedor, "NavegadorWeb", "") or "").strip().lower()
            in ("", "propio", "venus"))


def Preflight(Proveedores=None, Modo=None):
    """Informe: roles, capacidades, faltantes, avisos y sugerencias.

    ``problemas`` es el subconjunto accionable de los avisos (lo que merece
    interrumpir o salir en la UI); ``avisos`` incluye también lo informativo.
    """
    if Proveedores is None:
        try:
            Proveedores = CargarTodas()
        except Exception:
            logging.exception("No se pudieron cargar las IAs")
            Proveedores = []
    Mapa = _PorRol(Proveedores)
    Detalle = {}
    Avisos, Problemas = [], []

    for Rol in ORDEN:
        P = Mapa.get(Rol)
        if P is None:
            Detalle[Rol] = None
            continue
        Cap = capacidades.De(P)
        Detalle[Rol] = {
            "id": getattr(P, "Id", None),
            "rol": Rol,
            "alias": (getattr(P, "Alias", "") or "").strip(),
            "tipo": getattr(P, "Tipo", ""),
            "navegador": getattr(P, "NavegadorWeb", ""),
            "capacidades": Cap,
        }
        if Modo == "venus" and Rol != "P" and getattr(P, "Tipo", "") == "web":
            Texto = f"{Rol} está en web: en Modo Venus se omite (P hace todo)."
            Avisos.append(Texto)
            Problemas.append(Texto)

    P = Mapa.get("P")
    if P is None:
        Texto = "Falta la IA principal (P)."
        Avisos.append(Texto)
        Problemas.append(Texto)
    else:
        Cap = capacidades.De(P)
        if _WebPropia(P):
            Texto = ("P es web con el navegador propio de Venus: sin sesión, "
                     "Modo Venus queda bloqueado y las capturas no suben. "
                     "Elige un navegador real en «APIs y modelos» → «Navegador».")
            Avisos.append(Texto)
            Problemas.append(Texto)
        elif getattr(P, "Tipo", "") == "web":
            Avisos.append(
                f"P es web con navegador real «{P.NavegadorWeb}»: "
                "usa tu sesión, sin login.")
        else:
            Avisos.append(f"P: {capacidades.Describir(P)}.")
        if Cap["contexto"] < 16_000:
            Texto = (f"P ({Cap['modelo']}) tiene contexto corto "
                     f"(~{Cap['contexto'] // 1000}k): las respuestas largas "
                     "se recortan.")
            Avisos.append(Texto)
            Problemas.append(Texto)

    for Rol in ("R1", "R2", "C"):
        P = Mapa.get(Rol)
        if P is not None and getattr(P, "Tipo", "") == "web" and Modo != "venus":
            Texto = (f"{Rol} está en web: cada revisión abre el navegador "
                     "y va lenta.")
            Avisos.append(Texto)
            Problemas.append(Texto)

    return {
        "roles": Detalle,
        "faltantes": [R for R in ORDEN if Detalle.get(R) is None],
        "avisos": Avisos,
        "problemas": Problemas,
        "sugerencias": capacidades.Sugerencias(Proveedores),
        "modo": Modo or "",
    }


def Texto(Informe):
    """Resumen legible del preflight (para logs o consola)."""
    Lineas = []
    for Rol in ORDEN:
        Datos = Informe["roles"].get(Rol)
        if Datos is None:
            Lineas.append(f"{Rol}: (sin configurar)")
            continue
        Cap = Datos["capacidades"]
        Lineas.append(
            f"{Rol}: {Datos['alias'] or Cap['modelo']} [{Datos['tipo']}] "
            f"~{Cap['contexto'] // 1000}k ctx"
            + (" · visión" if Cap.get("vision") else ""))
    for Aviso in Informe["avisos"]:
        Lineas.append("AVISO: " + Aviso)
    for Idea in Informe["sugerencias"]:
        Lineas.append("IDEA: " + Idea)
    return "\n".join(Lineas)
