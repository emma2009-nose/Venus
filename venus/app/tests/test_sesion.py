"""Tests del preflight de sesión."""
from types import SimpleNamespace

from ia.codigo import sesion


def _P(Rol, Modelo="gemini-2.0", Tipo="web", Navegador="auto", Id=4):
    return SimpleNamespace(
        Rol=Rol, Modelo=Modelo, Tipo=Tipo, SitioWeb="https://gemini.google.com",
        NavegadorWeb=Navegador, Id=Id, Alias="", Lista=lambda: True)


def test_web_propia_es_problema(monkeypatch):
    monkeypatch.setattr(sesion, "CargarTodas",
                        lambda **K: [_P("P", Navegador="")])
    Inf = sesion.Preflight(Modo="venus")
    assert any("propio de Venus" in P for P in Inf["problemas"])


def test_web_real_no_es_problema(monkeypatch):
    monkeypatch.setattr(sesion, "CargarTodas",
                        lambda **K: [_P("P", Navegador="auto")])
    Inf = sesion.Preflight(Modo="venus")
    assert Inf["problemas"] == []
    assert any("navegador real" in A for A in Inf["avisos"])


def test_faltantes_reflejan_roles(monkeypatch):
    monkeypatch.setattr(sesion, "CargarTodas", lambda **K: [_P("P")])
    Inf = sesion.Preflight()
    assert Inf["faltantes"] == ["C", "R1", "R2"]


def test_texto_incluye_roles(monkeypatch):
    monkeypatch.setattr(sesion, "CargarTodas", lambda **K: [_P("P")])
    Texto = sesion.Texto(sesion.Preflight())
    assert "P:" in Texto
    assert "C: (sin configurar)" in Texto


def test_orquestador_emite_problema_de_sesion(monkeypatch):
    import ia.codigo.flujo as F
    from ia.codigo import sesion as S

    Llamadas = []

    def FalsoPreflight(Modo=None):
        Llamadas.append(Modo)
        return {"roles": {}, "faltantes": [], "avisos": ["a"],
                "problemas": ["P en web sin sesión"],
                "sugerencias": [], "modo": Modo}

    monkeypatch.setattr(S, "Preflight", FalsoPreflight)
    Avisos = []
    O = F.Orquestador(Modo="normal", AlProgreso=Avisos.append)
    O._PrepararSesion()
    O._PrepararSesion()  # idempotente: no repite el preflight
    assert Llamadas == ["normal"]
    assert O.InformeSesion()["problemas"] == ["P en web sin sesión"]
    assert any("Sesión: P en web sin sesión" in A for A in Avisos)
