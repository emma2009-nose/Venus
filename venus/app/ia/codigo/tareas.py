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


#: Pistas de una tarea de investigación/búsqueda (no cualquier "busca" de
#: archivos). Se usa para decidir si el modo normal carga la capa BuscarInfo.
_INVESTIGACION = re.compile(
    r"(investiga|investigaci[oó]n|investigar|"
    r"busca(r)?\s+(informaci[oó]n|datos|fuentes|referencias|evidencia|noticias)|"
    r"b[uú]scame\s+(informaci[oó]n|datos|fuentes|referencias)|"
    r"fuentes\s+(confiables|primarias|oficiales|de informaci[oó]n)|"
    r"bibliograf[ií]a|referencias\s+bibliogr[aá]ficas|"
    r"citas?\s+(bibliogr[aá]ficas|de fuentes|de referencias)|"
    r"evidencia\s+(cient[ií]fica|disponible|actual)|"
    r"estudios?\s+(recientes?|cient[ií]ficos?|de mercado)|"
    r"an[aá]lisis\s+(de mercado|comparativo|de datos|de la situaci[oó]n)|"
    r"noticias|actualidad|de [uú]ltima hora|"
    r"estad[ií]sticas|datos\s+(actuales|recientes|oficiales)|"
    r"documentaci[oó]n\s+(oficial|t[eé]cnica)|"
    r"informe\s+(de|sobre)\s+(investigaci[oó]n|mercado|tendencias)|"
    r"qu[eé]\s+se\s+sabe\s+de|"
    r"revisi[oó]n\s+(de|sistem[aá]tica\s+de)\s+la\s+literatura|"
    r"d[oó]nde\s+puedo\s+encontrar\s+(informaci[oó]n|datos|fuentes))",
    re.IGNORECASE,
)


def EsTareaInvestigacion(Texto):
    """True si el texto pide investigar/buscar información con fuentes."""
    return bool(_INVESTIGACION.search(Texto or ""))
