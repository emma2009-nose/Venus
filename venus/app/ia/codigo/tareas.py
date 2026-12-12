"""Clasificación compartida de tareas para agentes y chat."""
import re

_VISUAL = re.compile(
    r"(abre|abrir|cierra|cerrar|ventana|pantalla|mouse|rat[oó]n|clic|click|"
    r"bot[oó]n|juego|launcher|aplicaci[oó]n|selecciona|arrastra|"
    r"visi[oó]n|mira la pantalla|mira esto|mira lo que|"
    r"interfaz|men[uú]|di[aá]logo|imagen|foto|captura)", re.IGNORECASE)

_TERMINAL = re.compile(
    r"(terminal|comando|ejecut|corre |script|git |pip |apt |instala|"
    r"desinstala|archivo|carpeta|mkdir|ls |cat |python |descarga|compila|"
    r"proyecto|borra |elimina|mueve |copia |renombra|encuentra|"
    r"directorio|proceso|/home/|~/|\.py|\.sh)", re.IGNORECASE)


def EsTareaVisual(Texto):
    return bool(_VISUAL.search(Texto or ""))


def EsTareaTerminal(Texto):
    return bool(_TERMINAL.search(Texto or ""))


def ClasificarTarea(Texto):
    """Devuelve terminal, visual o hibrida."""
    Visual = EsTareaVisual(Texto)
    Terminal = EsTareaTerminal(Texto)
    if Visual and Terminal:
        return "hibrida"
    if Visual:
        return "visual"
    return "terminal"
