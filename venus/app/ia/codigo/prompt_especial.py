from pathlib import Path

_RUTA = Path(__file__).resolve().parent.parent / "prompts"
_ACTIVABLES = _RUTA / "activables"
_VALIDOS = {"resumir", "explicar", "random", "explicar2",
            "crear_clase", "iniciar_clase"}


def TextoRazonamiento2():
    """Guía de razonamiento que se inyecta en el modo explicar."""
    try:
        Ruta = _ACTIVABLES / "razonamiento2.txt"
        if not Ruta.is_file():
            Ruta = _RUTA / "razonamiento2.txt"
        return Ruta.read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def ExisteEspecial(Nombre):
    """True si existe el prompt <Nombre>.txt en ia/prompts/."""
    return Nombre in _VALIDOS and (
        (_ACTIVABLES / f"{Nombre}.txt").is_file()
        or (_RUTA / f"{Nombre}.txt").is_file())


def TextoEspecial(Nombre, Texto):
    """Carga resumir.txt/explicar.txt y coloca la entrada del usuario."""
    Nombre = str(Nombre or "").lower()
    if Nombre not in _VALIDOS:
        return Texto
    Ruta = _ACTIVABLES / f"{Nombre}.txt"
    if not Ruta.is_file():
        Ruta = _RUTA / f"{Nombre}.txt"
    try:
        Plantilla = Ruta.read_text(encoding="utf-8").strip()
    except OSError:
        return Texto
    Texto = (Texto or "").strip()
    if "{input_usuario}" in Plantilla:
        return Plantilla.replace("{input_usuario}", Texto)
    return Plantilla + "\n\n[ENTRADA DEL USUARIO]\n" + Texto