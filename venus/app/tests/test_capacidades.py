"""Tests del registro de capacidades de modelos."""
from types import SimpleNamespace

from ia.codigo import capacidades


def _P(Modelo="", Tipo="api", SitioWeb="", Rol="P", Id=4):
    return SimpleNamespace(Modelo=Modelo, Tipo=Tipo, SitioWeb=SitioWeb,
                           Rol=Rol, Id=Id, Alias="", Lista=lambda: True)


def test_de_modelo_conocido():
    Cap = capacidades.De(_P("gemini-2.0-flash", Tipo="web"))
    assert Cap["conocido"] is True
    assert Cap["vision"] is True
    assert Cap["contexto"] >= 1_000_000
    assert Cap["costo"] == 0  # web no cuesta API


def test_de_modelo_desconocido_usa_defecto():
    Cap = capacidades.De(_P("modelo-inventado"))
    assert Cap["conocido"] is False
    assert Cap["contexto"] == capacidades.DEFECTO["contexto"]
    assert Cap["vision"] is False


def test_describe_con_contexto():
    assert "ctx" in capacidades.Describir(_P("deepseek-chat"))


def test_puntaje_prefiere_general_para_p():
    Fuerte = capacidades.De(_P("claude"))
    Debil = capacidades.De(_P("phi-3"))
    assert capacidades.Puntaje("P", Fuerte) > capacidades.Puntaje("P", Debil)


def test_sugerencias_detecta_mejor_p():
    Proveedores = [
        _P("phi-3", Rol="P", Id=4),
        _P("claude", Rol="R1", Id=2),
    ]
    Ideas = capacidades.Sugerencias(Proveedores)
    assert any("mejor que P" in Idea for Idea in Ideas)


def test_sin_proveedores_no_sugiere():
    assert capacidades.Sugerencias([]) == []
