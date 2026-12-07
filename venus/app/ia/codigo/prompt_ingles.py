from pathlib import Path

_RUTA = (Path(__file__).resolve().parent.parent / "prompts"
         / "activables" / "ingles.txt")
_RESPALDO = (
    "Responde en spanglish progresivo. Todo lo que escribas en inglés debe ir "
    "en **negrita**; el español no lleva negrita."
)
_REGLAS_NIVEL = {
    1: ("SOLO conectores, preposiciones, artículos y conjunciones. "
        "NO traduzcas verbos, sustantivos, adjetivos, ingredientes, pasos ni "
        "frases completas; el resto queda en español."),
    2: ("Conectores del nivel 1 + palabras cotidianas y frecuentes. "
        "NO traduzcas frases completas ni todo el texto."),
    3: ("Conectores + palabras + frases completas, expresiones y phrasal verbs. "
        "Conserva en español lo que no pertenezca a la frase adaptada."),
}


def TextoIngles(Nivel=1):
    """Contenido activo del prompt de inglés, con el nivel del usuario."""
    try:
        Nivel = max(1, min(3, int(Nivel or 1)))
    except (TypeError, ValueError):
        Nivel = 1
    try:
        Texto = _RUTA.read_text(encoding="utf-8").strip()
    except OSError:
        Texto = _RESPALDO
    Texto = Texto.replace("{nivel_usuario}", str(Nivel or 1))
    return (Texto + f"\n\n[NIVEL ACTIVO: {Nivel}]\n"
            + _REGLAS_NIVEL[Nivel])
