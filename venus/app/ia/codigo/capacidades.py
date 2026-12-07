"""Capacidades conocidas de los modelos (contexto, visión, fortalezas).

El harness necesita saber qué puede hacer cada modelo para decidir dónde
encaja mejor (P, R1, R2, C) y qué avisos dar. Este módulo no configura
prompts: solo describe capacidades.

El catálogo se puede ampliar sin tocar código con ``~/.venus/capacidades.json``:

    [{"patron": "mi-modelo", "contexto": 65536, "vision": true,
      "codigo": 4, "revision": 3, "general": 4, "velocidad": 3, "costo": 2}]
"""
from __future__ import annotations

import json
import logging
import re
from pathlib import Path
from urllib.parse import urlparse

RUTA_OVERRIDES = Path.home() / ".venus" / "capacidades.json"

# (patrón, capacidades). El orden importa: gana el primero que casa.
CATALOGO = [
    (r"gemini", {"contexto": 1_000_000, "vision": True, "codigo": 4,
                 "revision": 4, "general": 4, "velocidad": 4, "costo": 0}),
    (r"claude", {"contexto": 200_000, "vision": True, "codigo": 5,
                 "revision": 5, "general": 5, "velocidad": 3, "costo": 4}),
    (r"gpt-4o|gpt-4\.1|gpt-5|o3|o4", {"contexto": 128_000, "vision": True,
                                      "codigo": 5, "revision": 4,
                                      "general": 5, "velocidad": 4,
                                      "costo": 4}),
    (r"deepseek.*(r1|reasoner)", {"contexto": 64_000, "vision": False,
                                  "codigo": 4, "revision": 5,
                                  "general": 4, "velocidad": 1, "costo": 2}),
    (r"deepseek.*(chat|v3|flash)", {"contexto": 128_000, "vision": False,
                                    "codigo": 4, "revision": 3,
                                    "general": 4, "velocidad": 5,
                                    "costo": 1}),
    (r"qwen", {"contexto": 32_768, "vision": False, "codigo": 4,
               "revision": 3, "general": 4, "velocidad": 3, "costo": 1}),
    (r"mistral|ministral", {"contexto": 32_768, "vision": False,
                            "codigo": 3, "revision": 3, "general": 3,
                            "velocidad": 4, "costo": 1}),
    (r"llama", {"contexto": 128_000, "vision": False, "codigo": 3,
                "revision": 3, "general": 3, "velocidad": 3, "costo": 2}),
    (r"phi|gemma", {"contexto": 32_768, "vision": False, "codigo": 3,
                    "revision": 2, "general": 3, "velocidad": 4, "costo": 1}),
]

DEFECTO = {"contexto": 32_000, "vision": False, "codigo": 3, "revision": 3,
           "general": 3, "velocidad": 3, "costo": 3}

#: Peso de cada rol a la hora de puntuar un modelo.
PESOS = {
    "P": {"general": 2.0, "codigo": 1.0, "revision": 0.5,
          "velocidad": 1.0, "contexto": 1.0},
    "C": {"general": 1.0, "revision": 1.5, "velocidad": 0.5, "contexto": 1.0},
    "R1": {"revision": 2.0, "codigo": 1.0, "velocidad": 0.5, "contexto": 0.5},
    "R2": {"revision": 2.0, "codigo": 1.0, "velocidad": 0.5, "contexto": 0.5},
}


def _Override():
    try:
        with open(RUTA_OVERRIDES, "r", encoding="utf-8") as F:
            Datos = json.load(F)
    except (OSError, ValueError):
        return []
    if isinstance(Datos, dict):
        Datos = Datos.get("modelos") or []
    if not isinstance(Datos, list):
        return []
    return [D for D in Datos if isinstance(D, dict) and D.get("patron")]


def _Buscar(Modelo, Tabla):
    for Patron, Capacidades in Tabla:
        if re.search(Patron, Modelo, re.IGNORECASE):
            return dict(Capacidades)
    return None


def _ModeloDe(Proveedor):
    Modelo = (getattr(Proveedor, "Modelo", "") or "").strip()
    if not Modelo:
        try:
            Modelo = (urlparse(getattr(Proveedor, "SitioWeb", "") or "")
                      .hostname or "").strip()
        except ValueError:
            Modelo = ""
    return Modelo


def De(Proveedor):
    """Capacidades de un proveedor, con overrides del usuario."""
    Modelo = _ModeloDe(Proveedor)
    Tabla = [(D["patron"], {K: D[K] for K in DEFECTO if K in D})
             for D in _Override()] + CATALOGO
    Cap = _Buscar(Modelo, Tabla)
    Conocido = Cap is not None
    Cap = dict(DEFECTO, **(Cap or {}))
    Cap["modelo"] = Modelo or "(sin modelo)"
    Cap["tipo"] = getattr(Proveedor, "Tipo", "") or ""
    Cap["conocido"] = Conocido
    if Cap["tipo"] == "web":
        Cap["costo"] = 0  # usa la sesión del usuario, no la API
    return Cap


def Puntaje(Rol, Cap):
    """Cuánto encaja un modelo en un rol (mayor = mejor)."""
    Pesos = PESOS.get(Rol, {})
    Total = 0.0
    for Clave, Peso in Pesos.items():
        if Clave == "contexto":
            Total += min(Cap.get("contexto", 0) / 100_000, 4.0) * Peso
        else:
            Total += Cap.get(Clave, 0) * Peso
    return round(Total, 2)


def Describir(Proveedor):
    """Línea corta para la UI: «Gemini · ~1M ctx · visión · código 4/5»."""
    Cap = De(Proveedor)
    Partes = [Cap["modelo"], f"~{max(1, Cap['contexto'] // 1000)}k ctx"]
    if Cap.get("vision"):
        Partes.append("visión")
    Partes.append(f"código {Cap['codigo']}/5")
    if not Cap.get("conocido"):
        Partes.append("estimado")
    return " · ".join(Partes)


def _Proveedores(Proveedores):
    return [P for P in (Proveedores or []) if getattr(P, "Lista", None) and P.Lista()]


def Sugerencias(Proveedores):
    """Ideas de reparto basadas en capacidades (no cambia ningún rol)."""
    Lista = _Proveedores(Proveedores)
    if not Lista:
        return []
    PorRol = {}
    for P in Lista:
        PorRol.setdefault(getattr(P, "Rol", ""), P)
    Ideas = []
    P = PorRol.get("P")
    if P is not None:
        CapP = De(P)
        Mejores = [(P2.Rol, P2, De(P2)) for P2 in Lista
                   if P2 is not P and P2.Rol != "P"
                   and (De(P2)["general"] + De(P2)["codigo"])
                   - (CapP["general"] + CapP["codigo"]) >= 2]
        for Rol, P2, Cap2 in Mejores:
            Ideas.append(
                f"El modelo de {Rol} ({Cap2['modelo']}) parece mejor que P "
                f"({CapP['modelo']}): podrías intercambiar los roles.")
    for Rol in ("R1", "R2"):
        P = PorRol.get(Rol)
        if P is None:
            continue
        Cap = De(P)
        if Cap["revision"] < 3:
            Alternativas = [P2 for P2 in Lista if P2 is not P
                            and De(P2)["revision"] >= 4]
            if Alternativas:
                Ideas.append(
                    f"{Rol} ({Cap['modelo']}) revisa poco; "
                    f"{Alternativas[0].Rol} revisa mejor.")
    for Rol in ("R1", "R2", "C"):
        P = PorRol.get(Rol)
        if P is None:
            continue
        Cap = De(P)
        if Cap["contexto"] < 16_000:
            Ideas.append(
                f"{Rol} ({Cap['modelo']}) tiene contexto corto "
                f"(~{Cap['contexto'] // 1000}k): puede recortar el artefacto.")
    return list(dict.fromkeys(Ideas))
