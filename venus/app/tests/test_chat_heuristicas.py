"""Heurísticas del chat: enrutado a terminal y pie de la consola."""
import types

from venus.ui import chat as chat_mod
from venus.ui.chat import VentanaMemoriza


def test_pregunta_sobre_el_escritorio_va_a_terminal():
    assert VentanaMemoriza._PareceTareaDeTerminal("q hay en mi escritorio?")
    assert VentanaMemoriza._PareceTareaDeTerminal("muéstrame las descargas")
    assert VentanaMemoriza._PareceTareaDeTerminal("qué hay en ~/Documentos")


def test_chat_normal_no_va_a_terminal():
    assert not VentanaMemoriza._PareceTareaDeTerminal("¿qué es un bucle for?")
    assert not VentanaMemoriza._PareceTareaDeTerminal("escríbeme un poema")


def test_pie_web_recomienda_pro(monkeypatch):
    P = types.SimpleNamespace(Rol="P", Tipo="web")
    monkeypatch.setattr(chat_mod, "CargarTodas", lambda: [P])
    assert VentanaMemoriza._PWeb()
    assert "Pro" in VentanaMemoriza.PIE_WEB


def test_pie_normal_sin_web(monkeypatch):
    P = types.SimpleNamespace(Rol="P", Tipo="api")
    monkeypatch.setattr(chat_mod, "CargarTodas", lambda: [P])
    assert not VentanaMemoriza._PWeb()
