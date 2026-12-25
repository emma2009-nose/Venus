from pathlib import Path

_RUTA = (Path(__file__).resolve().parent.parent / "prompts"
         / "activables" / "ingles.txt")
_RESPALDO = (
    "Responde en spanglish progresivo. Todo lo que escribas en inglés debe ir "
    "en **negrita**; el español no lleva negrita."
)
_REGLAS_NIVEL = {
    1: ("NIVEL 1 (~15 % inglés): SOLO conectores, preposiciones, artículos y "
        "conjunciones. NO traduzcas verbos, sustantivos, adjetivos, "
        "ingredientes, pasos ni frases completas; todo lo demás queda en "
        "español. No uses dos o más palabras seguidas en inglés. "
        "Ej.: de → **of/from**, porque → **because**, y → **and**, "
        "pero → **but**, en → **in/on/at**, si → **if**."),
    2: ("NIVEL 2 (~40 % inglés): conectores del nivel 1 + palabras cotidianas "
        "y frecuentes, SIEMPRE sueltas. Debe notarse el salto respecto al "
        "nivel 1: usa muchas palabras inglesas sueltas (aprox. 4 de cada 10) "
        "y no te quedes solo en conectores. Conserva el español como base; "
        "nunca uses dos o más palabras seguidas en inglés, ni frases, ni "
        "oraciones, ni párrafos. NO traduzcas explicaciones ni todo el texto. "
        "Ej.: hola → **hello**, café → **coffee**, azúcar → **sugar**, "
        "cocina → **kitchen**, quiero → **want**, rápido → **fast**."),
    3: ("NIVEL 3 (~50 % inglés): conectores + palabras del nivel 2 + algunas "
        "frases cortas (2 a 4 palabras) y expresiones sencillas, de forma "
        "ocasional. Debe notarse el salto respecto al nivel 2: ya no son solo "
        "palabras sueltas, pero tampoco es el nivel 4. El español sigue "
        "presente, pero el inglés debe acercarse a la mitad (aprox. 5 de "
        "cada 10 palabras) y usar varias frases cortas; no te quedes solo en "
        "palabras sueltas. No uses frases largas, oraciones completas ni "
        "párrafos en inglés. Alrededor de ~50 % inglés. "
        "Ej.: **kind of**, **by the way**, **I think**, **a little**."),
    4: ("NIVEL 4 (~70 % inglés; el español queda como minoría, al menos "
        "~30 %): conectores + palabras del nivel 3 + más frases cortas (2 a 6 "
        "palabras), expresiones y phrasal verbs. Debe notarse el salto "
        "respecto al nivel 3: más frases y slang, menos palabras sueltas. "
        "Usa inglés en aproximadamente 7 de cada 10 palabras (70 %); no te "
        "quedes en 50 %. NO es inglés completo: el español no puede "
        "desaparecer, pero no debe "
        "ocupar la mitad del texto; al menos una de cada tres palabras debe "
        "estar en español. No escribas oraciones largas seguidas ni párrafos "
        "enteros en inglés. Ej.: **by the way**, **it makes sense**, "
        "**nice to meet you**, **let me check**."),
}



def TextoIngles(Nivel=1):
    """Contenido activo del prompt de inglés, con el nivel del usuario."""
    try:
        Nivel = max(1, min(4, int(Nivel or 1)))
    except (TypeError, ValueError):
        Nivel = 1
    try:
        Texto = _RUTA.read_text(encoding="utf-8").strip()
    except OSError:
        Texto = _RESPALDO
    Texto = Texto.replace("{nivel_usuario}", str(Nivel or 1))
    return (Texto + f"\n\n[NIVEL ACTIVO: {Nivel}]\n"
            + _REGLAS_NIVEL[Nivel])
