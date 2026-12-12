"""Protección de Enviar/Detener y overlay del guardián."""
import os
import tkinter as tk

import pytest

from ia.codigo import control
from venus.ui.guardian_clics import GuardianClics


class DispositivoFalso:
    def __init__(self):
        self.Movido = None
        self.Clics = 0
    def Mover(self, X, Y, Ancho, Alto):
        self.Movido = (X, Y)
    def Click(self, Boton="izq"):
        self.Clics += 1


def _Preparar(monkeypatch):
    Dispositivo = DispositivoFalso()
    monkeypatch.setattr(control.Dispositivo, "Obtener", lambda: Dispositivo)
    control.ZonasProtegidasInfo = [{
        "nombre": "Enviar", "motivo": "está protegido.",
        "rect": (100, 100, 80, 40),
    }]
    control.ZonasProtegidas = [(100, 100, 80, 40)]
    control.AntesDeClic = None
    control.DespuesDeClic = None
    return Dispositivo


def test_bloquea_clic_en_zona_protegida(monkeypatch):
    Dispositivo = _Preparar(monkeypatch)
    Salida = control.EjecutarAccion(
        {"tipo": "click", "x": 120, "y": 120}, {"ancho": 1920, "alto": 1080})
    assert "BLOQUEADO" in Salida
    assert "Enviar" in Salida
    assert Dispositivo.Clics == 0


def test_permite_clic_fuera(monkeypatch):
    Dispositivo = _Preparar(monkeypatch)
    Salida = control.EjecutarAccion(
        {"tipo": "click", "x": 400, "y": 400}, {"ancho": 1920, "alto": 1080})
    assert "OK" in Salida
    assert Dispositivo.Clics == 1


def test_guarda_limpia_despues_del_clic(monkeypatch):
    _Preparar(monkeypatch)
    Vistos = []
    control.AntesDeClic = lambda: Vistos.append("antes") or True
    control.DespuesDeClic = lambda: Vistos.append("despues")
    control.EjecutarAccion(
        {"tipo": "click", "x": 400, "y": 400}, {"ancho": 1920, "alto": 1080})
    assert Vistos == ["antes", "despues"]


pytestmark_tk = pytest.mark.skipif(
    not os.environ.get("DISPLAY"), reason="necesita Tk")


@pytest.fixture
def Raiz():
    try:
        V = tk.Tk()
    except tk.TclError:
        pytest.skip("no se pudo abrir Tk")
    V.withdraw()
    yield V
    try:
        V.destroy()
    except tk.TclError:
        pass


def test_guardian_crea_y_quita_overlays(Raiz):
    Zonas = [{"nombre": "Enviar", "motivo": "x",
              "rect": (10, 10, 80, 40)}]
    G = GuardianClics(Raiz, lambda: Zonas)
    assert G._Crear() is True
    assert len(G._Overlays) == 1
    G._Quitar()
    assert not G._Overlays
    G.cerrar()


def test_cerrar_chat_bloqueado():
    from types import SimpleNamespace
    from venus.ui.chat import VentanaMemoriza
    control.CierreBloqueado = True
    try:
        VentanaMemoriza._CerrarChat(SimpleNamespace())
    finally:
        control.CierreBloqueado = False


def test_cerrar_principal_bloqueado():
    from types import SimpleNamespace
    from venus.ui.main import VentanaPrincipal
    control.CierreBloqueado = True
    try:
        VentanaPrincipal.AlCerrar(SimpleNamespace())
    finally:
        control.CierreBloqueado = False
