"""Política de permisos de terminal: completo y escritura en el espacio."""
import pytest

from ia.codigo import agente_venus as AV
from ia.codigo import control


@pytest.fixture
def espacio(tmp_path, monkeypatch):
    monkeypatch.setattr(control, "EspacioTrabajo", lambda: tmp_path)
    monkeypatch.setattr(control, "InternetActiva", True)
    return tmp_path


def test_acceso_completo_nunca_pide_confirmacion(espacio):
    assert control.RequiereConfirmacionTerminal(
        "rm -rf /home/emmanuel/algo", "completo") is False
    assert control.RequiereConfirmacionTerminal(
        "rm -rf /", "completo") is False


def test_escritura_dentro_del_espacio_no_pide_confirmacion(espacio):
    assert control.RequiereConfirmacionTerminal(
        "rm -rf archivo.txt", "escritura") is False
    assert control.RequiereConfirmacionTerminal(
        "mv a.txt b.txt", "escritura") is False


def test_escritura_fuera_del_espacio_si_pide_confirmacion(espacio):
    assert control.RequiereConfirmacionTerminal(
        "rm -rf /home/emmanuel/algo", "escritura") is True


def test_leer_fuera_del_espacio_no_es_una_escritura(espacio):
    assert control.RequiereConfirmacionTerminal(
        "cat /home/emmanuel/archivo.txt", "escritura") is False


def _AgenteVenus(Acceso, Confirmar):
    Agente = AV.AgenteVenus.__new__(AV.AgenteVenus)
    Agente.Acceso = Acceso
    Agente.Confirmar = Confirmar
    Agente.AlProgreso = None
    return Agente


def test_agente_venus_completo_no_pregunta(espacio):
    Llamadas = []

    def Confirmar(*Args, **K):
        Llamadas.append(Args)
        return True

    Agente = _AgenteVenus("completo", Confirmar)
    assert Agente._PermitirTerminal("rm -rf /home/emmanuel/algo") is True
    assert Llamadas == []


def test_agente_venus_escritura_dentro_no_pregunta(espacio):
    Llamadas = []
    Agente = _AgenteVenus(
        "escritura", lambda *A, **K: Llamadas.append(A) or True)
    assert Agente._PermitirTerminal("rm -rf archivo.txt") is True
    assert Llamadas == []


def test_agente_venus_escritura_fuera_pregunta(espacio):
    Llamadas = []
    Agente = _AgenteVenus(
        "escritura", lambda *A, **K: Llamadas.append(A) or True)
    assert Agente._PermitirTerminal("rm -rf /home/emmanuel/algo") is True
    assert len(Llamadas) == 1
    assert "fuera del espacio de trabajo" in Llamadas[0][0]


def test_agente_venus_lectura_sigue_bloqueando(espacio):
    Agente = _AgenteVenus("lectura", lambda *A, **K: True)
    assert Agente._PermitirTerminal("rm -rf archivo.txt") is False
