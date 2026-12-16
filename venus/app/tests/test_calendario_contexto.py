"""Contexto de calendario para la consola del chat."""
import datetime
import json

import pytest

from venus import reminders
from venus.calendario_contexto import ContextoCalendario
from venus.ui.chat import VentanaMemoriza


def _Escribir(Ruta, Eventos):
    Ruta.write_text(json.dumps(Eventos, ensure_ascii=False), encoding="utf-8")


def test_contexto_incluye_hoy_y_siete_dias(tmp_path, monkeypatch):
    Ruta = tmp_path / "calendario.json"
    _Escribir(Ruta, [
        {"fecha": "2026-12-16", "hora": "09:45", "hora_fin": "10:30",
         "titulo": "Trabajo"},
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
    assert "no debes responder que no tienes acceso" in Texto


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
