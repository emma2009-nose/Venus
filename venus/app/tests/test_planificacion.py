"""Pruebas de la lógica del planificador con IA y sus alarmas."""
import datetime
import json

import pytest

from venus import planificacion as P
from venus import reminders


class HiloInmediato:
    def __init__(self, target, args=(), daemon=False):
        self.target = target
        self.args = args
        self.daemon = daemon

    def start(self):
        self.target(*self.args)


def test_extraer_json_acepta_cerca_y_texto():
    Texto = 'Aquí tienes:\n```json\n{"mensaje": "ok", "bloques": []}\n```\nListo.'
    Datos = P.ExtraerJson(Texto)
    assert Datos["mensaje"] == "ok"


def test_interpretar_respuesta_normaliza_opciones():
    Datos = P.InterpretarRespuesta(json.dumps({
        "mensaje": "¿Cuánto dura?",
        "opciones": ["1 hora", " 1 hora ", "2 horas", 3],
        "bloques": [],
    }))
    assert Datos["opciones"] == ["1 hora", "2 horas"]
    assert Datos["bloques"] == []


def test_validar_bloques_ordena_normaliza_y_quita_auxiliares():
    Bloques = P.ValidarBloques([
        {"inicio": "11:00", "fin": "12:00", "actividad": "Gimnasio",
         "alarma": True},
        {"inicio": "9:00", "fin": "10:30", "actividad": "Estudiar",
         "alarma": "sí"},
    ], datetime.date(2026, 12, 15),
        Ahora=datetime.datetime(2026, 12, 15, 8, 0))
    assert [B["actividad"] for B in Bloques] == ["Estudiar", "Gimnasio"]
    assert Bloques[0]["inicio"] == "09:00"
    assert Bloques[0]["alarma"] is True
    assert "_inicio" not in Bloques[0]


def test_validar_bloques_rechaza_solape():
    with pytest.raises(P.ErrorPlanificacion, match="solapan"):
        P.ValidarBloques([
            {"inicio": "09:00", "fin": "11:00", "actividad": "Estudiar",
             "alarma": True},
            {"inicio": "10:30", "fin": "12:00", "actividad": "Gimnasio",
             "alarma": True},
        ], datetime.date(2026, 12, 15),
            Ahora=datetime.datetime(2026, 12, 15, 8, 0))


def test_validar_bloques_rechaza_bloques_ya_empezados():
    with pytest.raises(P.ErrorPlanificacion, match="ya empezó"):
        P.ValidarBloques([
            {"inicio": "09:00", "fin": "10:00", "actividad": "Estudiar",
             "alarma": True},
        ], datetime.date(2026, 12, 15),
            Ahora=datetime.datetime(2026, 12, 15, 11, 0))


def test_validar_bloques_evita_cruzar_eventos_del_calendario():
    Eventos = [{
        "fecha": "2026-12-15", "hora": "16:00", "hora_fin": "17:00",
        "titulo": "Cita médica",
    }]
    with pytest.raises(P.ErrorPlanificacion, match="Cita médica"):
        P.ValidarBloques([
            {"inicio": "15:30", "fin": "16:30", "actividad": "Gimnasio",
             "alarma": True},
        ], datetime.date(2026, 12, 15),
            Ahora=datetime.datetime(2026, 12, 15, 8, 0),
            Eventos=Eventos)


def test_validar_bloques_considera_ocupado_un_evento_sin_fin():
    Eventos = [{
        "fecha": "2026-12-15", "hora": "16:00", "titulo": "Cita médica",
    }]
    with pytest.raises(P.ErrorPlanificacion, match="Cita médica"):
        P.ValidarBloques([
            {"inicio": "16:15", "fin": "16:45", "actividad": "Llamada",
             "alarma": True},
        ], datetime.date(2026, 12, 15),
            Ahora=datetime.datetime(2026, 12, 15, 8, 0),
            Eventos=Eventos)


def test_crear_eventos_incluye_metadatos_y_respeta_alarma():
    Fecha = datetime.date(2026, 12, 15)
    Eventos = P.CrearEventosPlan([
        {"inicio": "09:00", "fin": "11:00", "actividad": "Estudiar",
         "alarma": True},
        {"inicio": "11:00", "fin": "11:15", "actividad": "Descanso",
         "alarma": False},
    ], Fecha, PlanId="plan1")
    assert len(Eventos) == 2
    assert Eventos[0]["hora_fin"] == "11:00"
    assert Eventos[0]["alarma"] is True
    assert Eventos[0]["plan_id"] == "plan1"
    assert Eventos[1]["alarma"] is False
    assert Eventos[0]["id"] != Eventos[1]["id"]


def _Sesion(respuestas, eventos=None, ahora=None, llamadas=None):
    Respuestas = list(respuestas)
    Ahora = ahora or datetime.datetime(2026, 12, 15, 8, 0)

    def Llamar(Mensajes, Instruccion):
        if llamadas is not None:
            llamadas.append((Mensajes, Instruccion))
        Respuesta = Respuestas.pop(0)
        if isinstance(Respuesta, Exception):
            raise Respuesta
        return Respuesta

    return P.SesionPlanificacion(
        "Emma", Fecha=datetime.date(2026, 12, 15),
        Eventos=lambda: list(eventos or []),
        Reloj=lambda: Ahora, LlamarIA=Llamar,
    )


def test_sesion_pregunta_sin_bloques_y_guarda_historial():
    S = _Sesion([json.dumps({
        "mensaje": "¿Cuánto le dedicas al gimnasio?",
        "opciones": ["30 min", "1 hora"],
        "bloques": [],
    })])
    Datos = S.Responder("Tengo que estudiar y hacer gimnasio.")
    assert Datos["bloques"] == []
    assert Datos["opciones"] == ["30 min", "1 hora"]
    assert S.Historial[-2]["role"] == "user"
    assert S.Historial[-1]["role"] == "assistant"


def test_sesion_reintenta_json_invalido():
    Llamadas = []
    S = _Sesion([
        "esto no es json",
        json.dumps({"mensaje": "¿A qué hora empezamos?", "opciones": [],
                    "bloques": []}),
    ], llamadas=Llamadas)
    Datos = S.Responder("Hola")
    assert len(Llamadas) == 2
    assert "JSON" in Llamadas[1][0][-1]["content"]
    assert Datos["mensaje"] == "¿A qué hora empezamos?"


def test_sesion_reintenta_plan_solapado():
    Llamadas = []
    S = _Sesion([
        json.dumps({"mensaje": "Listo", "opciones": [], "bloques": [
            {"inicio": "09:00", "fin": "11:00", "actividad": "Estudiar",
             "alarma": True},
            {"inicio": "10:30", "fin": "12:00", "actividad": "Gimnasio",
             "alarma": True},
        ]}),
        json.dumps({"mensaje": "Corregido", "opciones": [], "bloques": [
            {"inicio": "09:00", "fin": "11:00", "actividad": "Estudiar",
             "alarma": True},
        ]}),
    ], llamadas=Llamadas)
    Datos = S.Responder("Planifícame el día")
    assert len(Llamadas) == 2
    assert "solapan" in Llamadas[1][0][-1]["content"]
    assert Datos["mensaje"] == "Corregido"


def test_sesion_conserva_el_mensaje_del_usuario_si_falla():
    S = _Sesion([P.ErrorPlanificacion("La IA no respondió")])
    with pytest.raises(P.ErrorPlanificacion):
        S.Responder("Tengo una clase")
    assert S.Historial[-1]["role"] == "user"
    assert S.Historial[-1]["content"] == "Tengo una clase"


def test_alarma_ausente_sigue_avisando():
    assert reminders.TieneAlarma({"fecha": "2026-12-15", "hora": "09:00"})
    assert not reminders.TieneAlarma({"alarma": False})
    assert reminders.TieneAlarma({"alarma": "no"}) is False


def test_revisar_eventos_respeta_alarma_y_no_repite(tmp_path, monkeypatch):
    Ruta = tmp_path / "calendario.json"
    Eventos = [
        {"id": "viejo", "fecha": "2026-12-15", "titulo": "Viejo",
         "hora": "09:00", "avisado": False},
        {"id": "sin", "fecha": "2026-12-15", "titulo": "Sin alarma",
         "hora": "09:00", "avisado": False, "alarma": False},
    ]
    Ruta.write_text(json.dumps(Eventos), encoding="utf-8")
    monkeypatch.setattr(reminders, "RutaEventosCalendario", Ruta)
    monkeypatch.setattr(reminders.threading, "Thread", HiloInmediato)
    Avisos = []
    monkeypatch.setattr(reminders, "EnviarNotificacion",
                        lambda Titulo, Mensaje: Avisos.append((Titulo, Mensaje)))
    Ahora = datetime.datetime(2026, 12, 15, 9, 1)
    assert reminders.RevisarEventosCalendario(Ahora) is True
    assert len(Avisos) == 1
    assert "Viejo" in Avisos[0][1]
    assert reminders.RevisarEventosCalendario(Ahora) is False
    Datos = json.loads(Ruta.read_text(encoding="utf-8"))
    assert Datos[0]["avisado"] is True
    assert Datos[1]["avisado"] is False
