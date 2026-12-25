"""Contexto de calendario para la consola del chat.

La consola no tiene acceso a los archivos del equipo: Venus lee el calendario
real y le pasa un resumen acotado, solo cuando la conversación lo necesita.
"""
import datetime

from .planificacion import EventosParaPrompt, FechaCorta, FechaEspanol
from ia.codigo.promptos import kernel
from .reminders import LeerEventosCalendarioConError
from .times import FormatearHora

DiasPorDefecto = 8  # hoy + los próximos 7 días


def ContextoCalendario(Eventos=None, Ahora=None, Dias=DiasPorDefecto,
                       MaxLineas=120):
    """Devuelve el bloque que se agrega al prompt del chat.

    ``Eventos`` permite inyectar una lista ya leída (útil en pruebas). Si es
    None se relee el calendario en cada llamada.
    """
    Ahora = Ahora or datetime.datetime.now()
    try:
        Dias = max(1, int(Dias or DiasPorDefecto))
    except (TypeError, ValueError):
        Dias = DiasPorDefecto
    Fecha = Ahora.date()
    Hasta = Fecha + datetime.timedelta(days=Dias - 1)
    Error = ""
    if Eventos is None:
        Eventos, Error = LeerEventosCalendarioConError()
    Eventos = list(Eventos or [])
    Cabecera = (
        "[CALENDARIO — CONTEXTO AUTOMÁTICO]\n"
        f"Hoy es {FechaEspanol(Fecha)}; son las "
        f"{FormatearHora(Ahora.strftime('%H:%M'))}.\n"
    )
    if Error:
        return (Cabecera
                + f"No se pudo leer el calendario: {Error}\n"
                + "No inventes eventos. Si te preguntan por su calendario, "
                  "informa que no pudiste consultarlo.\n"
                + "[/CALENDARIO]")
    Detalle = EventosParaPrompt(
        Eventos, Fecha, Hasta, MaxLineas=MaxLineas, ConId=True)
    DiasDespues = Dias - 1
    return (Cabecera
            + f"Eventos de hoy y los próximos {DiasDespues} días "
              f"(hasta el {FechaCorta(Hasta)}):\n"
            + Detalle + "\n"
            + "Estos son los eventos reales del calendario del usuario en "
              "ese rango. No inventes eventos. Si no aparecen, dilo.\n"
            + f"El resumen solo cubre desde {FechaCorta(Fecha)} hasta "
              f"{FechaCorta(Hasta)}; si te preguntan por una fecha fuera de "
              "ese rango, dilo.\n"
            + "[/CALENDARIO]")


def ReglasCalendario():
    """Instrucciones confiables de calendario, cargadas de la ruta oficial."""
    return kernel.Compilar("calendario.reglas").Texto
