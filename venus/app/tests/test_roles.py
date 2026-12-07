"""Tests del cableado de roles."""
from types import SimpleNamespace

from ia.codigo import roles


def _P(Rol="P", Tipo="api", Activa=True, Chat=""):
    return SimpleNamespace(Rol=Rol, Tipo=Tipo, ChatWeb=Chat,
                           Lista=lambda: Activa)


def test_presentes_y_faltantes():
    Proveedores = [_P("P"), _P("C", Activa=False), _P("R1")]
    assert set(roles.Presentes(Proveedores)) == {"P", "R1"}
    assert roles.Faltantes(Proveedores) == ["C"]


def test_p_web_sin_chat():
    assert roles.PWebSinChat([_P("P", "web", Chat="")]) is not None
    assert roles.PWebSinChat([_P("P", "web", Chat="tesis")]) is None
    assert roles.PWebSinChat([_P("P", "api")]) is None
