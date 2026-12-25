"""Biblioteca de prompts incluida con Venus (árbol ia/prompts/).

El árbol sigue la organización de ``~/Escritorio/ia``: por modo
(``normal/``, ``profesor/``, ``Venus/``), con variantes ``.corta``,
``.completa`` y ``.extensa``. El catálogo (``ia/prompts/catalogo.json``)
resuelve qué archivo corresponde a cada rol/herramienta; aquí se mantienen
las funciones históricas para no tocar a todos los llamadores.
"""
from __future__ import annotations

import re
import unicodedata
from pathlib import Path

from .promptos import catalogo

Ruta = Path(__file__).resolve().parent.parent / "prompts"

Modos = ("normal", "profesor", "generacion", "generar", "venus")

Familias = ("universal", "red", "blue", "clase", "tutoria")

# Palabras que deciden la familia de un manual (el router es código, no prompt).
_Senales = {
    "red": (
        "pentest", "pentesting", "red team", "redteam", "explotacion",
        "explotar", "exploit", "metasploit", "nmap", "sqlmap", "hydra",
        "burp", "ffuf", "gobuster", "hashcat", "responder", "pivoting",
        "pivoteo", "post-explotacion", "reconocimiento", "payload",
        "cracking", "evil twin", "kerberoast", "bloodhound", "mimikatz",
    ),
    "blue": (
        "blue team", "blueteam", "defensa", "deteccion", "siem", "wazuh",
        "suricata", "zeek", "snort", "sysmon", "velociraptor", "dfir",
        "forense", "threat hunting", "hardening", "incidente", "mitre",
        "att&ck", "osquery", "auditd", "fail2ban",
    ),
}


def _Normalizar(Texto):
    Texto = unicodedata.normalize("NFKD", Texto or "")
    Texto = "".join(C for C in Texto if not unicodedata.combining(C))
    return Texto.lower()


def Leer(*Partes):
    """Texto de ia/prompts/<Partes...>; vacío si no existe."""
    Ruta_ = Ruta.joinpath(*Partes)
    try:
        return Ruta_.read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def Existe(*Partes):
    return Ruta.joinpath(*Partes).is_file()


def _leerVariante(Carpeta, Nombre, Variante):
    """Carga Nombre.<variante>.txt y, si no existe, Nombre.txt."""
    return catalogo.Leer(f"{Carpeta}/{Nombre}", Variante)


def ReglasBase(Variante="completa"):
    return catalogo.Leer("normal/reglas_base", Variante)


def PromptRol(Rol, Variante="completa"):
    """Rol en el modo por defecto (profesor); el flujo usa el compositor."""
    return catalogo.Leer(
        (catalogo.Modo("profesor").get("roles") or {}).get(Rol, ""), Variante)


def PromptModo(Modo, Variante="completa"):
    return catalogo.Leer(catalogo.Modo(Modo or "").get("modo", ""), Variante)


def PromptHerramienta(Nombre, Variante="completa"):
    """Herramienta del modo Venus/profesor según los alias del catálogo."""
    for Modo in ("venus", "profesor"):
        Herramientas = catalogo.Modo(Modo).get("herramientas") or {}
        Ruta = Herramientas.get(Nombre, "")
        if not Ruta:
            for Clave, Valor in Herramientas.items():
                if Clave.lower() == str(Nombre or "").lower():
                    Ruta = Valor
                    break
        Valor = catalogo.Leer(Ruta, Variante) if Ruta else ""
        if Valor:
            return Valor
    return ""


def PromptCodigo(Variante="completa"):
    """Contrato de generación/validación de código (mini, corta o completa)."""
    return catalogo.Leer("Venus/P/rol/EscribirCodigo", Variante)


def PromptAgenteTerminal(Variante="completa"):
    """Contrato del agente que ejecuta comandos en la terminal."""
    return catalogo.Leer(catalogo.Global("agente_terminal", "harness"), Variante) \
        or catalogo.Leer("web/P", Variante)


def PromptPermisoTerminal(Permiso, Variante="completa"):
    """Capa de permisos de la terminal: lectura, escritura o completo."""
    Nombre = {
        "lectura": "terminal_lectura",
        "escritura": "terminal_escritura",
        "completo": "terminal_completo",
    }.get(str(Permiso or "").lower())
    if not Nombre:
        return ""
    return catalogo.Leer(catalogo.Global(Nombre, "harness"), Variante)


def ReglasWeb(Variante="completa"):
    """Envoltorio de reglas para el modo web (no admite system messages)."""
    return catalogo.Leer(catalogo.Global("reglas_web", "harness"), Variante)


def CierreWeb():
    return catalogo.Leer(catalogo.Global("reglas_web_cierre", "harness"))


def FamiliaPorSenales(Texto):
    """Familia por palabras clave completas; None si no hay señales."""
    T = _Normalizar(Texto)
    Puntos = {}
    for Familia, Palabras in _Senales.items():
        Puntos[Familia] = sum(
            1 for P in Palabras
            if re.search(rf"(?<!\w){re.escape(P)}(?!\w)", T))
    if Puntos["red"] == Puntos["blue"] == 0:
        return None
    if Puntos["red"] == Puntos["blue"]:
        return None
    return "red" if Puntos["red"] > Puntos["blue"] else "blue"


def FamiliaDe(Texto):
    return FamiliaPorSenales(Texto) or "universal"


def Manual(Familia, Variante="completa"):
    """Módulo de la familia + núcleo (solo red/blue)."""
    Familia = Familia if Familia in Familias else "universal"
    Manuales = catalogo.Modo("profesor").get("manuales") or {}
    RutaManual = Manuales.get(Familia, Manuales.get("universal", ""))
    Modulo = catalogo.Leer(RutaManual, Variante)
    if Familia == "universal":
        return Modulo
    Nucleo = catalogo.Leer(Manuales.get("nucleo", ""), Variante)
    return Modulo + "\n\n[NÚCLEO RED/BLUE]\n" + Nucleo


def SelectorManual(Variante="corta"):
    Manuales = catalogo.Modo("profesor").get("manuales") or {}
    return catalogo.Leer(Manuales.get("selector", ""), Variante)


def Auditor(Familia, Variante="completa"):
    Auditores = catalogo.Modo("profesor").get("auditores") or {}
    return catalogo.Leer(Auditores.get(Familia, ""), Variante)


def Capa(Rol, Modo=None, Familia=None, ConRol=True, Variante="completa"):
    """Capas clásicas: base + modo + rol + familia (modo profesor/venus)."""
    Modo = Modo or "profesor"
    Config = catalogo.Modo(Modo)
    Partes = [
        catalogo.Leer(Config.get("base"), Variante),
        catalogo.Leer(Config.get("modo"), Variante),
    ]
    if ConRol:
        RutaRol = (Config.get("roles") or {}).get(Rol, "")
        Partes.append(catalogo.Leer(RutaRol, Variante))
    if Familia in Familias:
        if Rol in ("R1", "R2"):
            Partes.append(Auditor(Familia, Variante))
        elif Rol in ("P", "C"):
            Partes.append(Manual(Familia, Variante))
    return "\n\n".join(P for P in Partes if P).strip()


def Sistema(Rol, Modo=None, Familia=None, Variante="completa"):
    return Capa(Rol, Modo, Familia, ConRol=True, Variante=Variante)


def Fragmento(Ref, Bloque=False, **Datos):
    """Lee un fragmento oficial y sustituye marcadores <<CLAVE>>.

    Se usa para las reglas de runtime del agente que se eligen según el
    estado (terminal, visión, web…). El texto sigue viviendo solo en
    ``ia/prompts``; el código únicamente selecciona y rellena datos.
    """
    Ruta = catalogo.RutaDe(Ref)
    if Ruta is None:
        raise FileNotFoundError(f"Fragmento oficial ausente: {Ref}")
    Texto = Ruta.read_text(encoding="utf-8").strip()
    for Clave, Valor in Datos.items():
        Texto = Texto.replace("<<" + str(Clave).upper() + ">>", str(Valor))
    return ("\n\n" + Texto) if Bloque else Texto


def _Huella(Texto):
    return " ".join((Texto or "").split())


def EsPromptBiblioteca(Texto, Rol=None):
    """True si el texto es una copia de un prompt de rol de fábrica.

    Compara contra los roles de **todos** los modos del catálogo, no solo
    contra profesor. Así una copia guardada de ``normal/P`` (o de cualquier
    otra ruta) se reconoce como prompt de biblioteca y no se inyecta otra vez
    como mensaje de sistema.
    """
    Texto = _Huella(Texto)
    if not Texto:
        return False
    Candidatos = (Rol,) if Rol else ("P", "R1", "R2", "C")
    Modos = (catalogo.Cargar().get("modos") or {})
    for Clave in Candidatos:
        for Config in Modos.values():
            RutaRol = (Config.get("roles") or {}).get(Clave, "")
            if not RutaRol:
                continue
            for Variante in ("completa", "corta"):
                if Texto == _Huella(catalogo.Leer(RutaRol, Variante)):
                    return True
    return False


def SistemaAgente(Variante="completa"):
    """Prompt del agente de escritorio (visión + ratón + terminal)."""
    Partes = [catalogo.Leer("Venus/P/venus", Variante)]
    if Variante == "completa":
        Partes.append(catalogo.Leer("Venus/P/rol/habilidades", Variante))
    Partes.append(catalogo.Leer("Venus/P/rol/agente", Variante))
    return "\n\n".join(P for P in Partes if P).strip()


def Version():
    return Leer("version.txt") or "1"


def InstalarEnCarpetas(Sobrescribir=False):
    """Obsoleto: los prompts viven en ia/prompts (el árbol es la fuente)."""
    return []


if __name__ == "__main__":
    print("Los prompts viven en ia/prompts; no hay instalación que hacer.")
