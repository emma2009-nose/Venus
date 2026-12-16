"""Pruebas de los datos que Planifica añade al calendario."""
import datetime

from venus.ui.calendario import CombinarEvento, VentanaCalendario


def _Evento():
    return {
        "id": "e1", "fecha": "2026-12-15", "titulo": "Estudiar",
        "hora": "09:00", "hora_fin": "11:00", "nota": "",
        "avisado": False, "alarma": True, "origen": "planifica",
        "plan_id": "plan1",
    }


def test_editar_conserva_metadatos_del_plan():
    Datos = CombinarEvento(
        _Evento(), datetime.date(2026, 12, 15), "Estudiar más",
        "09:00", "Con más detalle")
    assert Datos["hora_fin"] == "11:00"
    assert Datos["alarma"] is True
    assert Datos["origen"] == "planifica"
    assert Datos["plan_id"] == "plan1"


def test_cambiar_hora_vuelve_a_habilitar_el_aviso():
    Original = _Evento()
    Original["avisado"] = True
    Datos = CombinarEvento(
        Original, datetime.date(2026, 12, 15), "Estudiar", "10:00", "")
    assert Datos["avisado"] is False
    assert Datos["hora_fin"] == "11:00"


def test_texto_evento_muestra_rango_y_alarma():
    assert VentanaCalendario._TextoEvento(_Evento()) == (
        "9:00–11:00 am  ·  Estudiar  ·  alarma")
    Original = _Evento()
    Original["alarma"] = False
    assert "alarma" not in VentanaCalendario._TextoEvento(Original)
    SinHora = {"titulo": "Nota libre"}
    assert VentanaCalendario._TextoEvento(SinHora) == "todo el día  ·  Nota libre"


def test_texto_evento_no_plan_mantiene_24_horas():
    Evento = _Evento()
    Evento["origen"] = "manual"
    assert VentanaCalendario._TextoEvento(Evento).startswith("09:00–11:00")


def test_agregar_eventos_conserva_los_existentes_y_no_duplica():
    W = VentanaCalendario.__new__(VentanaCalendario)
    Existente = {"id": "viejo", "fecha": "2026-12-15", "titulo": "Nota"}
    Almacen = [dict(Existente)]
    W.Eventos = []
    W.Seleccion = datetime.date(2026, 12, 15)
    W._CargarEventos = lambda: [dict(E) for E in Almacen]
    def Guardar():
        Almacen[:] = [dict(E) for E in W.Eventos]
        return True
    W._GuardarEventos = Guardar
    W.Dibujar = lambda: None
    Nuevo = {"id": "nuevo", "fecha": "2026-12-15", "titulo": "Plan"}
    assert W.AgregarEventos([Nuevo]) is True
    assert [E["id"] for E in W.Eventos] == ["viejo", "nuevo"]
    assert W.AgregarEventos([Nuevo]) is True
    assert [E["id"] for E in W.Eventos] == ["viejo", "nuevo"]
    assert [E["id"] for E in Almacen] == ["viejo", "nuevo"]


def test_eliminar_eventos_quita_solo_los_indicados():
    W = VentanaCalendario.__new__(VentanaCalendario)
    W.Eventos = [{"id": "a"}, {"id": "b"}, {"id": "c"}]
    W._GuardarEventos = lambda: True
    W.Dibujar = lambda: None
    assert W.EliminarEventos(["a", "c"]) is True
    assert [E["id"] for E in W.Eventos] == ["b"]


def test_eliminar_eventos_revierte_si_no_puede_guardar():
    W = VentanaCalendario.__new__(VentanaCalendario)
    W.Eventos = [{"id": "a"}, {"id": "b"}]
    W._GuardarEventos = lambda: False
    W.Dibujar = lambda: None
    assert W.EliminarEventos(["a"]) is False
    assert [E["id"] for E in W.Eventos] == ["a", "b"]


def test_texto_evento_chat_muestra_am_pm():
    Evento = _Evento()
    Evento["origen"] = "chat"
    assert VentanaCalendario._TextoEvento(Evento).startswith(
        "9:00–11:00 am")


def test_recargar_relee_y_redibuja():
    W = VentanaCalendario.__new__(VentanaCalendario)
    Llamadas = []
    W._CargarEventos = lambda: [{"id": "nuevo", "titulo": "Chat"}]
    W.Dibujar = lambda: Llamadas.append("dibujar")
    W._RefrescarNotas = lambda: Llamadas.append("notas")
    W.Recargar()
    assert W.Eventos == [{"id": "nuevo", "titulo": "Chat"}]
    assert Llamadas == ["dibujar", "notas"]


def test_editar_conserva_avisos_y_cambiar_hora_los_reinicia():
    Original = _Evento()
    Original.update({"avisado_inicio": True, "avisado_fin": True})
    Conservado = CombinarEvento(
        Original, datetime.date(2026, 12, 15), "Estudiar más",
        "09:00", "Con más detalle")
    assert Conservado["avisado_inicio"] is True
    assert Conservado["avisado_fin"] is True
    Reiniciado = CombinarEvento(
        Original, datetime.date(2026, 12, 15), "Estudiar", "10:00", "")
    assert Reiniciado["avisado_inicio"] is False
    assert Reiniciado["avisado_fin"] is False


def test_reemplazar_eventos_plan_conserva_manual_y_fuera_de_rango():
    W = VentanaCalendario.__new__(VentanaCalendario)
    Almacen = [
        {"id": "manual", "fecha": "2026-12-17", "titulo": "Manual"},
        {"id": "viejo", "fecha": "2026-12-17", "titulo": "Viejo",
         "origen": "planifica"},
        {"id": "fuera", "fecha": "2027-01-02", "titulo": "Fuera",
         "origen": "planifica"},
    ]
    W.Eventos = []
    W._CargarEventos = lambda: [dict(E) for E in Almacen]
    def Guardar():
        Almacen[:] = [dict(E) for E in W.Eventos]
        return True
    W._GuardarEventos = Guardar
    W.Dibujar = lambda: None
    W._RefrescarNotas = lambda: None
    Nuevo = {"id": "nuevo", "fecha": "2026-12-17", "titulo": "Nuevo",
             "origen": "planifica"}
    assert W.ReemplazarEventosPlan(
        [Nuevo], datetime.date(2026, 12, 17),
        datetime.date(2026, 12, 31), datetime.date(2026, 12, 17))
    assert [E["id"] for E in Almacen] == ["manual", "fuera", "nuevo"]


def test_reemplazar_eventos_plan_restaura_si_falla_el_guardado():
    W = VentanaCalendario.__new__(VentanaCalendario)
    Almacen = [{"id": "viejo", "fecha": "2026-12-17", "titulo": "Viejo",
                "origen": "planifica"}]
    W.Eventos = []
    W._CargarEventos = lambda: [dict(E) for E in Almacen]
    W._GuardarEventos = lambda: False
    W.Dibujar = lambda: None
    W._RefrescarNotas = lambda: None
    assert W.ReemplazarEventosPlan(
        [{"id": "nuevo", "fecha": "2026-12-17", "titulo": "Nuevo"}],
        datetime.date(2026, 12, 17), datetime.date(2026, 12, 31),
        datetime.date(2026, 12, 17)) is False
    assert [E["id"] for E in W.Eventos] == ["viejo"]
