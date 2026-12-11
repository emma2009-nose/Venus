"""Prompts de botón (resumir, explicar, random, menú de Profesor).

Los activables viven en `ia/prompts/activables`. Los botones del menú de
Profesor ("crear clase", "iniciar clase") ya no son archivos sueltos: son los
manuales del catálogo, así que se resuelven por `ia/prompts/catalogo.json`.
"""
from pathlib import Path

from .promptos import catalogo

_RUTA = Path(__file__).resolve().parent.parent / "prompts"
_ACTIVABLES = _RUTA / "activables"

#: Nombre del botón -> familia de manuales del catálogo.
_MANUALES = {"crear_clase": "clase", "iniciar_clase": "tutoria"}

_VALIDOS = {"resumir", "resumir2", "explicar", "random",
            "explicar2"} | set(_MANUALES)


def TextoRazonamiento2():
    """Guía de razonamiento que se inyecta en el modo explicar."""
    try:
        Ruta = _ACTIVABLES / "razonamiento2.txt"
        if not Ruta.is_file():
            Ruta = _RUTA / "razonamiento2.txt"
        return Ruta.read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def _RutaArchivo(Nombre):
    """Archivo del prompt de botón, o None si no vive en activables/."""
    Ruta = _ACTIVABLES / f"{Nombre}.txt"
    if Ruta.is_file():
        return Ruta
    Ruta = _RUTA / f"{Nombre}.txt"
    return Ruta if Ruta.is_file() else None


def _ManualDe(Nombre):
    """Texto del manual del catálogo para un botón del menú de Profesor."""
    Familia = _MANUALES.get(Nombre)
    if not Familia:
        return ""
    Manuales = catalogo.Modo("profesor").get("manuales") or {}
    return catalogo.Leer(Manuales.get(Familia, ""))


def _Plantilla(Nombre):
    Ruta = _RutaArchivo(Nombre)
    if Ruta is not None:
        try:
            return Ruta.read_text(encoding="utf-8").strip()
        except OSError:
            return ""
    return _ManualDe(Nombre)


def ExisteEspecial(Nombre):
    """True si el prompt del botón se puede resolver (archivo o manual)."""
    Nombre = str(Nombre or "").lower()
    return Nombre in _VALIDOS and bool(_Plantilla(Nombre))


def TextoEspecial(Nombre, Texto):
    """Texto del prompt del botón con la entrada del usuario dentro."""
    Nombre = str(Nombre or "").lower()
    if Nombre not in _VALIDOS:
        return Texto
    Plantilla = _Plantilla(Nombre)
    if not Plantilla:
        return Texto
    Texto = (Texto or "").strip()
    if "{input_usuario}" in Plantilla:
        return Plantilla.replace("{input_usuario}", Texto)
    if not Texto:
        # Botón pulsado sin mensaje previo (p. ej. «crear clase»): la IA
        # recibe el manual y a partir de ahí pregunta al usuario qué quiere.
        return Plantilla
    return Plantilla + "\n\n[ENTRADA DEL USUARIO]\n" + Texto
