"""Contexto de calendario para la consola del chat."""
import datetime
import json

import pytest

from venus import reminders
from venus.calendario_contexto import ContextoCalendario, ReglasCalendario
from venus.ui.chat import VentanaMemoriza


def _Escribir(Ruta, Eventos):
    Ruta.write_text(json.dumps(Eventos, ensure_ascii=False), encoding="utf-8")


def test_contexto_incluye_hoy_y_siete_dias(tmp_path, monkeypatch):
    Ruta = tmp_path / "calendario.json"
    _Escribir(Ruta, [
        {"id": "evt-1", "fecha": "2026-12-16", "hora": "09:45",
         "hora_fin": "10:30", "titulo": "Trabajo"},
        {"fecha": "2026-12-17", "hora": "", "titulo": "Cumpleaños"},
        {"fecha": "2026-12-23", "hora": "18:00", "hora_fin": "19:00",
         "titulo": "Dentista"},
        {"fecha": "2026-12-24", "hora": "09:00", "titulo": "Fuera"},
    ])
    monkeypatch.setattr(reminders, "RutaEventosCalendario", Ruta)
    Texto = ContextoCalendario(
        Ahora=datetime.datetime(2026, 12, 16, 9, 58))
    assert "Hoy es miércoles 16 de diciembre de 2026" in Texto
    assert "son las 9:58 am" in Texto
    assert "9:45–10:30 am · Trabajo" in Texto
    assert "todo el día · Cumpleaños" in Texto
    assert "6:00–7:00 pm · Dentista" in Texto
    assert "Fuera" not in Texto
    assert "Trabajo" in Texto.split("[/CALENDARIO]")[0]
    assert "[id: evt-1]" in Texto
    assert "ACCIONES DE CALENDARIO" not in Texto
    assert "[ACCIONES_CALENDARIO]" not in Texto


def test_contexto_sin_eventos(tmp_path, monkeypatch):
    Ruta = tmp_path / "calendario.json"
    monkeypatch.setattr(reminders, "RutaEventosCalendario", Ruta)
    Texto = ContextoCalendario(
        Ahora=datetime.datetime(2026, 12, 16, 9, 58))
    assert "- Ninguno." in Texto
    assert "No inventes eventos" in Texto


def test_contexto_avisa_calendario_danado(tmp_path, monkeypatch):
    Ruta = tmp_path / "calendario.json"
    Ruta.write_text("{esto no es json", encoding="utf-8")
    monkeypatch.setattr(reminders, "RutaEventosCalendario", Ruta)
    Texto = ContextoCalendario(
        Ahora=datetime.datetime(2026, 12, 16, 9, 58))
    assert "No se pudo leer el calendario" in Texto
    assert "dañado" in Texto
    assert "No inventes eventos" in Texto


def test_contexto_relee_el_calendario_en_cada_llamada(tmp_path, monkeypatch):
    Ruta = tmp_path / "calendario.json"
    _Escribir(Ruta, [])
    monkeypatch.setattr(reminders, "RutaEventosCalendario", Ruta)
    Ahora = datetime.datetime(2026, 12, 16, 9, 58)
    assert "Nuevo" not in ContextoCalendario(Ahora=Ahora)
    _Escribir(Ruta, [{"fecha": "2026-12-16", "hora": "10:00",
                      "titulo": "Nuevo"}])
    assert "Nuevo" in ContextoCalendario(Ahora=Ahora)


def test_lector_distingue_archivo_ausente_de_danado(tmp_path, monkeypatch):
    Ruta = tmp_path / "calendario.json"
    monkeypatch.setattr(reminders, "RutaEventosCalendario", Ruta)
    assert reminders.LeerEventosCalendarioConError() == ([], "")
    Ruta.write_text("[]", encoding="utf-8")
    assert reminders.LeerEventosCalendarioConError() == ([], "")
    Ruta.write_text("{roto", encoding="utf-8")
    Eventos, Error = reminders.LeerEventosCalendarioConError()
    assert Eventos == []
    assert Error


def test_solo_normal_y_profesor_reciben_calendario(monkeypatch):
    Inst = VentanaMemoriza.__new__(VentanaMemoriza)
    Inst._ContextoCalendario = lambda: "[CALENDARIO]\nevento\n[/CALENDARIO]"
    assert "[CALENDARIO]" in Inst._PreguntaConCalendario(
        "¿Qué tengo hoy?", "normal", False, False)
    assert "[CALENDARIO]" in Inst._PreguntaConCalendario(
        "¿Qué tengo hoy?", "profesor", False, False)
    assert "[CALENDARIO]" not in Inst._PreguntaConCalendario(
        "¿Qué tengo hoy?", "venus", False, False)
    assert "[CALENDARIO]" not in Inst._PreguntaConCalendario(
        "¿Qué tengo hoy?", "generacion", False, False)
    assert "[CALENDARIO]" not in Inst._PreguntaConCalendario(
        "abre la terminal", "normal", False, True)
    assert "[CALENDARIO]" not in Inst._PreguntaConCalendario(
        "resumen especial", "normal", True, False)
    assert "REGLAS DEL CALENDARIO" in Inst._ReglasCalendario(
        "normal", False, False)
    assert "REGLAS DEL CALENDARIO" in Inst._ReglasCalendario(
        "profesor", False, False)
    assert Inst._ReglasCalendario("venus", False, False) == ""
    assert Inst._ReglasCalendario("normal", True, False) == ""
    assert Inst._ReglasCalendario("normal", False, True) == ""


def test_reglas_de_calendario_van_aparte_de_los_datos():
    Texto = ReglasCalendario()
    assert "ACCIONES DE CALENDARIO" in Texto
    assert '"accion":"crear"' in Texto
    assert '"accion":"editar"' in Texto
    assert '"accion":"borrar"' in Texto
    assert "No afirmes que ya lo hiciste" in Texto
    assert "No uses recurrencias" in Texto
    assert "No digas que no tienes acceso" in Texto
    assert "versiones antiguas de Venus" in Texto


def _RespuestaConAccion():
    return (
        'Preparé el cambio.\n'
        '[ACCIONES_CALENDARIO]\n'
        '{"acciones":[{"accion":"borrar","id":"e1"}]}\n'
        '[/ACCIONES_CALENDARIO]'
    )


def test_respuesta_de_normal_extrae_acciones():
    from venus.ui.chat import VentanaMemoriza
    Visible, Acciones, Error = VentanaMemoriza._SepararRespuestaCalendario(
        _RespuestaConAccion(), True, False, "normal")
    assert Visible == "Preparé el cambio."
    assert Acciones == [{"accion": "borrar", "id": "e1"}]
    assert Error == ""


def test_respuesta_de_venus_no_extrae_acciones():
    from venus.ui.chat import VentanaMemoriza
    Texto = _RespuestaConAccion()
    assert VentanaMemoriza._SepararRespuestaCalendario(
        Texto, False, False, "venus") == (Texto, [], "")


def test_respuesta_solo_de_acciones_tiene_texto_de_respaldo():
    from venus.ui.chat import VentanaMemoriza
    Texto = (
        '[ACCIONES_CALENDARIO]\n'
        '{"acciones":[{"accion":"borrar","id":"e1"}]}\n'
        '[/ACCIONES_CALENDARIO]'
    )
    Visible, Acciones, Error = VentanaMemoriza._SepararRespuestaCalendario(
        Texto, True, False, "profesor")
    assert Visible == "Preparé estos cambios para tu calendario:"
    assert Acciones == [{"accion": "borrar", "id": "e1"}]
    assert Error == ""
