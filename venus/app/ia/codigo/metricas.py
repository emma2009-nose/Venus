"""Medición por llamada: nivel, tokens, tiempo y reglas cumplidas.

Cada llamada del pipeline deja una línea en ~/.venus/metricas.jsonl. Sirve
para comparar los cuatro niveles con la misma tarea: tokens de prompt,
latencia y si la salida respeta el contrato del rol.

Las reglas se comprueban con heurísticas baratas sobre el texto de salida
(no sustituyen una revisión humana).
"""
import json
import logging
import os
import threading
import time
from pathlib import Path

from . import limites

_Cerrojo = threading.Lock()


def rutaMetricas():
    from venus import config
    return Path(os.environ.get("VENUS_METRICAS",
                               str(Path(config.DirDatos) / "metricas.jsonl")))


def evaluarReglas(Rol, Paso, Salida):
    """Heurísticas de cumplimiento del contrato de cada rol."""
    Texto = (Salida or "").strip()
    Reglas = {"noVacia": bool(Texto)}
    if Rol in ("R1", "R2"):
        Reglas["clase"] = any(C in Texto for C in
                              ("ERROR", "RIESGO", "MEJORA", "NO VERIFICABLE"))
        Reglas["severidad"] = "Severidad" in Texto or "severidad" in Texto
        Reglas["ubicacion"] = "Ubicaci" in Texto or "Ubicación" in Texto
    elif Rol == "C":
        Reglas["veredicto"] = any(C in Texto for C in
                                  ("CONFIRMADO", "FALSO POSITIVO", "VEREDICTOS"))
        Reglas["filtrada"] = "VERSI" in Texto.upper()
    elif Rol == "P":
        Reglas["sustancia"] = len(Texto) >= 80
        Reglas["sinMeta"] = not Texto.lower().startswith(
            ("claro", "aquí tienes", "por supuesto"))
    return Reglas


def textoEntrada(Prompts=(), Extra="", Mensaje=""):
    """Texto completo de entrada que se medirá: sistemas, extra y mensaje.

    Debe incluir todas las capas que NodoIA envía al proveedor. Si el agente
    ignora los prompts guardados (ignorar=True), el llamador pasa una lista
    vacía; si no, pasa los Prompts del nodo.
    """
    Partes = []
    for P in (Prompts or ()):
        Texto = str(P or "").strip()
        if Texto:
            Partes.append(Texto)
    for P in (Extra, Mensaje):
        Texto = str(P or "").strip()
        if Texto:
            Partes.append(Texto)
    return "\n\n".join(Partes)


def registrar(Rol, Paso, Nivel, TextoPrompt, Salida, Milisegundos):
    """Añade una línea de métricas. Nunca rompe la llamada que mide."""
    try:
        Reglas = evaluarReglas(Rol, Paso, Salida)
        Linea = {
            "fecha": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "nivel": Nivel,
            "rol": Rol,
            "paso": Paso,
            "tokensPrompt": limites.contarTokens(TextoPrompt),
            "tokensSalida": limites.contarTokens(Salida),
            "ms": int(Milisegundos),
            "reglas": Reglas,
            "reglasOk": sum(1 for V in Reglas.values() if V),
            "reglasTotal": len(Reglas),
        }
        Ruta = rutaMetricas()
        with _Cerrojo:
            Ruta.parent.mkdir(parents=True, exist_ok=True)
            try:
                if Ruta.exists() and Ruta.stat().st_size > 5_000_000:
                    Rotada = Ruta.with_name(Ruta.name + ".1")
                    if Rotada.exists():
                        Rotada.unlink()
                    Ruta.replace(Rotada)
            except OSError:
                pass
            with Ruta.open("a", encoding="utf-8") as Archivo:
                Archivo.write(json.dumps(Linea, ensure_ascii=False) + "\n")
    except Exception:
        logging.exception("No se pudo registrar la métrica")


def leerMetricas():
    """Lista de métricas; vacía si no hay archivo."""
    Lineas = []
    try:
        with rutaMetricas().open(encoding="utf-8") as Archivo:
            for Linea in Archivo:
                Linea = Linea.strip()
                if Linea:
                    Lineas.append(json.loads(Linea))
    except OSError:
        pass
    except ValueError:
        logging.exception("metricas.jsonl tiene una línea inválida")
    return Lineas


def resumen():
    """Agregado por nivel: llamadas, tokens medios, latencia y reglas ok."""
    Totales = {}
    for Linea in leerMetricas():
        Nivel = Linea.get("nivel", "?")
        Datos = Totales.setdefault(Nivel, {
            "llamadas": 0, "tokens": 0, "ms": 0,
            "reglasOk": 0, "reglasTotal": 0,
        })
        Datos["llamadas"] += 1
        Datos["tokens"] += Linea.get("tokensPrompt", 0)
        Datos["ms"] += Linea.get("ms", 0)
        Datos["reglasOk"] += Linea.get("reglasOk", 0)
        Datos["reglasTotal"] += Linea.get("reglasTotal", 0)
    for Datos in Totales.values():
        Llamadas = max(1, Datos["llamadas"])
        Datos["tokensMedios"] = round(Datos["tokens"] / Llamadas)
        Datos["msMedios"] = round(Datos["ms"] / Llamadas)
        Datos["reglasPct"] = (
            round(100 * Datos["reglasOk"] / Datos["reglasTotal"])
            if Datos["reglasTotal"] else 0)
    return Totales
