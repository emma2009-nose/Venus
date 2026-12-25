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


def test_revisar_eventos_avisa_aunque_alarma_este_desactivada_y_no_repite(
        tmp_path, monkeypatch):
    Ruta = tmp_path / "calendario.json"
    Inicio = tmp_path / "avisos.json"
    Inicio.write_text(
        json.dumps({"inicio": "2026-12-15T09:00:00"}), encoding="utf-8")
    Eventos = [
        {"id": "viejo", "fecha": "2026-12-15", "titulo": "Viejo",
         "hora": "09:00", "avisado": False},
        {"id": "sin", "fecha": "2026-12-15", "titulo": "Sin alarma",
         "hora": "09:00", "avisado": False, "alarma": False},
    ]
    Ruta.write_text(json.dumps(Eventos), encoding="utf-8")
    monkeypatch.setattr(reminders, "RutaEventosCalendario", Ruta)
    monkeypatch.setattr(reminders, "RutaInicioAvisosCalendario", Inicio)
    monkeypatch.setattr(reminders.threading, "Thread", HiloInmediato)
    Avisos = []
    monkeypatch.setattr(reminders, "EnviarNotificacion",
                        lambda Titulo, Mensaje: Avisos.append((Titulo, Mensaje)))
    Ahora = datetime.datetime(2026, 12, 15, 9, 1)
    assert reminders.RevisarEventosCalendario(Ahora) is True
    assert len(Avisos) == 1
    assert Avisos[0][1] == "Inicio de Viejo y Sin alarma"
    assert reminders.RevisarEventosCalendario(Ahora) is False
    Datos = json.loads(Ruta.read_text(encoding="utf-8"))
    assert Datos[0]["avisado"] is True
    assert Datos[0]["avisado_inicio"] is True
    assert Datos[1]["avisado"] is True
    assert Datos[1]["avisado_inicio"] is True


def test_validar_plan_multi_dia_ordena_y_calcula_rango():
    Plan = P.ValidarPlan([
        {"fecha": "2026-12-16", "inicio": "10:00", "fin": "11:00",
         "actividad": "Gimnasio", "alarma": True},
        {"fecha": "2026-12-15", "inicio": "9:00 am", "fin": "11:00 am",
         "actividad": "Estudiar", "alarma": True},
    ], [], datetime.date(2026, 12, 15), P.FechaMaxima(datetime.date(2026, 12, 15)),
        Ahora=datetime.datetime(2026, 12, 15, 8, 0))
    assert Plan["rango"] == {"desde": "2026-12-15", "hasta": "2026-12-16"}
    assert [B["fecha"] for B in Plan["bloques"]] == ["2026-12-15", "2026-12-16"]
    assert Plan["bloques"][0]["inicio"] == "09:00"


def test_validar_plan_permite_misma_hora_en_dias_distintos():
    Plan = P.ValidarPlan([
        {"fecha": "2026-12-15", "inicio": "09:00", "fin": "10:00",
         "actividad": "A", "alarma": True},
        {"fecha": "2026-12-16", "inicio": "09:00", "fin": "10:00",
         "actividad": "B", "alarma": True},
    ], [], datetime.date(2026, 12, 15), P.FechaMaxima(datetime.date(2026, 12, 15)),
        Ahora=datetime.datetime(2026, 12, 15, 8, 0))
    assert len(Plan["ocurrencias"]) == 2


def test_validar_plan_expande_repeticion_con_excepciones():
    Plan = P.ValidarPlan([], [{
        "dias": ["lunes", "miércoles"], "desde": "2026-12-16",
        "hasta": "2026-12-31", "excepto": ["2026-12-23"],
        "inicio": "7:30 pm", "fin": "9:30 pm",
        "actividad": "Clases de ski", "alarma": True,
    }], datetime.date(2026, 12, 15), P.FechaMaxima(datetime.date(2026, 12, 15)),
        Ahora=datetime.datetime(2026, 12, 15, 8, 0))
    assert Plan["repeticiones"][0]["fechas"] == [
        "2026-12-16", "2026-12-21", "2026-12-28", "2026-12-30"]
    assert Plan["rango"]["desde"] == "2026-12-16"
    assert Plan["rango"]["hasta"] == "2026-12-30"


def test_validar_plan_rechaza_repeticion_que_empieza_antes_de_hoy():
    with pytest.raises(P.ErrorPlanificacion, match="antes de hoy"):
        P.ValidarPlan([], [{
            "dias": ["lunes"], "desde": "2026-12-01",
            "hasta": "2026-12-31", "inicio": "19:30", "fin": "21:30",
            "actividad": "Clases de ski", "alarma": True,
        }], datetime.date(2026, 12, 15), P.FechaMaxima(datetime.date(2026, 12, 15)),
            Ahora=datetime.datetime(2026, 12, 15, 8, 0))


def test_validar_plan_rechaza_todos_los_bloques_sin_fecha_si_hay_repeticiones():
    with pytest.raises(P.ErrorPlanificacion, match="cada bloque puntual"):
        P.ValidarPlan([{
            "inicio": "19:00", "fin": "20:00", "actividad": "Cena",
            "alarma": True,
        }], [{
            "dias": ["lunes"], "desde": "2026-12-21",
            "hasta": "2026-12-28", "inicio": "19:30", "fin": "21:30",
            "actividad": "Clases", "alarma": True,
        }], datetime.date(2026, 12, 15), P.FechaMaxima(datetime.date(2026, 12, 15)),
            Ahora=datetime.datetime(2026, 12, 15, 8, 0))


def test_validar_plan_cruza_evento_existente_en_cualquier_dia():
    with pytest.raises(P.ErrorPlanificacion, match="Cita médica"):
        P.ValidarPlan([{
            "fecha": "2026-12-16", "inicio": "16:00", "fin": "17:00",
            "actividad": "Estudiar", "alarma": True,
        }], [], datetime.date(2026, 12, 15), P.FechaMaxima(datetime.date(2026, 12, 15)),
            Ahora=datetime.datetime(2026, 12, 15, 8, 0),
            Eventos=[{
                "fecha": "2026-12-16", "hora": "16:30", "hora_fin": "17:30",
                "titulo": "Cita médica",
            }])


def test_validar_plan_rechaza_fuera_de_la_ventana():
    with pytest.raises(P.ErrorPlanificacion, match="fuera del rango"):
        P.ValidarPlan([{
            "fecha": "2027-03-01", "inicio": "09:00", "fin": "10:00",
            "actividad": "A", "alarma": True,
        }], [], datetime.date(2026, 12, 15), P.FechaMaxima(datetime.date(2026, 12, 15)),
            Ahora=datetime.datetime(2026, 12, 15, 8, 0))


def test_validar_plan_sin_fecha_usa_la_fecha_base():
    Plan = P.ValidarPlan([{
        "inicio": "09:00", "fin": "10:00", "actividad": "Estudiar",
        "alarma": True,
    }], [], datetime.date(2026, 12, 15), P.FechaMaxima(datetime.date(2026, 12, 15)),
        Ahora=datetime.datetime(2026, 12, 15, 8, 0))
    assert Plan["bloques"][0]["fecha"] == "2026-12-15"


def test_crear_eventos_plan_usa_fecha_de_cada_bloque():
    Eventos = P.CrearEventosPlan([
        {"fecha": "2026-12-15", "inicio": "09:00", "fin": "10:00",
         "actividad": "A", "alarma": True},
        {"fecha": "2026-12-16", "inicio": "10:00", "fin": "11:00",
         "actividad": "B", "alarma": False},
    ])
    assert [E["fecha"] for E in Eventos] == ["2026-12-15", "2026-12-16"]
    assert Eventos[1]["alarma"] is False


def test_sesion_semana_con_dos_dias():
    S = _Sesion([json.dumps({
        "mensaje": "Listo", "opciones": [], "ambito": "semana",
        "bloques": [
            {"fecha": "2026-12-15", "inicio": "09:00", "fin": "10:00",
             "actividad": "A", "alarma": True},
            {"fecha": "2026-12-16", "inicio": "09:00", "fin": "10:00",
             "actividad": "B", "alarma": False},
        ],
        "repeticiones": [],
    })])
    Datos = S.Responder("Planifica esta semana")
    assert Datos["ambito"] == "semana"
    assert len(Datos["ocurrencias"]) == 2
    assert Datos["rango"] == {"desde": "2026-12-15", "hasta": "2026-12-16"}


def test_sesion_mes_con_repeticion():
    S = _Sesion([json.dumps({
        "mensaje": "Rutina lista", "opciones": [], "ambito": "mes",
        "bloques": [],
        "repeticiones": [{
            "dias": ["lunes", "miércoles"], "desde": "2026-12-15",
            "hasta": "2026-12-31", "inicio": "19:30", "fin": "21:30",
            "actividad": "Clases", "alarma": True,
        }],
    })])
    Datos = S.Responder("Planifica este mes")
    assert Datos["ambito"] == "mes"
    assert Datos["repeticiones"][0]["fechas"]
    assert len(Datos["ocurrencias"]) == len(Datos["repeticiones"][0]["fechas"])


def test_revisar_evento_planifica_titulo_con_am_pm(tmp_path, monkeypatch):
    Ruta = tmp_path / "calendario.json"
    Inicio = tmp_path / "avisos.json"
    Inicio.write_text(
        json.dumps({"inicio": "2026-12-15T18:30:00"}), encoding="utf-8")
    Eventos = [{"id": "p", "fecha": "2026-12-15", "titulo": "Cena",
                "hora": "18:30", "avisado": False, "alarma": True,
                "origen": "planifica"}]
    Ruta.write_text(json.dumps(Eventos), encoding="utf-8")
    monkeypatch.setattr(reminders, "RutaEventosCalendario", Ruta)
    monkeypatch.setattr(reminders, "RutaInicioAvisosCalendario", Inicio)
    monkeypatch.setattr(reminders.threading, "Thread", HiloInmediato)
    Avisos = []
    monkeypatch.setattr(reminders, "EnviarNotificacion",
                        lambda Titulo, Mensaje: Avisos.append((Titulo, Mensaje)))
    assert reminders.RevisarEventosCalendario(
        datetime.datetime(2026, 12, 15, 18, 31))
    assert Avisos[0][0] == "Venus · calendario 6:30 pm"


def test_validar_plan_expande_una_repeticion_entre_anios():
    FechaBase = datetime.date(2026, 12, 28)
    Plan = P.ValidarPlan([], [{
        "dias": ["lunes", "miércoles"], "desde": "2026-12-28",
        "hasta": "2027-01-04", "inicio": "7:30 pm", "fin": "9:30 pm",
        "actividad": "Clases", "alarma": True,
    }], FechaBase, P.FechaMaxima(FechaBase),
        Ahora=datetime.datetime(2026, 12, 28, 8, 0))
    assert Plan["repeticiones"][0]["fechas"] == [
        "2026-12-28", "2026-12-30", "2027-01-04"]


def test_validar_plan_rechaza_fechas_anteriores_a_hoy():
    FechaBase = datetime.date(2026, 12, 14)
    with pytest.raises(P.ErrorPlanificacion, match="ya pasó"):
        P.ValidarPlan([{
            "fecha": "2026-12-14", "inicio": "09:00", "fin": "10:00",
            "actividad": "A", "alarma": True,
        }], [], FechaBase, P.FechaMaxima(FechaBase),
            Ahora=datetime.datetime(2026, 12, 15, 8, 0))


def test_instruccion_habilita_semana_mes_y_repeticiones():
    S = _Sesion([])
    Texto = S._Instruccion()
    assert "semana" in Texto.lower()
    assert "mes" in Texto.lower()
    assert "repeticiones" in Texto
    assert "12 horas" in Texto
    assert "24 horas" not in Texto
    assert "<<" not in Texto


def test_sesion_infiere_ambito_cuando_la_ia_no_lo_indica():
    S = _Sesion([json.dumps({
        "mensaje": "Listo", "opciones": [], "bloques": [
            {"fecha": "2026-12-15", "inicio": "09:00", "fin": "10:00",
             "actividad": "A", "alarma": True},
            {"fecha": "2026-12-16", "inicio": "09:00", "fin": "10:00",
             "actividad": "B", "alarma": True},
        ],
    })])
    Datos = S.Responder("Planifica dos días")
    assert Datos["ambito"] == "semana"


def test_interpretar_respuesta_lee_reemplazar():
    Datos = P.InterpretarRespuesta(json.dumps({
        "mensaje": "Listo",
        "reemplazar": True,
        "bloques": [],
    }))
    assert Datos["reemplazar"] is True


def test_validar_plan_con_reemplazo_ignora_planifica_pero_no_manuales():
    Fecha = datetime.date(2026, 12, 16)
    PlanEvento = {"fecha": "2026-12-16", "titulo": "Viejo",
                  "hora": "09:00", "hora_fin": "10:00",
                  "origen": "planifica"}
    Manual = {"fecha": "2026-12-16", "titulo": "Manual",
              "hora": "09:00", "hora_fin": "10:00", "origen": "manual"}
    Nuevo = [{"fecha": "2026-12-16", "inicio": "09:00", "fin": "10:00",
              "actividad": "Nuevo", "alarma": False}]
    with pytest.raises(P.ErrorPlanificacion):
        P.ValidarPlan(Nuevo, [], Fecha, Fecha, Ahora=datetime.datetime(2026, 12, 15, 8),
                      Eventos=[PlanEvento], Reemplazar=False)
    assert P.ValidarPlan(Nuevo, [], Fecha, Fecha,
                         Ahora=datetime.datetime(2026, 12, 15, 8),
                         Eventos=[PlanEvento], Reemplazar=True)["rango"] == {
        "desde": "2026-12-16", "hasta": "2026-12-16"}
    with pytest.raises(P.ErrorPlanificacion):
        P.ValidarPlan(Nuevo, [], Fecha, Fecha,
                      Ahora=datetime.datetime(2026, 12, 15, 8),
                      Eventos=[Manual], Reemplazar=True)


def test_planifica_prompt_pide_rutina_completa_al_reemplazar():
    S = P.SesionPlanificacion("Emma", Fecha=datetime.date(2026, 12, 16),
                              Eventos=[], Reloj=lambda: datetime.datetime(2026, 12, 16, 8, 0))
    Texto = S._Instruccion()
    assert '"reemplazar": false' in Texto
    assert 'marca "reemplazar": true' in Texto
    assert "COMPLETO" in Texto
    assert "No le pidas al usuario que borre" in Texto


def test_sesion_acepta_plan_de_reemplazo():
    Evento = {"fecha": "2026-12-16", "titulo": "Viejo",
              "hora": "09:00", "hora_fin": "10:00",
              "origen": "planifica", "alarma": False}
    S = _Sesion([json.dumps({
        "mensaje": "Rutina nueva",
        "reemplazar": True,
        "bloques": [{"fecha": "2026-12-16", "inicio": "09:00",
                     "fin": "10:00", "actividad": "Nuevo", "alarma": False}],
    })], eventos=[Evento])
    Datos = S.Responder("Revisa lo que tengo y adáptalo")
    assert Datos["reemplazar"] is True
    assert Datos["bloques"][0]["actividad"] == "Nuevo"
    assert S.Historial[-1]["role"] == "assistant"
    assert json.loads(S.Historial[-1]["content"])["reemplazar"] is True


def test_eventos_para_prompt_marca_origen_planifica_y_usuario():
    Eventos = [
        {"fecha": "2026-12-16", "titulo": "Plan", "hora": "09:00",
         "hora_fin": "10:00", "origen": "planifica"},
        {"fecha": "2026-12-16", "titulo": "Mío", "hora": "11:00",
         "hora_fin": "12:00", "origen": "manual"},
    ]
    Texto = P.EventosParaPrompt(
        Eventos, datetime.date(2026, 12, 16),
        datetime.date(2026, 12, 16), ConOrigen=True)
    assert "Plan [planifica]" in Texto
    assert "Mío [usuario]" in Texto


def test_interpretar_respuesta_acepta_plan_sin_mensaje():
    Datos = P.InterpretarRespuesta(json.dumps({
        "reemplazar": True,
        "bloques": [{"fecha": "2026-12-17", "inicio": "09:00",
                     "fin": "10:00", "actividad": "Nuevo",
                     "alarma": False}],
    }))
    assert Datos["mensaje"]
    assert Datos["reemplazar"] is True
    assert len(Datos["bloques"]) == 1


def test_interpretar_respuesta_sin_mensaje_ni_plan_sigue_fallando():
    with pytest.raises(P.ErrorPlanificacion):
        P.InterpretarRespuesta(json.dumps({"mensaje": "", "bloques": []}))


def test_planifica_tiene_limite_de_salida_9000():
    assert P.MaxTokensPlanifica == 9000
