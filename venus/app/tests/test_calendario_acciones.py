"""Acciones de calendario propuestas por la consola."""
import datetime
import json

import pytest

from venus import calendario_acciones as C
from venus import reminders


def _Evento(Id="e1", Fecha="2026-12-16", Titulo="Estudio", Hora="09:00",
            HoraFin="10:00", Alarma=True):
    return {
        "id": Id, "fecha": Fecha, "titulo": Titulo, "hora": Hora,
        "hora_fin": HoraFin, "nota": "", "avisado": False,
        "alarma": Alarma, "origen": "planifica",
    }


def _Accion(Datos):
    return {"acciones": [Datos]}


def _Texto(Accion):
    return ("Voy a prepararlo.\n[ACCIONES_CALENDARIO]\n"
            + json.dumps(Accion, ensure_ascii=False)
            + "\n[/ACCIONES_CALENDARIO]")


def test_separar_acciones_quita_los_marcadores():
    Texto = _Texto(_Accion(
        {"accion": "crear", "fecha": "2026-12-17", "inicio": "18:00",
         "fin": "19:00", "titulo": "Cita", "nota": "", "alarma": False}))
    Limpio, Acciones, Error = C.SepararAcciones(Texto)
    assert Limpio == "Voy a prepararlo."
    assert Error == ""
    assert Acciones == [{"accion": "crear", "fecha": "2026-12-17",
                         "inicio": "18:00", "fin": "19:00",
                         "titulo": "Cita", "nota": "", "alarma": False}]


def test_separar_acciones_acepta_bloque_en_cerca():
    Datos = _Accion({"accion": "borrar", "id": "e1"})
    Texto = ("```json\n[ACCIONES_CALENDARIO]\n"
             + json.dumps(Datos) + "\n[/ACCIONES_CALENDARIO]\n```")
    Limpio, Acciones, Error = C.SepararAcciones(Texto)
    assert Limpio == ""
    assert Error == ""
    assert Acciones == [{"accion": "borrar", "id": "e1"}]


def test_separar_acciones_invalidas_no_devuelve_acciones():
    Texto = "Voy a prepararlo.\n[ACCIONES_CALENDARIO]\n{roto\n[/ACCIONES_CALENDARIO]"
    Limpio, Acciones, Error = C.SepararAcciones(Texto)
    assert Limpio == "Voy a prepararlo."
    assert Acciones == []
    assert "no se pudo interpretar" in Error


def test_prepara_crear_evento():
    Resultado = C.PrepararAcciones([
        {"accion": "crear", "fecha": "2026-12-17", "inicio": "6:30 pm",
         "fin": "7:15 pm", "titulo": "Cita", "nota": "Llevar carpeta",
         "alarma": True},
    ], [])
    assert len(Resultado["eventos"]) == 1
    Evento = Resultado["eventos"][0]
    assert Evento["fecha"] == "2026-12-17"
    assert Evento["hora"] == "18:30"
    assert Evento["hora_fin"] == "19:15"
    assert Evento["titulo"] == "Cita"
    assert Evento["nota"] == "Llevar carpeta"
    assert Evento["alarma"] is True
    assert Evento["origen"] == "chat"
    assert "Crear «Cita»" in Resultado["resumen"]
    assert "con alarma" in Resultado["resumen"]


def test_prepara_evento_de_todo_el_dia():
    Resultado = C.PrepararAcciones([
        {"accion": "crear", "fecha": "2026-12-17", "titulo": "Cumpleaños",
         "alarma": False},
    ], [])
    Evento = Resultado["eventos"][0]
    assert Evento["hora"] == ""
    assert Evento["hora_fin"] == ""
    assert "todo el día" in Resultado["resumen"]


def test_rechaza_crear_duplicado():
    Existente = _Evento(Titulo="Cita", Hora="18:30", HoraFin="19:15")
    with pytest.raises(C.ErrorCalendario, match="Ya existe un evento igual"):
        C.PrepararAcciones([
            {"accion": "crear", "fecha": "2026-12-16",
             "inicio": "18:30", "fin": "19:15", "titulo": "Cita",
             "alarma": False},
        ], [Existente])


def test_avisa_solapamiento_al_crear():
    Resultado = C.PrepararAcciones([
        {"accion": "crear", "fecha": "2026-12-16",
         "inicio": "09:30", "fin": "10:30", "titulo": "Otra",
         "alarma": False},
    ], [_Evento()])
    assert Resultado["avisos"]
    assert "Estudio" in Resultado["avisos"][0]


def test_editar_evento_conserva_metadatos_y_cambia_hora():
    Original = _Evento()
    Original["plan_id"] = "plan1"
    Resultado = C.PrepararAcciones([
        {"accion": "editar", "id": "e1",
         "cambios": {"inicio": "10:00", "fin": "11:00"}},
    ], [Original])
    Evento = Resultado["eventos"][0]
    assert Evento["hora"] == "10:00"
    assert Evento["hora_fin"] == "11:00"
    assert Evento["id"] == "e1"
    assert Evento["plan_id"] == "plan1"
    assert Evento["origen"] == "planifica"
    assert "9:00–10:00 am → 10:00–11:00 am" in Resultado["resumen"]


def test_editar_evento_cambia_titulo_y_mantiene_hora():
    Resultado = C.PrepararAcciones([
        {"accion": "editar", "id": "e1",
         "cambios": {"titulo": "Estudiar más"}},
    ], [_Evento()])
    Evento = Resultado["eventos"][0]
    assert Evento["titulo"] == "Estudiar más"
    assert Evento["hora"] == "09:00"
    assert "título" in Resultado["resumen"]


def test_editar_por_titulo_y_fecha_sin_id():
    Resultado = C.PrepararAcciones([
        {"accion": "editar", "fecha": "2026-12-16", "titulo": "Estudio",
         "cambios": {"titulo": "Estudiar"}},
    ], [_Evento()])
    assert Resultado["eventos"][0]["titulo"] == "Estudiar"


def test_rechaza_editar_sin_cambios_reales():
    with pytest.raises(C.ErrorCalendario, match="no cambia"):
        C.PrepararAcciones([
            {"accion": "editar", "id": "e1",
             "cambios": {"titulo": "Estudio"}},
        ], [_Evento()])


def test_rechaza_hora_final_anterior_a_la_inicial():
    with pytest.raises(C.ErrorCalendario, match="termina antes"):
        C.PrepararAcciones([
            {"accion": "editar", "id": "e1",
             "cambios": {"inicio": "11:00", "fin": "10:00"}},
        ], [_Evento()])


def test_rechaza_id_inexistente():
    with pytest.raises(C.ErrorCalendario, match="No encontré"):
        C.PrepararAcciones([
            {"accion": "editar", "id": "otro", "cambios": {"titulo": "X"}},
        ], [_Evento()])


def test_borrar_evento():
    Resultado = C.PrepararAcciones([
        {"accion": "borrar", "id": "e1"},
    ], [_Evento()])
    assert Resultado["eventos"] == []
    assert "Borrar «Estudio»" in Resultado["resumen"]


def test_aplicar_acciones_escribe_el_archivo(tmp_path, monkeypatch):
    Ruta = tmp_path / "calendario.json"
    Ruta.write_text(json.dumps([_Evento()], ensure_ascii=False),
                    encoding="utf-8")
    monkeypatch.setattr(reminders, "RutaEventosCalendario", Ruta)
    Resultado = C.AplicarAcciones([
        {"accion": "editar", "id": "e1",
         "cambios": {"titulo": "Estudiar"}},
        {"accion": "crear", "fecha": "2026-12-17", "inicio": "18:00",
         "fin": "19:00", "titulo": "Gimnasio", "alarma": False},
    ])
    Datos = json.loads(Ruta.read_text(encoding="utf-8"))
    assert len(Datos) == 2
    assert Datos[0]["titulo"] == "Estudiar"
    assert Datos[1]["titulo"] == "Gimnasio"
    assert len(Resultado["operaciones"]) == 2


def test_aplicar_no_cambia_si_previsualizacion_falla(tmp_path, monkeypatch):
    Ruta = tmp_path / "calendario.json"
    Original = json.dumps([_Evento()], ensure_ascii=False)
    Ruta.write_text(Original, encoding="utf-8")
    monkeypatch.setattr(reminders, "RutaEventosCalendario", Ruta)
    with pytest.raises(C.ErrorCalendario):
        C.AplicarAcciones([{"accion": "borrar", "id": "no-existe"}])
    assert Ruta.read_text(encoding="utf-8") == Original


def _FalsaChat():
    from venus.ui.chat import VentanaMemoriza
    Inst = VentanaMemoriza.__new__(VentanaMemoriza)
    Inst.VentanaMemoriza = None
    Inst.Mensajes = []
    Inst.Otra = []
    def AgregarTexto(Quien, Texto, *A, **K):
        Inst.Mensajes.append((Quien, Texto))
    Inst.AgregarTexto = AgregarTexto
    Inst._RefrescarCalendario = lambda: Inst.Otra.append("refresh")
    return Inst


def test_confirmacion_aplica_cambios_si_acepta(tmp_path, monkeypatch):
    import venus.ui.chat as Chat
    Ruta = tmp_path / "calendario.json"
    Ruta.write_text("[]", encoding="utf-8")
    monkeypatch.setattr(reminders, "RutaEventosCalendario", Ruta)
    monkeypatch.setattr(Chat.messagebox, "askyesno", lambda *A, **K: True)
    Inst = _FalsaChat()
    Inst._ConfirmarAccionesCalendario([
        {"accion": "crear", "fecha": "2026-12-17", "inicio": "18:00",
         "fin": "19:00", "titulo": "Cita", "alarma": False},
    ])
    Datos = json.loads(Ruta.read_text(encoding="utf-8"))
    assert Datos[0]["titulo"] == "Cita"
    assert Inst.Otra == ["refresh"]
    assert any("Listo. Apliqué" in T for _Q, T in Inst.Mensajes)


def test_confirmacion_no_aplica_si_cancela(tmp_path, monkeypatch):
    import venus.ui.chat as Chat
    Ruta = tmp_path / "calendario.json"
    Ruta.write_text("[]", encoding="utf-8")
    monkeypatch.setattr(reminders, "RutaEventosCalendario", Ruta)
    monkeypatch.setattr(Chat.messagebox, "askyesno", lambda *A, **K: False)
    Inst = _FalsaChat()
    Inst._ConfirmarAccionesCalendario([
        {"accion": "crear", "fecha": "2026-12-17", "inicio": "18:00",
         "fin": "19:00", "titulo": "Cita", "alarma": False},
    ])
    assert json.loads(Ruta.read_text(encoding="utf-8")) == []
    assert Inst.Otra == []
    assert any("No se aplicaron" in T for _Q, T in Inst.Mensajes)


def test_el_bloque_sobrevive_al_limpiador_de_respuestas():
    from venus import text
    Datos = _Accion({"accion": "borrar", "id": "e1"})
    Texto = _Texto(Datos)
    Limpio = text.LimpiarRespuesta(Texto)
    assert "[ACCIONES_CALENDARIO]" in Limpio
    assert '"accion": "borrar"' in Limpio
    Visible, Acciones, Error = C.SepararAcciones(Limpio)
    assert Error == ""
    assert Acciones == [{"accion": "borrar", "id": "e1"}]
    assert Visible == "Voy a prepararlo."


def test_editar_horario_reinicia_ambos_avisos():
    Evento = _Evento()
    Evento.update({"avisado_inicio": True, "avisado_fin": True})
    Resultado = C.PrepararAcciones([
        {"accion": "editar", "id": "e1",
         "cambios": {"inicio": "10:00", "fin": "11:00"}},
    ], [Evento])
    Nuevo = Resultado["eventos"][0]
    assert Nuevo["avisado_inicio"] is False
    assert Nuevo["avisado_fin"] is False
    assert Nuevo["avisado"] is False
