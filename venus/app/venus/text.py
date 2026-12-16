import json
import re
from pathlib import Path

from docx import Document

from . import state
from .config import LargoMaxNombre, NombrePredeterminado

EtiquetaTurno = re.compile(r"^(User|Venus|Sistema): ", re.MULTILINE)
EtiquetaAdjunto = re.compile(
    r"^\[\[VENUS_ADJUNTO:(.*?)\]\][ \t]*$", re.MULTILINE)
EtiquetaImagen = re.compile(r"\[imagen:\s*([^\]\n]+?)\s*\]", re.IGNORECASE)

EtiquetaRespuesta = re.compile(
    r"^[ \t]*(?:[#>*_\-]+[ \t]*)?"
    r"(?:M[EÉ]TODO(?:\s+USADO)?|SEGURIDAD|SEM[AÁ]FORO|CLASIFICACI[OÓ]N)"
    r"[ \t]*:[^\n]*$",
    re.IGNORECASE,
)

LineaClasificacion = re.compile(
    r"\n?[ \t]*SEGURIDAD:[ \t]*([^|\n]+?)[ \t]*\|[ \t]*M[EÉ]TODO:[ \t]*([^\n]+?)[ \t]*\Z",
    re.IGNORECASE,
)


_CercaCodigo = re.compile(r"^\s*(```+|~~~+)")
_CodigoEnLinea = re.compile(r"(`[^`\n]*`)")


def _LimpiarProsa(Linea):
    """Quita decorado Markdown de una línea que no es código."""
    Linea = re.sub(r"^\s{0,3}#{1,6}\s*", "", Linea)
    Linea = re.sub(r"^\s*>\s?", "", Linea)
    Linea = re.sub(r"\*\*(?=\S)(.+?)(?<=\S)\*\*", r"\1", Linea)
    Linea = re.sub(r"~~(?=\S)(.+?)(?<=\S)~~", r"\1", Linea)

    def _Enfasis(M):
        Contenido = M.group(1)
        # No tocar identificadores tipo __init__, __name__ o __main__.
        if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", Contenido):
            return M.group(0)
        return Contenido

    return re.sub(r"(?<!\w)__(?=\S)(.+?)(?<=\S)__(?!\w)", _Enfasis, Linea)


def LimpiarDecorado(Texto):
    """Quita decorado Markdown sin tocar bloques ni fragmentos de código."""
    if not Texto:
        return Texto
    Salida = []
    EnCodigo = False
    for Linea in Texto.splitlines():
        if _CercaCodigo.match(Linea):
            EnCodigo = not EnCodigo
            Salida.append(Linea)
            continue
        if EnCodigo:
            Salida.append(Linea)
            continue
        # Proteger `código en línea` mientras se limpia la prosa.
        Partes = _CodigoEnLinea.split(Linea)
        for Indice in range(0, len(Partes), 2):
            Partes[Indice] = _LimpiarProsa(Partes[Indice])
        for Indice in range(1, len(Partes), 2):
            # Quitar solo las comillas; el contenido no se toca.
            Partes[Indice] = Partes[Indice][1:-1]
        Salida.append("".join(Partes))
    return re.sub(r"\n{3,}", "\n\n", "\n".join(Salida)).strip()


_AccionJSON = re.compile(r'\{\s*"accion"\s*:', re.DOTALL)

_CabeceraMd = re.compile(r"^\s{0,3}#{1,6}\s+(.*?)\s*#*\s*$")
_ComillaMd = re.compile(r"^\s*>\s?")
_ListaMd = re.compile(r"^\s*(?:[-*+•]|\d+[.)])\s+")
_FragmentoMd = re.compile(r"\*\*(.+?)\*\*|`([^`\n]+)`")
_TachadoMd = re.compile(r"~~(.+?)~~")


def SegmentosFormato(Texto):
    """Divide una respuesta en (texto, estilos) para pintarla en la consola.

    Estilos posibles: "titulo", "negrita", "codigo", "codigo_linea" y "lista".
    Mantiene párrafos y saltos de línea, y retira los marcadores Markdown.
    Los bloques de código no se interpretan por dentro.
    """
    if not Texto:
        return []
    # Una línea en blanco antes de una lista o de una cabecera sobra: acerca
    # el título a su lista y evita huecos dobles en listas sueltas.
    Lineas = Texto.splitlines()
    Limpias = []
    for Indice, Linea in enumerate(Lineas):
        if not Linea.strip():
            Siguiente = Indice + 1
            while Siguiente < len(Lineas) and not Lineas[Siguiente].strip():
                Siguiente += 1
            Despues = Lineas[Siguiente] if Siguiente < len(Lineas) else ""
            if _ListaMd.match(Despues) or _CabeceraMd.match(Despues):
                continue
        Limpias.append(Linea)
    Salida = []
    EnCodigo = False
    for Linea in Limpias:
        if _CercaCodigo.match(Linea):
            EnCodigo = not EnCodigo
            continue
        if EnCodigo:
            Salida.append((Linea + "\n", ("codigo",)))
            continue
        Estilos = ()
        Cabecera = _CabeceraMd.match(Linea)
        if Cabecera:
            Linea = Cabecera.group(1)
            Estilos = ("titulo",)
        else:
            Linea = _ComillaMd.sub("", Linea, count=1)
            if _ListaMd.match(Linea):
                Estilos = ("lista",)
            Linea = _TachadoMd.sub(r"\1", Linea)
        Pos = 0
        for Match in _FragmentoMd.finditer(Linea):
            if Match.start() > Pos:
                Salida.append((Linea[Pos:Match.start()], Estilos))
            if Match.group(1) is not None:
                Salida.append((Match.group(1), Estilos + ("negrita",)))
            else:
                Salida.append((Match.group(2), Estilos + ("codigo_linea",)))
            Pos = Match.end()
        if Pos < len(Linea):
            Salida.append((Linea[Pos:], Estilos))
        Salida.append(("\n", ()))
    return Salida


def _FinDelObjeto(Texto, Inicio):
    """Índice (exclusivo) donde cierra la llave que abre en Inicio, o None."""
    Profundidad = 0
    EnCadena = False
    Escape = False
    for Indice in range(Inicio, len(Texto)):
        Caracter = Texto[Indice]
        if EnCadena:
            if Escape:
                Escape = False
            elif Caracter == "\\":
                Escape = True
            elif Caracter == '"':
                EnCadena = False
            continue
        if Caracter == '"':
            EnCadena = True
        elif Caracter == "{":
            Profundidad += 1
        elif Caracter == "}":
            Profundidad -= 1
            if Profundidad == 0:
                return Indice + 1
    return None


def TieneAccionJSON(Texto):
    """True si el texto contiene un objeto de acción del agente."""
    return bool(_AccionJSON.search(Texto or ""))


_BloqueAccionesCalendario = re.compile(
    r"(\[ACCIONES_CALENDARIO\].*?(?:\[/ACCIONES_CALENDARIO\]|\Z))",
    re.IGNORECASE | re.DOTALL,
)


def _QuitarAccionesJSONSimple(Texto):
    if not Texto:
        return Texto
    while True:
        Coincidencia = _AccionJSON.search(Texto)
        if Coincidencia is None:
            break
        Inicio = Coincidencia.start()
        Fin = _FinDelObjeto(Texto, Inicio)
        if Fin is None:
            Texto = Texto[:Inicio].rstrip()
            break
        Texto = (Texto[:Inicio] + Texto[Fin:]).strip()
    return Texto


def QuitarAccionesJSON(Texto):
    """Quita los objetos JSON de acción del agente que se filtran al chat.

    En algunos modos el modelo devuelve {"accion": ...} como texto. Eso es
    una orden interna, no una respuesta: el usuario nunca debe verla. El
    bloque de acciones del calendario está marcado y lo procesa la consola
    del chat; aquí se conserva intacto.
    """
    if not Texto:
        return Texto
    if not _BloqueAccionesCalendario.search(Texto):
        return _QuitarAccionesJSONSimple(Texto)
    Partes = _BloqueAccionesCalendario.split(Texto)
    for Indice in range(0, len(Partes), 2):
        Partes[Indice] = _QuitarAccionesJSONSimple(Partes[Indice])
    return "".join(Partes)


def LimpiarEtiquetas(Texto):
    """Quita lineas tipo 'Método: ...' o 'Seguridad: ...' de un mensaje."""
    if not Texto:
        return Texto
    Lineas = [Linea for Linea in Texto.splitlines() if not EtiquetaRespuesta.match(Linea)]
    Texto = re.sub(r"\n{3,}", "\n\n", "\n".join(Lineas)).strip()
    return QuitarAccionesJSON(Texto)


def SepararClasificacion(Texto):
    """Separa la ultima linea 'SEGURIDAD: x | METODO: y' del resto del texto."""
    Coincidencia = LineaClasificacion.search((Texto or "").rstrip())
    if not Coincidencia:
        return Texto, None, None
    return (Texto[:Coincidencia.start()].rstrip(),
            Coincidencia.group(1).strip().lower(),
            Coincidencia.group(2).strip())


def LimpiarRespuesta(Texto):
    """Deja la respuesta como debe verla el usuario (sin etiquetas internas)."""
    if not Texto:
        return Texto
    Texto, _Seguridad, _Metodo = SepararClasificacion(Texto)
    return LimpiarEtiquetas(Texto)


def LeerTextoArchivo(Ruta):
    Ruta = Path(Ruta)
    Sufijo = Ruta.suffix.lower()
    if Sufijo == ".txt":
        return Ruta.read_text(encoding="utf-8")
    if Sufijo == ".docx":
        Doc = Document(Ruta)
        return "\n".join(P.text for P in Doc.paragraphs)
    if Sufijo in (".md", ".csv", ".json"):
        return Ruta.read_text(encoding="utf-8", errors="replace")
    if Sufijo == ".mm":
        from .rag import TextoMm
        return TextoMm(Ruta)
    raise ValueError("Formato no soportado.")


def LimpiarComando(Texto):
    for Caracter in '&|<>^%"\r\n':
        Texto = Texto.replace(Caracter, " ")
    return " ".join(Texto.split())


def LimpiarNombre(Texto):
    return re.sub(r"\s+", " ", Texto or "").strip()[:LargoMaxNombre]


def NombreCortoManual(Titulo):
    """Devuelve solo el nombre de la herramienta de un manual.

    Ejemplos:
      "NMAP - GUÍA RÁPIDA COMPLETA Y EXPLICADA" -> "NMAP"
      "MANUAL DE HYDRA — PARTE 1"               -> "HYDRA"
      "TIPO LIBRO PYTHON"                       -> "PYTHON"
      "HYDRA GUIA RAPIDA DE REFERENCIA"          -> "HYDRA"
    """
    Nombre = re.sub(r"\.(txt|docx)$", "", (Titulo or "").strip(), flags=re.IGNORECASE)
    Nombre = re.sub(r"^\[IA\]\s*", "", Nombre, flags=re.IGNORECASE)
    for Separador in (" — ", " – ", " - ", " | ", ": "):
        if Separador in Nombre:
            Nombre = Nombre.split(Separador, 1)[0]
            break
    Nombre = re.sub(
        r"^(?:MANUAL(?:\s+DE)?|GU[IÍ]A|LIBRO|TIPO\s+LIBRO)\s+",
        "", Nombre, flags=re.IGNORECASE,
    )
    Nombre = re.split(
        r"\s+(?:GU[IÍ]A|MANUAL|LIBRO)\b", Nombre, maxsplit=1, flags=re.IGNORECASE
    )[0]
    Nombre = re.sub(r"\s*\(\d+\)\s*$", "", Nombre)
    Nombre = re.sub(r"\s+", " ", Nombre).strip(" ._-")
    return Nombre or "Manual"


def EtiquetaUsuario():
    return state.NombreUsuario if state.NombreUsuario != NombrePredeterminado else "User"


def _QuitarAdjuntos(Texto):
    Adjuntos = []

    def _Guardar(Marca):
        try:
            Datos = json.loads(Marca.group(1))
        except (TypeError, ValueError):
            return ""
        if isinstance(Datos, dict):
            Adjuntos.append(Datos)
        return ""

    return EtiquetaAdjunto.sub(_Guardar, Texto).strip(), Adjuntos


def ParsearHistorial(Contenido):
    Marcas = list(EtiquetaTurno.finditer(Contenido))
    Turnos = []
    for Indice, Marca in enumerate(Marcas):
        Fin = Marcas[Indice + 1].start() if Indice + 1 < len(Marcas) else len(Contenido)
        Texto, Adjuntos = _QuitarAdjuntos(Contenido[Marca.end():Fin])
        if Marca.group(1) == "Sistema" or not Texto:
            continue
        Rol = "user" if Marca.group(1) == "User" else "assistant"
        if Turnos and Turnos[-1][0] == Rol:
            Turnos[-1][1] += "\n\n" + Texto
            if Adjuntos:
                Turnos[-1][2].extend(Adjuntos)
        else:
            Turnos.append([Rol, Texto, list(Adjuntos)])
    while Turnos and Turnos[0][0] != "user":
        Turnos.pop(0)
    Salida = []
    for Rol, TextoTurno, Adjuntos in Turnos:
        Turno = {"role": Rol, "content": TextoTurno}
        if Adjuntos:
            Turno["adjuntos"] = Adjuntos
        Salida.append(Turno)
    return Salida