"""Acciones de calendario propuestas por la consola del chat.

La IA solo propone; la app valida, muestra una confirmación y recién
entonces modifica el archivo del calendario.
"""
import datetime
import json
import re
import unicodedata
import uuid

from .planificacion import FechaCorta, FechaEspanol
from .reminders import (GuardarEventosCalendario,
                        LeerEventosCalendarioConError, TieneAlarma)
from .times import FormatearHora, FormatearRango, NormalizarHora


class ErrorCalendario(Exception):
    """Error visible para el usuario al proponer o aplicar un cambio."""


_MARCA_INICIO = "[ACCIONES_CALENDARIO]"
_MARCA_FIN = "[/ACCIONES_CALENDARIO]"
_RE_BLOQUE = re.compile(
    r"(?:```(?:json)?\s*)?\[ACCIONES_CALENDARIO\](.*?)"
    r"\[/ACCIONES_CALENDARIO\](?:\s*```)?",
    re.IGNORECASE | re.DOTALL,
)

_TIPOS = {
    "crear": "crear", "agregar": "crear", "anadir": "crear",
    "nuevo": "crear", "nueva": "crear", "add": "crear", "create": "crear",
    "editar": "editar", "cambiar": "editar", "modificar": "editar",
    "mover": "editar", "actualizar": "editar", "update": "editar",
    "edit": "editar", "move": "editar",
    "borrar": "borrar", "eliminar": "borrar", "quitar": "borrar",
    "delete": "borrar", "remove": "borrar",
}

_CLAVES_CAMBIO = {
    "fecha": "fecha", "date": "fecha",
    "inicio": "inicio", "hora": "inicio", "start": "inicio",
    "fin": "fin", "hora_fin": "fin", "end": "fin",
    "titulo": "titulo", "title": "titulo",
    "nota": "nota", "note": "nota",
    "alarma": "alarma", "alarm": "alarma",
}


def _SinAcentos(Texto):
    return "".join(
        C for C in unicodedata.normalize("NFKD", str(Texto or ""))
        if not unicodedata.combining(C)
    ).lower().strip()


def _QuitarCercas(Texto):
    Texto = str(Texto or "").strip()
    if Texto.startswith("```"):
        Texto = re.sub(r"^```[A-Za-z0-9_-]*\s*", "", Texto)
        Texto = re.sub(r"\s*```$", "", Texto)
    return Texto.strip()


def _AccionesDeJson(Bruto):
    Try = _QuitarCercas(Bruto)
    try:
        Datos = json.loads(Try)
    except ValueError as E:
        raise ValueError("JSON inválido") from E
    if isinstance(Datos, dict):
        Lista = Datos.get("acciones")
    elif isinstance(Datos, list):
        Lista = Datos
    else:
        Lista = None
    if not isinstance(Lista, list):
        raise ValueError("falta la lista de acciones")
    if any(not isinstance(A, dict) for A in Lista):
        raise ValueError("cada acción debe ser un objeto")
    return Lista


def SepararAcciones(Texto):
    """Separa el bloque de acciones del texto visible de la respuesta.

    Devuelve ``(texto_visible, acciones, error)``. El bloque nunca se muestra.
    """
    if not isinstance(Texto, str) or not Texto:
        return (Texto or "", [], "")
    Coincidencias = list(_RE_BLOQUE.finditer(Texto))
    if not Coincidencias:
        if _MARCA_INICIO in Texto:
            return (Texto.split(_MARCA_INICIO, 1)[0].strip(), [],
                    "La IA dejó un bloque de acciones incompleto; no se "
                    "aplicó nada.")
        return (Texto, [], "")
    Acciones = []
    Error = ""
    for Coincidencia in Coincidencias:
        try:
            Acciones.extend(_AccionesDeJson(Coincidencia.group(1)))
        except ValueError:
            Error = ("La IA propuso un cambio, pero el bloque de acciones "
                     "no se pudo interpretar. No se aplicó nada.")
    Limpio = _RE_BLOQUE.sub("", Texto)
    Limpio = re.sub(r"```(?:json)?\s*```", "", Limpio,
                    flags=re.IGNORECASE | re.DOTALL)
    if _MARCA_INICIO in Limpio:
        Limpio = Limpio.split(_MARCA_INICIO, 1)[0]
        if not Error:
            Error = ("La IA dejó un bloque de acciones incompleto; no se "
                     "aplicó nada.")
    Limpio = re.sub(r"\n{3,}", "\n\n", Limpio).strip()
    if Error:
        Acciones = []
    return (Limpio, Acciones, Error)


def _Campo(Datos, *Claves):
    for Clave in Claves:
        if Clave in Datos:
            return Datos.get(Clave)
    return None


def _Tipo(Valor):
    Clave = _SinAcentos(Valor)
    if not Clave:
        raise ErrorCalendario("Una de las acciones no indica qué hacer.")
    Tipo = _TIPOS.get(Clave)
    if Tipo is None:
        raise ErrorCalendario(f"No reconozco la acción «{Valor}».")
    return Tipo


def _Fecha(Valor, Campo="fecha"):
    if isinstance(Valor, datetime.datetime):
        return Valor.date()
    if isinstance(Valor, datetime.date):
        return Valor
    try:
        return datetime.date.fromisoformat(str(Valor or "").strip())
    except ValueError:
        raise ErrorCalendario(
            f"La {Campo} no es válida: «{Valor}». Usa YYYY-MM-DD.")


def _Hora(Valor, Campo):
    if Valor in (None, ""):
        return "", None
    try:
        Minutos, Normal = NormalizarHora(Valor)
    except ValueError:
        raise ErrorCalendario(
            f"La hora de {Campo} no es válida: «{Valor}». Usa 6:30 pm "
            "o 18:30.")
    return Normal, Minutos


def _Booleano(Valor, Campo):
    if isinstance(Valor, bool):
        return Valor
    if isinstance(Valor, (int, float)):
        return bool(Valor)
    Normal = _SinAcentos(Valor)
    if Normal in ("true", "1", "si", "yes", "on", "verdadero"):
        return True
    if Normal in ("false", "0", "no", "off", "falso"):
        return False
    raise ErrorCalendario(f"El valor de {Campo} no es sí o no: «{Valor}».")


def _Titulo(Valor):
    Titulo = " ".join(str(Valor or "").split())
    if not Titulo:
        raise ErrorCalendario("Falta el título del evento.")
    return Titulo[:120]


def _Nota(Valor):
    return str(Valor or "").strip()


def _Horario(Evento):
    Hora = str(Evento.get("hora", "") or "")
    Fin = str(Evento.get("hora_fin", "") or "")
    if Hora and Fin:
        try:
            return FormatearRango(Hora, Fin)
        except ValueError:
            return f"{Hora}–{Fin}"
    if Hora:
        try:
            return FormatearHora(Hora)
        except ValueError:
            return Hora
    return "todo el día"


def _AvisoAlarma(Evento):
    return " con alarma" if TieneAlarma(Evento) else ""


def _DescripcionCrear(Evento):
    Fecha = datetime.date.fromisoformat(Evento["fecha"])
    return (f"Crear «{Evento['titulo']}» el {FechaEspanol(Fecha)} "
            f"({_Horario(Evento)}){_AvisoAlarma(Evento)}.")


def _DescripcionBorrar(Evento):
    Fecha = datetime.date.fromisoformat(Evento["fecha"])
    return (f"Borrar «{Evento['titulo']}» del {FechaEspanol(Fecha)} "
            f"({_Horario(Evento)}).")


def _MismoEvento(A, B):
    return (
        str(A.get("fecha", "")) == str(B.get("fecha", ""))
        and _SinAcentos(A.get("titulo", "")) == _SinAcentos(B.get("titulo", ""))
        and str(A.get("hora", "") or "") == str(B.get("hora", "") or "")
        and str(A.get("hora_fin", "") or "") == str(B.get("hora_fin", "") or "")
    )


def _Intervalo(Evento):
    Hora = str(Evento.get("hora", "") or "")
    if not Hora:
        return None
    try:
        Inicio = NormalizarHora(Hora)[0]
    except ValueError:
        return None
    Fin = str(Evento.get("hora_fin", "") or "")
    try:
        Termina = NormalizarHora(Fin)[0] if Fin else Inicio + 60
    except ValueError:
        Termina = Inicio + 60
    if Termina <= Inicio:
        Termina = Inicio + 60
    return Inicio, Termina


def _Solapamientos(Evento, Eventos):
    Propio = _Intervalo(Evento)
    if Propio is None or not Evento.get("fecha"):
        return []
    Avisos = []
    for Otro in Eventos:
        if str(Otro.get("id")) == str(Evento.get("id")):
            continue
        if str(Otro.get("fecha", "")) != str(Evento.get("fecha", "")):
            continue
        Intervalo = _Intervalo(Otro)
        if Intervalo is None:
            continue
        if Propio[0] < Intervalo[1] and Intervalo[0] < Propio[1]:
            Avisos.append(
                f"Se solapa con «{Otro.get('titulo', 'Sin título')}» "
                f"({_Horario(Otro)}).")
    return Avisos


def _BuscarEvento(Eventos, Datos):
    Id = _Campo(Datos, "id", "evento_id")
    if Id not in (None, ""):
        Clave = str(Id).strip()
        Encontrados = [
            (I, E) for I, E in enumerate(Eventos)
            if str(E.get("id")) == Clave
        ]
        if len(Encontrados) == 1:
            return Encontrados[0]
        if not Encontrados:
            raise ErrorCalendario(f"No encontré el evento con id «{Clave}».")
        raise ErrorCalendario(f"Hay más de un evento con id «{Clave}».")
    Fecha = _Campo(Datos, "fecha", "date")
    Titulo = _Campo(Datos, "titulo", "title")
    Inicio = _Campo(Datos, "inicio", "hora", "start")
    if Fecha in (None, "") and Titulo in (None, "") and Inicio in (None, ""):
        raise ErrorCalendario(
            "Falta el id del evento que quieres editar o borrar.")
    FechaValor = _Fecha(Fecha).isoformat() if Fecha not in (None, "") else None
    TituloValor = _SinAcentos(Titulo) if Titulo not in (None, "") else None
    InicioValor = _Hora(Inicio, "inicio")[0] if Inicio not in (None, "") else None
    Encontrados = []
    for I, Evento in enumerate(Eventos):
        if FechaValor is not None and str(Evento.get("fecha", "")) != FechaValor:
            continue
        if TituloValor is not None and _SinAcentos(
                Evento.get("titulo", "")) != TituloValor:
            continue
        if InicioValor is not None and str(
                Evento.get("hora", "") or "") != InicioValor:
            continue
        Encontrados.append((I, Evento))
    if len(Encontrados) == 1:
        return Encontrados[0]
    if not Encontrados:
        raise ErrorCalendario("No encontré un evento que coincida.")
    raise ErrorCalendario(
        "Hay más de un evento que coincide; usa el id que aparece en el "
        "contexto.")


def _CambiosDeEdicion(Datos):
    Crudos = Datos.get("cambios")
    if Crudos is None:
        Crudos = {K: V for K, V in Datos.items()
                  if K not in ("accion", "action", "tipo", "id", "evento_id")}
    elif not isinstance(Crudos, dict):
        raise ErrorCalendario("Los cambios de una edición deben ser un objeto.")
    Cambios = {}
    for Clave, Valor in Crudos.items():
        Destino = _CLAVES_CAMBIO.get(_SinAcentos(Clave))
        if Destino:
            Cambios[Destino] = Valor
    if not Cambios:
        raise ErrorCalendario("La edición no indica qué cambiar.")
    return Cambios


def _Crear(Datos, Eventos):
    Fecha = _Fecha(_Campo(Datos, "fecha", "date"))
    Titulo = _Titulo(_Campo(Datos, "titulo", "title"))
    Nota = _Nota(_Campo(Datos, "nota", "note"))
    Hora, MinInicio = _Hora(_Campo(Datos, "inicio", "hora", "start"), "inicio")
    Fin, MinFin = _Hora(_Campo(Datos, "fin", "hora_fin", "end"), "fin")
    if Fin and not Hora:
        raise ErrorCalendario("Un evento con hora de fin necesita hora de inicio.")
    if MinInicio is not None and MinFin is not None and MinFin <= MinInicio:
        raise ErrorCalendario("El evento termina antes de empezar.")
    Alarma = _Booleano(
        _Campo(Datos, "alarma", "alarm") if any(
            K in Datos for K in ("alarma", "alarm")) else False,
        "alarma")
    Evento = {
        "id": uuid.uuid4().hex,
        "fecha": Fecha.isoformat(),
        "titulo": Titulo,
        "hora": Hora,
        "hora_fin": Fin,
        "nota": Nota,
        "avisado": False,
        "avisado_inicio": False,
        "avisado_fin": False,
        "alarma": Alarma,
        "origen": "chat",
    }
    if any(_MismoEvento(Evento, Existente) for Existente in Eventos):
        raise ErrorCalendario(
            "Ya existe un evento igual: «" + Titulo + "» el "
            + FechaEspanol(Fecha) + ". No lo dupliqué.")
    Avisos = _Solapamientos(Evento, Eventos)
    Eventos.append(Evento)
    return _DescripcionCrear(Evento), Avisos


def _Editar(Datos, Eventos):
    Indice, Antes = _BuscarEvento(Eventos, Datos)
    Cambios = _CambiosDeEdicion(Datos)
    Nuevo = dict(Antes)
    Partes = []

    if "titulo" in Cambios:
        Titulo = _Titulo(Cambios["titulo"])
        if Titulo != str(Antes.get("titulo", "")):
            Partes.append(f"título: «{Antes.get('titulo', '')}» → «{Titulo}»")
        Nuevo["titulo"] = Titulo
    if "nota" in Cambios:
        Nota = _Nota(Cambios["nota"])
        if Nota != str(Antes.get("nota", "")):
            Partes.append("nota actualizada")
        Nuevo["nota"] = Nota
    if "alarma" in Cambios:
        Alarma = _Booleano(Cambios["alarma"], "alarma")
        if bool(TieneAlarma(Antes)) != Alarma:
            Partes.append(
                f"alarma: {'sí' if TieneAlarma(Antes) else 'no'} → "
                f"{'sí' if Alarma else 'no'}")
        Nuevo["alarma"] = Alarma

    FechaAntes = str(Antes.get("fecha", ""))
    FechaNueva = FechaAntes
    if "fecha" in Cambios:
        FechaNueva = _Fecha(Cambios["fecha"]).isoformat()
        if FechaNueva != FechaAntes:
            try:
                FechaVieja = datetime.date.fromisoformat(FechaAntes)
                Partes.append(
                    f"fecha: {FechaCorta(FechaVieja)} → "
                    f"{FechaCorta(datetime.date.fromisoformat(FechaNueva))}")
            except ValueError:
                Partes.append(f"fecha: {FechaAntes} → {FechaNueva}")
        Nuevo["fecha"] = FechaNueva

    TocaHorario = "inicio" in Cambios or "fin" in Cambios
    HoraAntes = str(Antes.get("hora", "") or "")
    FinAntes = str(Antes.get("hora_fin", "") or "")
    HoraNueva, MinInicio = _Hora(
        Cambios.get("inicio") if "inicio" in Cambios else HoraAntes, "inicio")
    FinNueva, MinFin = _Hora(
        Cambios.get("fin") if "fin" in Cambios else FinAntes, "fin")
    if TocaHorario:
        if FinNueva and not HoraNueva:
            raise ErrorCalendario(
                "Un evento con hora de fin necesita hora de inicio.")
        if MinInicio is not None and MinFin is not None and MinFin <= MinInicio:
            raise ErrorCalendario("El evento termina antes de empezar.")
        Nuevo["hora"] = HoraNueva
        Nuevo["hora_fin"] = FinNueva
        if HoraNueva != HoraAntes or FinNueva != FinAntes:
            Partes.append(
                f"horario: {_Horario(Antes)} → {_Horario(Nuevo)}")

    CambioHorario = (
        str(Nuevo.get("fecha", "")) != FechaAntes
        or str(Nuevo.get("hora", "") or "") != HoraAntes
        or str(Nuevo.get("hora_fin", "") or "") != FinAntes)
    if CambioHorario:
        Nuevo["avisado"] = False
        Nuevo["avisado_inicio"] = False
        Nuevo["avisado_fin"] = False
    if not Partes:
        raise ErrorCalendario("La edición no cambia ningún dato del evento.")

    Eventos[Indice] = Nuevo
    Avisos = []
    if CambioHorario:
        Avisos = _Solapamientos(Nuevo, Eventos)
    return (f"Editar «{Antes.get('titulo', '')}»: " + "; ".join(Partes) + "."), Avisos


def _Borrar(Datos, Eventos):
    Indice, Evento = _BuscarEvento(Eventos, Datos)
    del Eventos[Indice]
    return _DescripcionBorrar(Evento), []


def PrepararAcciones(Acciones, Eventos):
    """Valida las acciones y devuelve el calendario resultante sin guardarlo."""
    if not isinstance(Acciones, list) or not Acciones:
        raise ErrorCalendario("No hay cambios de calendario para aplicar.")
    Lista = [dict(E) for E in (Eventos or []) if isinstance(E, dict)]
    Descripciones = []
    Avisos = []
    for Dato in Acciones:
        if not isinstance(Dato, dict):
            raise ErrorCalendario("Una de las acciones no tiene el formato pedido.")
        Tipo = _Tipo(_Campo(Dato, "accion", "action", "tipo"))
        if Tipo == "crear":
            Descripcion, NuevosAvisos = _Crear(Dato, Lista)
        elif Tipo == "editar":
            Descripcion, NuevosAvisos = _Editar(Dato, Lista)
        else:
            Descripcion, NuevosAvisos = _Borrar(Dato, Lista)
        Descripciones.append(Descripcion)
        for Aviso in NuevosAvisos:
            if Aviso not in Avisos:
                Avisos.append(Aviso)
    return {
        "eventos": Lista,
        "operaciones": Descripciones,
        "avisos": Avisos,
        "resumen": "\n".join("- " + D for D in Descripciones),
    }


def _LeerCalendario():
    Eventos, Error = LeerEventosCalendarioConError()
    if Error:
        raise ErrorCalendario(Error)
    return Eventos


def PrevisualizarAcciones(Acciones, Eventos=None):
    if Eventos is None:
        Eventos = _LeerCalendario()
    return PrepararAcciones(Acciones, Eventos)


def AplicarAcciones(Acciones):
    """Relee, valida, aplica y guarda; devuelve el resultado de la operación."""
    Resultado = PrepararAcciones(Acciones, _LeerCalendario())
    if not GuardarEventosCalendario(Resultado["eventos"]):
        raise ErrorCalendario("No pude guardar los cambios en el calendario.")
    return Resultado
