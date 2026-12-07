"""Regresión: la ventana del chat debe tener la guardia de chat web."""
from types import SimpleNamespace

from venus.ui import chat
from venus.ui.chat import VentanaMemoriza


def test_ventana_tiene_guardia_de_chat_web():
    assert hasattr(VentanaMemoriza, "_PWebSinChat")


def test_guardia_detecta_p_web_sin_chat(monkeypatch):
    from ia.codigo import proveedores
    P = SimpleNamespace(Rol="P", Tipo="web", ChatWeb="", Lista=lambda: True)
    monkeypatch.setattr(proveedores, "CargarTodas", lambda **K: [P])
    assert VentanaMemoriza._PWebSinChat() is not None


def test_guardia_permite_p_web_con_chat(monkeypatch):
    from ia.codigo import proveedores
    P = SimpleNamespace(Rol="P", Tipo="web", ChatWeb="tesis",
                        Lista=lambda: True)
    monkeypatch.setattr(proveedores, "CargarTodas", lambda **K: [P])
    assert VentanaMemoriza._PWebSinChat() is None
