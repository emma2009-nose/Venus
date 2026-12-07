"""Tests del modo Venus cuando P está en web (sin R ni C)."""
from types import SimpleNamespace

import pytest

import ia.codigo.flujo as F


def _Proveedor(Rol="P", Tipo="web"):
    return SimpleNamespace(
        Rol=Rol, Tipo=Tipo, Lista=lambda: True, Id=4, Prompts=[],
        Alias="", BaseUrl="", ApiKey="", Modelo="", TimeoutWeb=180,
        SitioWeb="", NavegadorWeb="auto")


def _Orquestador(monkeypatch, Modo="venus", Tipo="web"):
    monkeypatch.setattr(F, "Completa", lambda Ids: tuple(Ids) == (4,))
    monkeypatch.setattr(F, "NodoIA", lambda P: SimpleNamespace(Proveedor=P))
    monkeypatch.setattr(F, "CargarTodas",
                        lambda **K: [_Proveedor("P", Tipo)])
    O = F.Orquestador(Modo=Modo)
    O._Verificar()
    return O


def test_venus_en_web_permite_solo_p(monkeypatch):
    O = _Orquestador(monkeypatch, "venus", "web")
    assert O._VenusWeb is True
    assert O._SoloP is True


def test_normal_en_web_no_activa_venus(monkeypatch):
    O = _Orquestador(monkeypatch, "normal", "web")
    assert O._VenusWeb is False


def test_pipeline_venus_solo_p_en_orden(monkeypatch):
    O = F.Orquestador(Modo="venus")
    O.Cambios = []
    O._Cuerpo = lambda *A, **K: "cuerpo"
    O._Avisar = lambda M: None
    Llamadas = []

    def Falso(Rol, Paso, Cuerpo):
        Llamadas.append((Rol, Paso))
        return {"PLAN": "P", "BORRADOR": "B",
                "AMPLIAR": "A", "ENTREGAR": "F"}[Paso]

    O._Llamar = Falso
    assert O._ModoVenusSoloP("hola", []) == "F"
    assert [Paso for _Rol, Paso in Llamadas] == [
        "PLAN", "BORRADOR", "AMPLIAR", "ENTREGAR"]
    assert all(Rol == "P" for Rol, _Paso in Llamadas)


def test_pipeline_venus_solo_p_cae_al_ampliado(monkeypatch):
    O = F.Orquestador(Modo="venus")
    O.Cambios = []
    O._Cuerpo = lambda *A, **K: "cuerpo"
    O._Avisar = lambda M: None

    def Falso(Rol, Paso, Cuerpo):
        return "" if Paso == "ENTREGAR" else {
            "PLAN": "P", "BORRADOR": "B", "AMPLIAR": "A"}[Paso]

    O._Llamar = Falso
    assert O._ModoVenusSoloP("hola", []) == "A"
    assert any("ENTREGAR" in Aviso for Aviso in O.Cambios)
