"""Planificador conversacional de Venus.

La interfaz solo dibuja y maneja la conversación. Este módulo concentra el
contrato con la IA, la validación del horario y la conversión a eventos del
Calendario. No importa Tkinter ni toca la ventana del Calendario.
"""
import datetime
import json
import logging
import re
import uuid

Meses = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
         "agosto", "septiembre", "octubre", "noviembre", "diciembre")
Dias = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado",
        "domingo")

MaxBloques = 14
DuracionEventoSinFin = 60
MaxHistorial = 20


class ErrorPlanificacion(Exception):
    """Error visible para el usuario durante la planificación."""


def FechaEspanol(Fecha):
    return (f"{Dias[Fecha.weekday()]} {Fecha.day} de "
            f"{Meses[Fecha.month - 1]} de {Fecha.year}")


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


def InterpretarRespuesta(Texto):
    """Valida la forma general de la respuesta de la IA."""
    Datos = ExtraerJson(Texto)
    Mensaje = Datos.get("mensaje")
    if not isinstance(Mensaje, str) or not Mensaje.strip():
        raise ErrorPlanificacion("La IA no escribió un mensaje para ti.")
    Bloques = Datos.get("bloques", [])
    if Bloques is None:
        Bloques = []
    if not isinstance(Bloques, list):
        raise ErrorPlanificacion("La lista de bloques no tiene el formato pedido.")
    return {
        "mensaje": Mensaje.strip(),
        "opciones": _LeerOpciones(Datos.get("opciones")),
        "bloques": Bloques,
    }


def _LeerHora(Valor, Campo):
    if not isinstance(Valor, str):
        raise ErrorPlanificacion(f"Falta la hora de {Campo} en un bloque.")
    Coincidencia = re.fullmatch(r"\s*(\d{1,2}):(\d{2})\s*", Valor)
    if not Coincidencia:
        raise ErrorPlanificacion(
            f"La hora de {Campo} no tiene el formato HH:MM: «{Valor}».")
    Hora, Minuto = int(Coincidencia.group(1)), int(Coincidencia.group(2))
    if Hora > 23 or Minuto > 59:
        raise ErrorPlanificacion(f"La hora de {Campo} no existe: «{Valor}».")
    return Hora * 60 + Minuto, f"{Hora:02d}:{Minuto:02d}"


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
                    f"El bloque «{Bloque['actividad']}» ({Bloque['inicio']}–"
                    f"{Bloque['fin']}) se cruza con «{Titulo}».")
    for Bloque in Normalizados:
        Bloque.pop("_inicio", None)
        Bloque.pop("_fin", None)
    return Normalizados


def CrearEventosPlan(Bloques, Fecha, PlanId=None):
    """Convierte los bloques ya validados en eventos del Calendario."""
    PlanId = PlanId or uuid.uuid4().hex
    Eventos = []
    for Bloque in Bloques:
        Eventos.append({
            "id": uuid.uuid4().hex,
            "fecha": Fecha.isoformat(),
            "titulo": Bloque["actividad"],
            "hora": Bloque["inicio"],
            "hora_fin": Bloque["fin"],
            "nota": "",
            "avisado": False,
            "alarma": bool(Bloque["alarma"]),
            "origen": "planifica",
            "plan_id": PlanId,
        })
    return Eventos


def _EventosParaPrompt(Eventos, Fecha):
    Lineas = []
    for Evento in sorted(
            [E for E in (Eventos or []) if isinstance(E, dict)
             and str(E.get("fecha", "") or "") == Fecha.isoformat()],
            key=lambda E: str(E.get("hora", "") or "99:99")):
        Titulo = str(Evento.get("titulo") or "Sin título").strip() or "Sin título"
        Hora = str(Evento.get("hora", "") or "")
        Fin = str(Evento.get("hora_fin", "") or "")
        if Hora and Fin:
            Horario = f"{Hora}–{Fin}"
        elif Hora:
            Horario = f"{Hora} (sin fin; trátalo como una hora)"
        else:
            Horario = "todo el día"
        Lineas.append(f"- {Horario}: {Titulo}")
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

    def Llamar(self, Mensajes, Instruccion):
        self._Preparar()
        try:
            from ia.codigo.ai import ErrorIAConfiguracion
            if getattr(self._Nodo, "EsWeb", False):
                try:
                    self._Nodo.Motor.Directo = True
                except Exception:
                    pass
            return self._Nodo.Completar(
                [dict(Mensaje) for Mensaje in Mensajes],
                MaxTokens=1400, SistemaExtra=Instruccion,
                IgnorarPrompts=True)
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
        self.Nombre = (Nombre or "").strip()
        self._Eventos = Eventos if callable(Eventos) else (
            lambda: list(Eventos or []))
        self._Motor = MotorIA() if LlamarIA is None else None
        self._LlamarIA = LlamarIA or self._Motor.Llamar
        self._Saludo = self.SaludoInicial()
        self.Historial = [{
            "role": "assistant",
            "content": json.dumps(
                {"mensaje": self._Saludo, "opciones": [], "bloques": []},
                ensure_ascii=False),
        }]

    def SaludoInicial(self):
        if self.Nombre:
            return ("Hola, " + self.Nombre + ". Cuéntame qué tienes que hacer "
                    "hoy y a qué hora puedes empezar. Si tienes algo a una "
                    "hora fija, dímelo.")
        return ("Hola. Cuéntame qué tienes que hacer hoy y a qué hora puedes "
                "empezar. Si tienes algo a una hora fija, dímelo.")

    def _Instruccion(self):
        Ahora = self.Reloj()
        Ocupados = _EventosParaPrompt(self._Eventos(), self.Fecha)
        return f"""Eres el planificador personal de Venus. Ayudas al usuario a
organizar su día conversando en español, con calma y sin rodeos.

CONTEXTO
- Fecha que se planifica: {FechaEspanol(self.Fecha)}.
- Hora actual: {Ahora.strftime('%H:%M')}.
- Nombre del usuario: {self.Nombre or 'no indicado'}.
- Eventos que ya están en su calendario para ese día:
{Ocupados}

REGLAS
- Pregunta solo lo que falte para armar el horario: actividades, duración,
  horas fijas, prioridad y desde/hasta qué hora está disponible.
- No inventes actividades que el usuario no haya mencionado. Sí puedes
  proponer descansos, comidas o traslados, pero deben quedar como bloques
  sugeridos.
- No propongas bloques que empiecen antes de la hora actual ni que se solapen
  entre sí o con los eventos que ya están en su calendario.
- Si algo no cabe, dilo y propone alternativas en vez de forzar horarios.
- Marca "alarma": true en las actividades que el usuario debe iniciar, en
  citas y en traslados; false en descansos, comidas y tiempo libre.
- Usa "alarma": false si el usuario pide explícitamente que no le avises de
  ese bloque.
- El campo "mensaje" es solo el texto que verá el usuario en el chat. No
  incluyas ahí el JSON.
- Usa nombres breves para las actividades (máximo 45 caracteres).

FORMATO DE RESPUESTA
Responde SIEMPRE con un único objeto JSON válido, sin markdown y sin texto
alrededor. El objeto tiene esta forma:
{{"mensaje": "texto corto para el usuario",
  "opciones": ["respuesta rápida opcional", "..."],
  "bloques": [
    {{"inicio": "HH:MM", "fin": "HH:MM", "actividad": "texto",
      "alarma": true}}
  ]}}

Si todavía necesitas información, devuelve "bloques": [] y pregunta en
"mensaje". Puedes ofrecer hasta 3 respuestas rápidas breves (máximo 40
caracteres) en "opciones" para que el usuario no tenga que escribirlas.
Si ya tienes suficiente información, devuelve los bloques ordenados por hora
y con "opciones": [].
Los bloques deben ser realistas, sin solapes y dentro del día. Usa
horas de 24 horas (HH:MM) y no dupliques actividades que ya estén en su
calendario."""

    def _MensajesBase(self):
        return [dict(Mensaje) for Mensaje in self.Historial[-MaxHistorial:]]

    def _PedirRespuesta(self):
        Base = self._MensajesBase()
        Correccion = None
        for Intento in range(2):
            Mensajes = list(Base)
            if Correccion is not None:
                Anterior, TextoCorreccion = Correccion
                Mensajes.append({"role": "assistant", "content": Anterior})
                Mensajes.append({"role": "user", "content": TextoCorreccion})
            Bruto = self._LlamarIA(Mensajes, self._Instruccion())
            try:
                Datos = InterpretarRespuesta(Bruto)
                if Datos["bloques"]:
                    Datos["bloques"] = ValidarBloques(
                        Datos["bloques"], self.Fecha, self.Reloj(),
                        self._Eventos())
                return Datos
            except ErrorPlanificacion as E:
                if Intento == 0:
                    Correccion = (
                        Bruto if isinstance(Bruto, str) else "",
                        f"Tu respuesta anterior no sirvió: {E} Corrígela y "
                        "responde otra vez SOLO con el JSON pedido.",
                    )
                    continue
                raise

    def _RecortarHistorial(self):
        if len(self.Historial) <= MaxHistorial:
            return
        self.Historial = [self.Historial[0]] + self.Historial[-(MaxHistorial - 1):]

    def Responder(self, Texto):
        Texto = (Texto or "").strip()
        if not Texto:
            raise ErrorPlanificacion("Escribe lo que quieres contarle a Venus.")
        self.Historial.append({"role": "user", "content": Texto})
        try:
            Datos = self._PedirRespuesta()
        except Exception:
            # El mensaje del usuario queda en el historial para que, si
            # reintenta, la IA no pierda lo que ya le contó.
            raise
        self.Historial.append({
            "role": "assistant",
            "content": json.dumps(Datos, ensure_ascii=False),
        })
        self._RecortarHistorial()
        return Datos
