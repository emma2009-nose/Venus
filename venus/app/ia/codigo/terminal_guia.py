"""Guía de terminal según el sistema operativo."""
import sys
from pathlib import Path

_RUTA = Path(__file__).resolve().parent.parent / "prompts" / "terminal"


def EsWindows():
    return sys.platform.startswith("win")


def Shell():
    return "PowerShell" if EsWindows() else "bash"


def Sistema():
    if sys.platform.startswith("win"):
        return "Windows PowerShell"
    if sys.platform == "darwin":
        return "macOS (bash)"
    return "Ubuntu/Linux (bash)"


def ArchivoGuia():
    Nombre = "powershell.txt" if sys.platform.startswith("win") else "bash.txt"
    return _RUTA / Nombre


def TextoGuia():
    try:
        return ArchivoGuia().read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def BloqueGuia():
    Guia = TextoGuia()
    if not Guia:
        return ""
    return (f"\n\n[SISTEMA OPERATIVO: {Sistema()}]\n"
            "[GUÍA DE COMANDOS VÁLIDA PARA ESTE SISTEMA]\n" + Guia)
