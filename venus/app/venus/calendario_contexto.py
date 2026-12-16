"""Contexto de calendario para la consola del chat.

La consola no tiene acceso a los archivos del equipo: Venus lee el calendario
real y le pasa un resumen acotado, solo cuando la conversación lo necesita.
"""
import datetime

from .planificacion import EventosParaPrompt, FechaCorta, FechaEspanol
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
            + "Usa únicamente estos eventos para responder sobre el "
              "calendario del usuario.\n"
            + "Este resumen ya fue leído por Venus: no necesitas acceso a "
              "archivos ni manuales y no debes responder que no tienes "
              "acceso al calendario.\n"
            + f"Si te preguntan por una fecha fuera de este rango, aclara "
              f"que solo puedes ver desde {FechaCorta(Fecha)} hasta "
              f"{FechaCorta(Hasta)}.\n"
            + "Si no aparecen eventos, dilo. No inventes eventos. No "
              "modifiques el calendario por tu cuenta: para cambios usa el "
              "bloque de acciones y la app te pedirá confirmación.\n"
            + "ACCIONES DE CALENDARIO (solo si el usuario pide crear, "
              "cambiar, mover o borrar eventos)\n"
            + "Si el usuario pide un cambio, además de tu respuesta incluye "
              "un único bloque con este formato exacto:\n"
            + "[ACCIONES_CALENDARIO]\n"
            + '{"acciones":['
              '{"accion":"crear","fecha":"YYYY-MM-DD","inicio":"HH:MM",'
              '"fin":"HH:MM","titulo":"...","nota":"","alarma":false},'
              '{"accion":"editar","id":"ID","cambios":{"fecha":"YYYY-MM-DD",'
              '"inicio":"HH:MM","fin":"HH:MM","titulo":"...","nota":"...",'
              '"alarma":false}},'
              '{"accion":"borrar","id":"ID"}'
              ']}\n'
            + "[/ACCIONES_CALENDARIO]\n"
            + "Usa los ids que aparecen entre corchetes en los eventos. "
              "No inventes ids. Para editar o borrar solo puedes usar "
              "eventos de la lista; si no aparece, pregunta.\n"
            + "Las horas pueden ir como 6:30 pm o 18:30. Inicio y fin "
              "vacíos = todo el día; fin vacío = solo hora de inicio.\n"
            + "Sí puedes proponer cambios en el calendario con este bloque; "
              "la app pedirá confirmación al usuario. No digas que no tienes "
              "herramientas para modificar el calendario.\n"
            + "No afirmes que ya lo hiciste: la app mostrará una "
              "confirmación al usuario y aplicará el cambio después.\n"
            + "No uses recurrencias: por ahora solo eventos individuales.\n"
            + "No incluyas este bloque si solo te preguntan o si no tienes "
              "suficiente información; en ese caso, pregunta.\n"
            + "[/CALENDARIO]")
