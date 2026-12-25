"""Clasificación y archivo de los prompts por IA anteriores.

No decide por su cuenta qué se envía: deja un espejo con hashes y
clasificación (copia oficial, personalizado o vacío) para poder auditar la
migración. Los archivos originales no se borran.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime
from pathlib import Path

from .promptos import catalogo


def _RolDe(IdIA):
    from .proveedores import Roles
    return (Roles.get(IdIA) or {}).get("clave", "")


def ClasificarPromptsIA(IdIA):
    """Devuelve el estado de prompt_1/prompt_2 de una IA."""
    from . import biblioteca
    from .proveedores import RutaPrompts
    Rol = _RolDe(IdIA)
    Salida = []
    for Numero in (1, 2):
        Ruta = RutaPrompts(IdIA) / f"prompt_{Numero}.txt"
        try:
            Texto = Ruta.read_text(encoding="utf-8").strip()
        except OSError:
            Texto = ""
        if not Texto:
            Estado = "vacio"
        elif Rol and biblioteca.EsPromptBiblioteca(Texto, Rol):
            Estado = "oficial"
        else:
            Estado = "personalizado"
        Salida.append({"id": IdIA, "rol": Rol, "numero": Numero,
                       "ruta": str(Ruta), "estado": Estado, "texto": Texto})
    return Salida


def ArchivarPromptsLegados():
    """Copia los prompts por IA a un espejo de migración y deja manifiesto."""
    from .proveedores import Ids, RutaPrompts
    Destino = catalogo.RutaOverrides().parent / "migracion" / "ias"
    Destino.mkdir(parents=True, exist_ok=True)
    Entradas = []
    for IdIA in Ids:
        for Info in ClasificarPromptsIA(IdIA):
            Tratamiento = {
                "oficial": "copia_oficial_ignorada",
                "personalizado": "override_heredado_activo",
                "vacio": "vacio",
            }.get(Info["estado"], Info["estado"])
            Entrada = {
                "id": Info["id"], "rol": Info["rol"],
                "prompt": Info["numero"], "estado": Info["estado"],
                "tratamiento": Tratamiento,
                "activo": Info["estado"] == "personalizado",
                "origen": Info["ruta"],
            }
            Texto = Info["texto"]
            if Texto:
                RutaDestino = Destino / str(IdIA) / f"prompt_{Info['numero']}.txt"
                RutaDestino.parent.mkdir(parents=True, exist_ok=True)
                RutaDestino.write_text(Texto + "\n", encoding="utf-8")
                Entrada.update({
                    "archivo": str(RutaDestino),
                    "sha256": hashlib.sha256(Texto.encode("utf-8")).hexdigest(),
                    "caracteres": len(Texto),
                })
            Entradas.append(Entrada)
    Manifiesto = {
        "generado": datetime.now().isoformat(timespec="seconds"),
        "nota": ("Los prompts originales no se borran. Las copias oficiales "
                 "son ignoradas por los agentes; los personalizados siguen "
                 "como overrides heredados."),
        "prompts": Entradas,
    }
    RutaManifiesto = Destino / "manifiesto.json"
    RutaManifiesto.write_text(
        json.dumps(Manifiesto, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8")
    return {"destino": str(Destino), "manifiesto": str(RutaManifiesto),
            "entradas": Entradas}
