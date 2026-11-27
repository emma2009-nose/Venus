from pathlib import Path

_RUTA = Path(__file__).resolve().parent.parent / "prompts"
_VALIDOS = {"resumir", "explicar", "random"}


def TextoRazonamiento2():
    """Guía de razonamiento que se inyecta en el modo explicar."""
    try:
        return (_RUTA / "razonamiento2.txt").read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def TextoEspecial(Nombre, Texto):
    """Carga resumir.txt/explicar.txt y coloca la entrada del usuario."""
    Nombre = str(Nombre or "").lower()
    if Nombre not in _VALIDOS:
        return Texto
    try:
        Plantilla = (_RUTA / f"{Nombre}.txt").read_text(encoding="utf-8").strip()
    except OSError:
        return Texto
    Texto = (Texto or "").strip()
    if "{input_usuario}" in Plantilla:
        return Plantilla.replace("{input_usuario}", Texto)
    return Plantilla + "\n\n[ENTRADA DEL USUARIO]\n" + Texto
