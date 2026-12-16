"""Planificador conversacional de Venus.

La interfaz solo dibuja y maneja la conversación. Este módulo concentra el
contrato con la IA, la validación del horario y la conversión a eventos del
Calendario. No importa Tkinter ni toca la ventana del Calendario.
"""
import calendar
import datetime
import json
import logging
import re
import unicodedata
import uuid

from .adjuntos_planifica import DataUrlImagen, EsImagen
from .times import FormatearHora, FormatearRango, NormalizarHora

Meses = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
         "agosto", "septiembre", "octubre", "noviembre", "diciembre")
Dias = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado",
        "domingo")

MaxBloques = 80
MaxOcurrencias = 2000
MaxPorDia = 32
MaxRepeticiones = 40
DuracionEventoSinFin = 60
MaxTokensPlanifica = 9000
MaxHistorial = 20
Ambitos = ("dia", "semana", "mes")


class ErrorPlanificacion(Exception):
    """Error visible para el usuario durante la planificación."""


def FechaEspanol(Fecha):
    return (f"{Dias[Fecha.weekday()]} {Fecha.day} de "
            f"{Meses[Fecha.month - 1]} de {Fecha.year}")


def FechaCorta(Fecha):
    return f"{Dias[Fecha.weekday()]} {Fecha.day} de {Meses[Fecha.month - 1]}"


def RangoEspanol(Desde, Hasta):
    if Desde == Hasta:
        return FechaEspanol(Desde)
    if Desde.year == Hasta.year and Desde.month == Hasta.month:
        return (f"del {Desde.day} al {Hasta.day} de "
                f"{Meses[Desde.month - 1]} de {Desde.year}")
    if Desde.year == Hasta.year:
        return (f"del {Desde.day} de {Meses[Desde.month - 1]} al "
                f"{Hasta.day} de {Meses[Hasta.month - 1]} de {Desde.year}")
    return (f"del {Desde.day} de {Meses[Desde.month - 1]} de {Desde.year} "
            f"al {Hasta.day} de {Meses[Hasta.month - 1]} de {Hasta.year}")


def FechaMaxima(FechaBase):
    """Último día del mes siguiente: límite seguro para planificar."""
    if FechaBase.month == 12:
        Anio, Mes = FechaBase.year + 1, 1
    else:
        Anio, Mes = FechaBase.year, FechaBase.month + 1
    return datetime.date(Anio, Mes, calendar.monthrange(Anio, Mes)[1])


def _ObjetoBalanceado(Texto, Inicio):
    Profundidad = 0
    EnCadena = False
    Escapado = False
    for Posicion in range(Inicio, len(Texto)):
        Caracter = Texto[Posicion]
        if EnCadena:
            if Escapado:
                Escapado = False
            elif Caracter == "\\":
                Escapado = True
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
                return Texto[Inicio:Posicion + 1]
    return None


def ExtraerJson(Texto):
    """Obtiene el primer objeto JSON válido de una respuesta de IA."""
    Texto = Texto if isinstance(Texto, str) else ""
    Candidatos = []
    for Bloque in re.findall(r"```(?:json)?\s*(.*?)```", Texto,
                              flags=re.DOTALL | re.IGNORECASE):
        Candidatos.append(Bloque.strip())
    Candidatos.append(Texto.strip())
    for Candidato in Candidatos:
        try:
            Datos = json.loads(Candidato)
        except (TypeError, ValueError):
            continue
        if isinstance(Datos, dict):
            return Datos
    for Posicion, Caracter in enumerate(Texto):
        if Caracter != "{":
            continue
        Segmento = _ObjetoBalanceado(Texto, Posicion)
        if not Segmento:
            continue
        try:
            Datos = json.loads(Segmento)
        except (TypeError, ValueError):
            continue
        if isinstance(Datos, dict):
            return Datos
    raise ErrorPlanificacion("La IA no devolvió un JSON válido.")


def _LeerOpciones(Valor):
    if not isinstance(Valor, list):
        return []
    Salida = []
    for Opcion in Valor:
        if not isinstance(Opcion, str):
            continue
        Texto = Opcion.strip()
        if Texto and Texto not in Salida:
            Salida.append(Texto[:80])
        if len(Salida) >= 3:
            break
    return Salida


def _LeerAmbito(Valor):
    if not isinstance(Valor, str):
        return None
    Normal = _SinAcentos(Valor.strip())
    if Normal in ("dia", "día", "hoy"):
        return "dia"
    if Normal in ("semana", "semanal"):
        return "semana"
    if Normal in ("mes", "mensual"):
        return "mes"
    return None


def InterpretarRespuesta(Texto):
    """Valida la forma general de la respuesta de la IA."""
    Datos = ExtraerJson(Texto)
    Mensaje = Datos.get("mensaje")
    if not isinstance(Mensaje, str) or not Mensaje.strip():
        if Datos.get("bloques") or Datos.get("repeticiones"):
            logging.warning("Planifica recibió un plan sin mensaje")
            if _LeerBooleano(Datos.get("reemplazar")):
                Mensaje = ("Listo. Revisé tu rutina y preparé la versión "
                           "completa para reemplazarla.")
            else:
                Mensaje = "Listo. Preparé esta propuesta para tu calendario."
        else:
            raise ErrorPlanificacion("La IA no escribió un mensaje para ti.")
    Bloques = Datos.get("bloques", [])
    if Bloques is None:
        Bloques = []
    if not isinstance(Bloques, list):
        raise ErrorPlanificacion("La lista de bloques no tiene el formato pedido.")
    Repeticiones = Datos.get("repeticiones", [])
    if Repeticiones is None:
        Repeticiones = []
    if not isinstance(Repeticiones, list):
        raise ErrorPlanificacion(
            "La lista de repeticiones no tiene el formato pedido.")
    return {
        "mensaje": Mensaje.strip(),
        "opciones": _LeerOpciones(Datos.get("opciones")),
        "bloques": Bloques,
        "repeticiones": Repeticiones,
        "ambito": _LeerAmbito(Datos.get("ambito")),
        "reemplazar": _LeerBooleano(Datos.get("reemplazar")),
    }


def _LeerHora(Valor, Campo):
    if not isinstance(Valor, str):
        raise ErrorPlanificacion(f"Falta la hora de {Campo} en un bloque.")
    try:
        return NormalizarHora(Valor)
    except ValueError:
        raise ErrorPlanificacion(
            f"La hora de {Campo} no es válida: «{Valor}». Usa, por ejemplo, "
            "6:30 pm o 18:30.")




def _LeerBooleano(Valor):
    if isinstance(Valor, bool):
        return Valor
    if isinstance(Valor, (int, float)):
        return bool(Valor)
    if isinstance(Valor, str):
        return Valor.strip().lower() in ("true", "1", "sí", "si", "yes")
    return False


def _LeerAlarma(Valor, Actividad):
    if isinstance(Valor, bool):
        return Valor
    if isinstance(Valor, (int, float)):
        return bool(Valor)
    if isinstance(Valor, str):
        Normal = Valor.strip().lower()
        if Normal in ("true", "1", "sí", "si", "yes"):
            return True
        if Normal in ("false", "0", "no", "off"):
            return False
    raise ErrorPlanificacion(
        f"El bloque «{Actividad}» no indica si lleva alarma.")


def _HoraDeEvento(Evento):
    """Devuelve (inicio, fin en minutos) de un evento, o None."""
    try:
        Inicio = _LeerHora(Evento.get("hora"), "inicio")[0]
    except ErrorPlanificacion:
        return None
    Fin = Inicio + DuracionEventoSinFin
    try:
        Fin = _LeerHora(Evento.get("hora_fin"), "fin")[0]
    except ErrorPlanificacion:
        pass
    if Fin <= Inicio:
        Fin = Inicio + DuracionEventoSinFin
    return Inicio, Fin


def _MinutosATexto(Minutos):
    Hora, Minuto = divmod(int(Minutos), 60)
    return f"{Hora:02d}:{Minuto:02d}"


_NombresDia = {
    "lunes": 0, "lun": 0,
    "martes": 1, "mar": 1,
    "miercoles": 2, "mie": 2,
    "jueves": 3, "jue": 3,
    "viernes": 4, "vie": 4,
    "sabado": 5, "sab": 5,
    "domingo": 6, "dom": 6,
}


def _SinAcentos(Texto):
    return "".join(
        Caracter for Caracter in unicodedata.normalize("NFKD", Texto)
        if not unicodedata.combining(Caracter)
    ).lower()


def _LeerDias(Valor):
    if isinstance(Valor, str):
        Valor = [Valor]
    if not isinstance(Valor, list) or not Valor:
        raise ErrorPlanificacion("La repetición no indica los días de la semana.")
    Salida = set()
    for Dato in Valor:
        if isinstance(Dato, int) and not isinstance(Dato, bool) and 0 <= Dato <= 6:
            Salida.add(Dato)
            continue
        if not isinstance(Dato, str):
            raise ErrorPlanificacion(f"No reconozco el día «{Dato}».")
        Normal = _SinAcentos(Dato.strip())
        if Normal in ("todos", "todos los dias", "diario", "cada dia"):
            Salida.update(range(7))
            continue
        if Normal not in _NombresDia:
            raise ErrorPlanificacion(f"No reconozco el día «{Dato}».")
        Salida.add(_NombresDia[Normal])
    if not Salida:
        raise ErrorPlanificacion("La repetición no tiene días válidos.")
    return sorted(Salida)


def _LeerFecha(Valor, Campo="fecha"):
    if isinstance(Valor, datetime.datetime):
        return Valor.date()
    if isinstance(Valor, datetime.date):
        return Valor
    if not isinstance(Valor, str):
        raise ErrorPlanificacion(f"Falta {Campo} en la repetición.")
    try:
        return datetime.date.fromisoformat(Valor.strip())
    except ValueError:
        raise ErrorPlanificacion(
            f"{Campo.capitalize()} no tiene el formato YYYY-MM-DD: «{Valor}».")


def _DatosActividad(Crudo):
    if not isinstance(Crudo, dict):
        raise ErrorPlanificacion("Uno de los bloques no tiene el formato pedido.")
    Actividad = Crudo.get("actividad")
    if not isinstance(Actividad, str) or not Actividad.strip():
        raise ErrorPlanificacion("Hay un bloque sin actividad.")
    Actividad = " ".join(Actividad.split())[:120]
    if "alarma" not in Crudo:
        raise ErrorPlanificacion(
            f"El bloque «{Actividad}» no indica si lleva alarma.")
    Alarma = _LeerAlarma(Crudo.get("alarma"), Actividad)
    Inicio, InicioTexto = _LeerHora(Crudo.get("inicio"), "inicio")
    Fin, FinTexto = _LeerHora(Crudo.get("fin"), "fin")
    if Fin <= Inicio:
        raise ErrorPlanificacion(
            f"El bloque «{Actividad}» termina antes de empezar.")
    return {
        "inicio": InicioTexto,
        "fin": FinTexto,
        "actividad": Actividad,
        "alarma": Alarma,
        "_inicio": Inicio,
        "_fin": Fin,
    }


def _NormalizarBloque(Crudo, FechaBase, FechaMax, FechaPorDefecto=None):
    Datos = _DatosActividad(Crudo)
    if "fecha" in Crudo and Crudo.get("fecha") not in (None, ""):
        Fecha = _LeerFecha(Crudo.get("fecha"))
    elif FechaPorDefecto is not None:
        Fecha = FechaPorDefecto
    else:
        raise ErrorPlanificacion("Falta la fecha de un bloque.")
    if Fecha < FechaBase:
        raise ErrorPlanificacion(
            f"No puedo planificar {FechaCorta(Fecha)}: ya pasó.")
    if Fecha > FechaMax:
        raise ErrorPlanificacion(
            f"{FechaCorta(Fecha)} está fuera del rango permitido "
            f"(hasta {FechaCorta(FechaMax)}).")
    return {"fecha": Fecha.isoformat(), **Datos}


def _NormalizarRepeticion(Crudo, FechaBase, FechaMax):
    Datos = _DatosActividad(Crudo)
    Indices = _LeerDias(Crudo.get("dias"))
    Desde = _LeerFecha(Crudo.get("desde"), "desde")
    Hasta = _LeerFecha(Crudo.get("hasta"), "hasta")
    if Desde < FechaBase:
        raise ErrorPlanificacion(
            f"La repetición empieza antes de hoy ({FechaCorta(Desde)}).")
    if Hasta > FechaMax:
        raise ErrorPlanificacion(
            f"La repetición termina fuera del rango permitido "
            f"({FechaCorta(Hasta)}).")
    if Hasta < Desde:
        raise ErrorPlanificacion("La repetición termina antes de empezar.")
    Excepciones = Crudo.get("excepto") or []
    if not isinstance(Excepciones, list):
        raise ErrorPlanificacion(
            "Las excepciones de una repetición deben ser una lista de fechas.")
    Excluidas = set()
    for Valor in Excepciones:
        Excluidas.add(_LeerFecha(Valor, "excepto"))
    Fechas = []
    Fecha = Desde
    while Fecha <= Hasta:
        if Fecha.weekday() in Indices and Fecha not in Excluidas:
            Fechas.append(Fecha)
        Fecha += datetime.timedelta(days=1)
    if not Fechas:
        raise ErrorPlanificacion(
            f"La repetición «{Datos['actividad']}» no cae en ninguna fecha.")
    return {
        **Datos,
        "dias": [Dias[Indice] for Indice in Indices],
        "desde": Desde.isoformat(),
        "hasta": Hasta.isoformat(),
        "excepto": [Fecha.isoformat() for Fecha in sorted(Excluidas)],
        "fechas": [Fecha.isoformat() for Fecha in Fechas],
    }


def ValidarBloques(Bloques, Fecha, Ahora=None, Eventos=None):
    """Valida el horario y lo devuelve ordenado y normalizado.

    La IA propone; esta función es la que decide si el plan se puede mostrar.
    """
    if not isinstance(Bloques, list) or not Bloques:
        raise ErrorPlanificacion("El plan no tiene bloques.")
    if len(Bloques) > MaxBloques:
        raise ErrorPlanificacion(
            f"El plan tiene demasiados bloques (máximo {MaxBloques}).")
    Ahora = Ahora or datetime.datetime.now()
    Normalizados = []
    for Bloque in Bloques:
        if not isinstance(Bloque, dict):
            raise ErrorPlanificacion("Uno de los bloques no tiene el formato pedido.")
        Actividad = Bloque.get("actividad")
        if not isinstance(Actividad, str) or not Actividad.strip():
            raise ErrorPlanificacion("Hay un bloque sin actividad.")
        Actividad = " ".join(Actividad.split())[:120]
        if "alarma" not in Bloque:
            raise ErrorPlanificacion(
                f"El bloque «{Actividad}» no indica si lleva alarma.")
        Alarma = _LeerAlarma(Bloque.get("alarma"), Actividad)
        Inicio, InicioTexto = _LeerHora(Bloque.get("inicio"), "inicio")
        Fin, FinTexto = _LeerHora(Bloque.get("fin"), "fin")
        if Fin <= Inicio:
            raise ErrorPlanificacion(
                f"El bloque «{Actividad}» termina antes de empezar.")
        Normalizados.append({
            "inicio": InicioTexto,
            "fin": FinTexto,
            "actividad": Actividad,
            "alarma": Alarma,
            "_inicio": Inicio,
            "_fin": Fin,
        })
    Normalizados.sort(key=lambda B: (B["_inicio"], B["_fin"]))
    for Anterior, Actual in zip(Normalizados, Normalizados[1:]):
        if Actual["_inicio"] < Anterior["_fin"]:
            raise ErrorPlanificacion(
                "Los bloques «{}» y «{}» se solapan.".format(
                    Anterior["actividad"], Actual["actividad"]))
    if Fecha < Ahora.date():
        raise ErrorPlanificacion("La fecha del plan ya pasó.")
    if Fecha == Ahora.date():
        AhoraMinutos = Ahora.hour * 60 + Ahora.minute + Ahora.second / 60
        for Bloque in Normalizados:
            if Bloque["_inicio"] <= AhoraMinutos:
                raise ErrorPlanificacion(
                    f"El bloque «{Bloque['actividad']}» ya empezó o empezaría "
                    "antes de la hora actual.")
    Ocupados = []
    for Evento in Eventos or []:
        if not isinstance(Evento, dict):
            continue
        if str(Evento.get("fecha", "") or "") != Fecha.isoformat():
            continue
        Intervalo = _HoraDeEvento(Evento)
        if Intervalo is None:
            continue
        Titulo = str(Evento.get("titulo") or "una nota").strip() or "una nota"
        Ocupados.append((Intervalo[0], Intervalo[1], Titulo))
    for Bloque in Normalizados:
        for Inicio, Fin, Titulo in Ocupados:
            if Bloque["_inicio"] < Fin and Inicio < Bloque["_fin"]:
                raise ErrorPlanificacion(
                    f"El bloque «{Bloque['actividad']}» "
                    f"({FormatearRango(Bloque['inicio'], Bloque['fin'])}) "
                    f"se cruza con «{Titulo}».")
    for Bloque in Normalizados:
        Bloque.pop("_inicio", None)
        Bloque.pop("_fin", None)
    return Normalizados


def ValidarPlan(Bloques, Repeticiones, FechaBase, FechaMax, Ahora=None,
                Eventos=None, Reemplazar=False):
    """Valida un plan de varios días y expande sus repeticiones."""
    if not isinstance(Bloques, list):
        raise ErrorPlanificacion("La lista de bloques no tiene el formato pedido.")
    if not isinstance(Repeticiones, list):
        raise ErrorPlanificacion(
            "La lista de repeticiones no tiene el formato pedido.")
    if len(Bloques) > MaxBloques:
        raise ErrorPlanificacion(
            f"El plan tiene demasiados bloques (máximo {MaxBloques}).")
    if len(Repeticiones) > MaxRepeticiones:
        raise ErrorPlanificacion(
            f"El plan tiene demasiadas repeticiones (máximo {MaxRepeticiones}).")
    if not Bloques and not Repeticiones:
        raise ErrorPlanificacion("El plan no tiene bloques.")
    Ahora = Ahora or datetime.datetime.now()
    ConFecha = [isinstance(B, dict) and B.get("fecha") not in (None, "")
                for B in Bloques]
    if Repeticiones and not all(ConFecha):
        raise ErrorPlanificacion(
            "Cuando hay repeticiones, cada bloque puntual debe indicar su fecha.")
    if any(ConFecha) and not all(ConFecha):
        raise ErrorPlanificacion(
            "Todos los bloques del plan deben indicar su fecha o ninguno.")

    FechaDefecto = None if all(ConFecha) else FechaBase
    Normalizados = [
        _NormalizarBloque(B, FechaBase, FechaMax, FechaDefecto)
        for B in Bloques
    ]
    RepsNorm = [
        _NormalizarRepeticion(R, FechaBase, FechaMax)
        for R in Repeticiones
    ]
    Ocurrencias = [dict(B) for B in Normalizados]
    for Rep in RepsNorm:
        for Fecha in Rep["fechas"]:
            Ocurrencias.append({
                "fecha": Fecha,
                "inicio": Rep["inicio"],
                "fin": Rep["fin"],
                "actividad": Rep["actividad"],
                "alarma": Rep["alarma"],
                "_inicio": Rep["_inicio"],
                "_fin": Rep["_fin"],
            })
    if len(Ocurrencias) > MaxOcurrencias:
        raise ErrorPlanificacion(
            f"El plan ocuparía demasiados bloques ({len(Ocurrencias)}; "
            f"máximo {MaxOcurrencias}).")
    if not Ocurrencias:
        raise ErrorPlanificacion("El plan no tiene bloques.")
    for Bloque in Ocurrencias:
        Fecha = datetime.date.fromisoformat(Bloque["fecha"])
        if Fecha < Ahora.date():
            raise ErrorPlanificacion(
                f"El bloque «{Bloque['actividad']}» del {FechaCorta(Fecha)} "
                "ya pasó.")

    Ordenadas = sorted(Ocurrencias, key=lambda B: (
        B["fecha"], B["_inicio"], B["_fin"]))
    PorFecha = {}
    for Bloque in Ocurrencias:
        PorFecha.setdefault(Bloque["fecha"], []).append(Bloque)
    for FechaTexto, Lista in PorFecha.items():
        if len(Lista) > MaxPorDia:
            Raise = (f"El {FechaCorta(datetime.date.fromisoformat(FechaTexto))} "
                     f"tiene demasiados bloques (máximo {MaxPorDia}).")
            raise ErrorPlanificacion(Raise)
        Lista.sort(key=lambda B: (B["_inicio"], B["_fin"]))
    for Anterior, Actual in zip(Ordenadas, Ordenadas[1:]):
        if Actual["fecha"] == Anterior["fecha"] and Actual["_inicio"] < Anterior["_fin"]:
            Fecha = datetime.date.fromisoformat(Actual["fecha"])
            raise ErrorPlanificacion(
                f"Los bloques «{Anterior['actividad']}» y "
                f"«{Actual['actividad']}» del {FechaCorta(Fecha)} se solapan.")

    for Bloque in Ocurrencias:
        Fecha = datetime.date.fromisoformat(Bloque["fecha"])
        if Fecha == Ahora.date():
            AhoraMinutos = (Ahora.hour * 60 + Ahora.minute
                            + Ahora.second / 60)
            if Bloque["_inicio"] <= AhoraMinutos:
                raise ErrorPlanificacion(
                    f"El bloque «{Bloque['actividad']}» de hoy ya empezó o "
                    "empezaría antes de la hora actual.")

    Ocupados = {}
    for Evento in Eventos or []:
        if not isinstance(Evento, dict):
            continue
        # En un reemplazo se eliminarán los bloques de Planifica del rango;
        # por eso no deben bloquear la validación de la rutina nueva. Los
        # eventos manuales y los del chat se conservan y sí se comprueban.
        if Reemplazar and Evento.get("origen") == "planifica":
            continue
        FechaTexto = str(Evento.get("fecha", "") or "")
        if FechaTexto not in PorFecha:
            continue
        Intervalo = _HoraDeEvento(Evento)
        if Intervalo is None:
            continue
        Titulo = str(Evento.get("titulo") or "una nota").strip() or "una nota"
        Ocupados.setdefault(FechaTexto, []).append(
            (Intervalo[0], Intervalo[1], Titulo))
    for FechaTexto, Lista in PorFecha.items():
        for Bloque in Lista:
            for Inicio, Fin, Titulo in Ocupados.get(FechaTexto, []):
                if Bloque["_inicio"] < Fin and Inicio < Bloque["_fin"]:
                    Fecha = datetime.date.fromisoformat(FechaTexto)
                    raise ErrorPlanificacion(
                        f"El bloque «{Bloque['actividad']}» del "
                        f"{FechaCorta(Fecha)} ({FormatearRango(Bloque['inicio'], Bloque['fin'])}) "
                        f"se cruza con «{Titulo}».")

    Fechas = sorted(PorFecha)
    Limpiar = lambda D: {K: V for K, V in D.items() if not K.startswith("_")}
    return {
        "bloques": [Limpiar(B) for B in sorted(
            Normalizados, key=lambda B: (B["fecha"], B["_inicio"],
                                         B["_fin"]))],
        "repeticiones": [Limpiar(R) for R in RepsNorm],
        "ocurrencias": [Limpiar(B) for B in Ordenadas],
        "rango": ({"desde": Fechas[0], "hasta": Fechas[-1]}
                  if Fechas else None),
    }


def CrearEventosPlan(Bloques, Fecha=None, PlanId=None):
    """Convierte bloques ya validados en eventos del Calendario.

    Cada bloque puede traer su propia ``fecha``; si no, se usa ``Fecha``.
    """
    PlanId = PlanId or uuid.uuid4().hex
    Eventos = []
    for Bloque in Bloques:
        FechaTexto = Bloque.get("fecha")
        if not FechaTexto:
            if Fecha is None:
                raise ErrorPlanificacion("Falta la fecha de un bloque del plan.")
            FechaTexto = Fecha.isoformat()
        Eventos.append({
            "id": uuid.uuid4().hex,
            "fecha": str(FechaTexto),
            "titulo": Bloque["actividad"],
            "hora": Bloque["inicio"],
            "hora_fin": Bloque["fin"],
            "nota": "",
            "avisado": False,
            "avisado_inicio": False,
            "avisado_fin": False,
            "alarma": bool(Bloque["alarma"]),
            "origen": "planifica",
            "plan_id": PlanId,
        })
    return Eventos


def EventosParaPrompt(Eventos, FechaBase, FechaMax, MaxLineas=120,
                      ConId=False, ConOrigen=False):
    """Resumen legible de eventos para un prompt (lo usan Planifica y el chat)."""
    return _EventosParaPrompt(
        Eventos, FechaBase, FechaMax, MaxLineas, ConId=ConId,
        ConOrigen=ConOrigen)


def _EventosParaPrompt(Eventos, FechaBase, FechaMax, MaxLineas=120,
                       ConId=False, ConOrigen=False):
    Validados = []
    for Evento in Eventos or []:
        if not isinstance(Evento, dict):
            continue
        FechaTexto = str(Evento.get("fecha", "") or "")
        if not FechaTexto:
            continue
        try:
            Fecha = datetime.date.fromisoformat(FechaTexto)
        except ValueError:
            continue
        if not FechaBase <= Fecha <= FechaMax:
            continue
        Validados.append((Fecha, str(Evento.get("hora", "") or "99:99"), Evento))
    Validados.sort(key=lambda Fila: (Fila[0], Fila[1] or "99:99"))
    Lineas = []
    for Fecha, _Hora, Evento in Validados[:MaxLineas]:
        Titulo = str(Evento.get("titulo") or "Sin título").strip() or "Sin título"
        Hora = str(Evento.get("hora", "") or "")
        Fin = str(Evento.get("hora_fin", "") or "")
        if Hora and Fin:
            Horario = FormatearRango(Hora, Fin)
        elif Hora:
            Horario = FormatearHora(Hora) + " (sin fin; trátalo como una hora)"
        else:
            Horario = "todo el día"
        Linea = (
            f"- {Fecha.isoformat()} ({FechaCorta(Fecha)}): {Horario} · {Titulo}")
        if ConId:
            Id = str(Evento.get("id") or "").strip()
            if Id:
                Linea += f" [id: {Id}]"
        if ConOrigen:
            Origen = str(Evento.get("origen", "") or "")
            Linea += (" [planifica]" if Origen == "planifica"
                      else " [usuario]")
        Lineas.append(Linea)
    Restantes = max(0, len(Validados) - MaxLineas)
    if Restantes:
        Lineas.append(f"- … y {Restantes} eventos más en la ventana.")
    return "\n".join(Lineas) if Lineas else "- Ninguno."


class MotorIA:
    """Llamada directa a la IA P configurada para el Modo Normal."""

    def __init__(self):
        self._Nodo = None

    def _Preparar(self):
        if self._Nodo is not None:
            return
        from ia.codigo.proveedores import (CargarTodas, Completa,
                                            TextoFaltantes)
        from ia.codigo.ai import NodoIA
        if not Completa((4,)):
            raise ErrorPlanificacion(
                "Falta Venus (P) para planificar: " + TextoFaltantes((4,)) +
                ". Abre Ajustes → IAs y modelos y configúralo.")
        Proveedor = next(
            (P for P in CargarTodas(ParaUso=True)
             if P.Rol == "P" and P.Lista()), None)
        if Proveedor is None:
            raise ErrorPlanificacion(
                "No hay una IA Venus (P) completa para planificar. "
                "Abre Ajustes → IAs y modelos.")
        try:
            self._Nodo = NodoIA(Proveedor)
        except Exception as E:
            logging.exception("No se pudo preparar la IA del planificador")
            raise ErrorPlanificacion(
                "No pude preparar la IA del planificador. Revisa su configuración.")

    @staticmethod
    def _MensajeWeb(Mensaje):
        return {"role": Mensaje.get("role", "user"),
                "content": Mensaje.get("content", "")}

    @staticmethod
    def _ImagenesDe(Mensaje):
        return [A for A in (Mensaje.get("adjuntos") or [])
                if isinstance(A, dict) and EsImagen(A.get("r"))]

    def _MensajesConImagenes(self, Mensajes):
        """Convierte los adjuntos de imagen en partes multimodal.

        Los documentos no necesitan convertirse: su texto ya viene añadido
        al mensaje del usuario que los adjuntó.
        """
        Salida = []
        for Mensaje in Mensajes:
            Imagenes = self._ImagenesDe(Mensaje)
            if not Imagenes:
                Salida.append({
                    "role": Mensaje.get("role", "user"),
                    "content": Mensaje.get("content", ""),
                })
                continue
            Partes = []
            Texto = Mensaje.get("content")
            if isinstance(Texto, str) and Texto.strip():
                Partes.append({"type": "text", "text": Texto})
            for Adjunto in Imagenes:
                Nombre = Adjunto.get("n") or Adjunto.get("r") or "imagen"
                try:
                    Url = DataUrlImagen(Adjunto.get("r"))
                except OSError as E:
                    raise ErrorPlanificacion(
                        f"No se pudo leer la imagen «{Nombre}»: {E}") from E
                Partes.append({"type": "image_url",
                               "image_url": {"url": Url}})
            Salida.append({
                "role": Mensaje.get("role", "user"),
                "content": Partes,
            })
        return Salida

    def Llamar(self, Mensajes, Instruccion, Adjuntos=None):
        self._Preparar()
        Adjuntos = [dict(A) for A in (Adjuntos or [])
                    if isinstance(A, dict)]
        Imagenes = [A for A in Adjuntos if EsImagen(A.get("r"))]
        for Mensaje in Mensajes:
            Imagenes.extend(self._ImagenesDe(Mensaje))
        EsWeb = bool(getattr(self._Nodo, "EsWeb", False))
        AdmiteImagenes = bool(getattr(self._Nodo, "AdmiteImagenes", False))
        if Imagenes and not AdmiteImagenes:
            raise ErrorPlanificacion(
                "La IA configurada para Planifica no admite imágenes. "
                "Cambia a una IA con visión o adjunta solo documentos.")
        try:
            from ia.codigo.ai import ErrorIAConfiguracion
            MaximoSalida = max(
                MaxTokensPlanifica,
                int(getattr(self._Nodo, "MaxTokens", MaxTokensPlanifica)
                    or MaxTokensPlanifica))
            if EsWeb:
                try:
                    self._Nodo.Motor.Directo = True
                except Exception:
                    pass
                MensajesNodo = [self._MensajeWeb(M) for M in Mensajes]
                Rutas = [A.get("r") for A in Adjuntos if A.get("r")]
                return self._Nodo.Completar(
                    MensajesNodo, MaxTokens=MaximoSalida,
                    SistemaExtra=Instruccion,
                    IgnorarPrompts=True,
                    Adjuntos=(Rutas if (Rutas and AdmiteImagenes) else None))
            return self._Nodo.Completar(
                self._MensajesConImagenes(Mensajes),
                MaxTokens=MaximoSalida, SistemaExtra=Instruccion,
                IgnorarPrompts=True)
        except ErrorPlanificacion:
            raise
        except ErrorIAConfiguracion as E:
            raise ErrorPlanificacion(str(E)) from E
        except Exception as E:
            logging.exception("Falló la IA del planificador")
            raise ErrorPlanificacion(
                "No pude comunicarme con la IA. Revisa la conexión e "
                "inténtalo de nuevo.") from E


class SesionPlanificacion:
    """Conversación corta con la IA y validación de cada propuesta."""

    def __init__(self, Nombre="", Fecha=None, Eventos=None, Reloj=None,
                 LlamarIA=None):
        self.Reloj = Reloj or datetime.datetime.now
        self.Fecha = Fecha or self.Reloj().date()
        self.FechaMax = FechaMaxima(self.Fecha)
        self.Nombre = (Nombre or "").strip()
        self._Eventos = Eventos if callable(Eventos) else (
            lambda: list(Eventos or []))
        self._Motor = MotorIA() if LlamarIA is None else None
        self._LlamarIA = LlamarIA or self._Motor.Llamar
        self._Saludo = self.SaludoInicial()
        self.Historial = [{
            "role": "assistant",
            "content": json.dumps(
                {"mensaje": self._Saludo, "opciones": [],
                 "ambito": None, "bloques": [], "repeticiones": []},
                ensure_ascii=False),
        }]

    def SaludoInicial(self):
        Nombre = ("Hola, " + self.Nombre + ". ") if self.Nombre else "Hola. "
        return (Nombre + "Puedo organizar tu día, tu semana o tu mes. "
                "Cuéntame qué quieres planificar y qué tienes que hacer; "
                "si tienes algo a una hora fija, dímelo.")

    @staticmethod
    def OpcionesIniciales():
        return ["Hoy", "Esta semana", "Este mes"]

    def _Ambito(self, Datos, Plan):
        Ambito = Datos.get("ambito")
        if Ambito in Ambitos:
            return Ambito
        Rango = Plan.get("rango") if Plan else None
        if not Rango:
            return None
        if Rango["desde"] == Rango["hasta"]:
            return "dia"
        if Plan.get("repeticiones"):
            return "mes"
        try:
            Desde = datetime.date.fromisoformat(Rango["desde"])
            Hasta = datetime.date.fromisoformat(Rango["hasta"])
        except (KeyError, TypeError, ValueError):
            return "semana"
        return "mes" if (Hasta - Desde).days > 6 else "semana"

    def _Instruccion(self):
        Ahora = self.Reloj()
        Lunes = self.Fecha - datetime.timedelta(days=self.Fecha.weekday())
        Domingo = Lunes + datetime.timedelta(days=6)
        FinMes = datetime.date(
            self.Fecha.year, self.Fecha.month,
            calendar.monthrange(self.Fecha.year, self.Fecha.month)[1])
        MesSiguiente = (self.Fecha.replace(day=1)
                        + datetime.timedelta(days=32)).replace(day=1)
        Ocupados = _EventosParaPrompt(
            self._Eventos(), self.Fecha, self.FechaMax, ConOrigen=True)
        return f"""Eres el planificador personal de Venus. Ayudas al usuario a
organizar su día, su semana o su mes conversando en español, con calma y sin
rodeos.

CONTEXTO
- Hoy es {FechaEspanol(self.Fecha)}.
- Hora actual: {FormatearHora(Ahora.strftime('%H:%M'))}.
- Nombre del usuario: {self.Nombre or 'no indicado'}.
- Puedes planificar como máximo hasta {FechaEspanol(self.FechaMax)}.
- La semana actual empieza hoy y termina el {FechaCorta(Domingo)}.
- El mes actual termina el {FechaCorta(FinMes)}.
- El mes siguiente es {Meses[MesSiguiente.month - 1]} de {MesSiguiente.year}.
- Eventos que ya están en su calendario en esa ventana:
{Ocupados}

REGLAS
- Si el usuario no dice el alcance, pregúntale si quiere planificar hoy, esta
  semana o este mes.
- "Hoy" significa {FechaCorta(self.Fecha)}. "Esta semana" significa de hoy
  al domingo. "Este mes" significa de hoy al último día del mes actual.
- "Entre semana" significa de lunes a viernes; no es lo mismo que elegir el
  ámbito "semana".
- Para una semana, entrega juntos los bloques de todos los días: no preguntes
  día por día ni pidas que se planifique de a poco.
- Para un mes, propone una rutina semanal con "repeticiones" y usa "bloques"
  con fecha solo para fechas puntuales o excepciones. No repitas 30 días en
  bloques individuales.
- Pregunta solo lo que falte para armar el horario: actividades, duración,
  horas fijas, prioridad y desde/hasta qué hora está disponible.
- No inventes actividades que el usuario no haya mencionado. Sí puedes
  proponer descansos, comidas o traslados, pero deben quedar como bloques
  sugeridos.
- Si el usuario adjunta imágenes, archivos o documentos, úsalos como
  contexto para planificar. No inventes datos que no aparezcan en ellos.
- No propongas fechas pasadas, días fuera de la ventana ni horas que ya
  pasaron hoy. No solapes bloques entre sí ni con los eventos del calendario.
- Si algo no cabe, dilo y propone alternativas en vez de forzar horarios.
- Marca "alarma": true en las actividades que el usuario debe iniciar, en
  citas y en traslados; false en descansos, comidas y tiempo libre.
- Usa "alarma": false si el usuario pide explícitamente que no le avises de
  ese bloque.
- El campo "mensaje" es solo el texto que verá el usuario en el chat. No
  incluyas ahí el JSON.
- Usa nombres breves para las actividades (máximo 45 caracteres).
- Usa horas en formato de 12 horas con am/pm en el mensaje, por ejemplo
  "6:30 pm". En el JSON puedes usar "6:30 pm" o "18:30".

FORMATO DE RESPUESTA
Responde SIEMPRE con un único objeto JSON válido, sin markdown y sin texto
alrededor. El objeto tiene esta forma:
{{"mensaje": "texto corto para el usuario",
  "opciones": ["respuesta rápida opcional", "..."],
  "ambito": "dia",
  "reemplazar": false,
  "bloques": [
    {{"fecha": "YYYY-MM-DD", "inicio": "6:30 pm", "fin": "7:10 pm",
      "actividad": "texto", "alarma": true}}
  ],
  "repeticiones": [
    {{"dias": ["lunes", "miércoles"], "desde": "YYYY-MM-DD",
      "hasta": "YYYY-MM-DD", "excepto": ["YYYY-MM-DD"],
      "inicio": "7:30 pm", "fin": "9:30 pm", "actividad": "texto",
      "alarma": true}}
  ]}}

Cambia "ambito" a "semana" o "mes" cuando corresponda. Si todavía
necesitas información, devuelve "bloques": [] y
"repeticiones": [] y pregunta en "mensaje". Puedes ofrecer hasta 3 respuestas
rápidas breves (máximo 40 caracteres) en "opciones".
Si ya tienes suficiente información, devuelve el plan completo, ordenado y
con "opciones": [].
Los bloques deben ser realistas, sin solapes y dentro de la ventana indicada.
No dupliques actividades que ya estén en su calendario. Usa el formato de 12
horas con am/pm en todo lo que ve el usuario.
- Si el usuario pide revisar, adaptar, actualizar o reemplazar su rutina
  existente, devuelve el plan COMPLETO del ámbito y marca "reemplazar": true.
  Incluye todos los bloques que deben quedar, tanto los que conservas como los
  nuevos. La app reemplazará solo los bloques de Planifica de ese rango y
  conservará los eventos manuales y del chat. No le pidas al usuario que borre
  bloques a mano.
- Si el usuario solo pide agregar bloques nuevos sin reemplazar su rutina,
  deja "reemplazar": false y devuelve solo los bloques nuevos.
- Con "reemplazar": true no omitas bloques que no cambian: si no aparecen en el
  plan, la app los quitaría. Los eventos marcados [planifica] son los que se
  reemplazan; los marcados [usuario] se conservan y no debes incluirlos en el
  plan."""

    def _MensajesBase(self):
        return [dict(Mensaje) for Mensaje in self.Historial[-MaxHistorial:]]

    def _PedirRespuesta(self, Adjuntos=None):
        Base = self._MensajesBase()
        Correccion = None
        for Intento in range(2):
            Mensajes = list(Base)
            if Correccion is not None:
                Anterior, TextoCorreccion = Correccion
                Mensajes.append({"role": "assistant", "content": Anterior})
                Mensajes.append({"role": "user", "content": TextoCorreccion})
            if self._Motor is not None:
                Bruto = self._Motor.Llamar(
                    Mensajes, self._Instruccion(), Adjuntos=Adjuntos)
            else:
                Bruto = self._LlamarIA(Mensajes, self._Instruccion())
            try:
                Datos = InterpretarRespuesta(Bruto)
                if Datos["bloques"] or Datos["repeticiones"]:
                    Plan = ValidarPlan(
                        Datos["bloques"], Datos["repeticiones"], self.Fecha,
                        self.FechaMax, self.Reloj(), self._Eventos(),
                        Reemplazar=Datos.get("reemplazar", False))
                    Datos.update(Plan)
                    Datos["ambito"] = self._Ambito(Datos, Plan)
                else:
                    Datos.update({
                        "ambito": None,
                        "repeticiones": [],
                        "ocurrencias": [],
                        "rango": None,
                    })
                return Datos
            except ErrorPlanificacion as E:
                if Intento == 0:
                    Correccion = (
                        Bruto if isinstance(Bruto, str) else "",
                        f"Tu respuesta anterior no sirvió: {E} Corrígela, "
                        "incluye siempre el campo 'mensaje' y responde otra "
                        "vez SOLO con el JSON pedido.",
                    )
                    continue
                raise

    def _RecortarHistorial(self):
        if len(self.Historial) <= MaxHistorial:
            return
        self.Historial = [self.Historial[0]] + self.Historial[-(MaxHistorial - 1):]

    def Responder(self, Texto, Adjuntos=None):
        Texto = (Texto or "").strip()
        Adjuntos = [dict(A) for A in (Adjuntos or [])
                    if isinstance(A, dict)]
        if not Texto and not Adjuntos:
            raise ErrorPlanificacion("Escribe lo que quieres contarle a Venus.")
        Mensaje = {"role": "user", "content": Texto}
        if Adjuntos:
            Mensaje["adjuntos"] = Adjuntos
        self.Historial.append(Mensaje)
        Datos = self._PedirRespuesta(Adjuntos)
        ParaHistorial = {
            Clave: Datos.get(Clave)
            for Clave in ("mensaje", "opciones", "ambito", "bloques",
                          "repeticiones", "reemplazar")
        }
        self.Historial.append({
            "role": "assistant",
            "content": json.dumps(ParaHistorial, ensure_ascii=False),
        })
        self._RecortarHistorial()
        return Datos
