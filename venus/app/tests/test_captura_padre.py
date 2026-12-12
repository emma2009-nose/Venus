"""El portal de captura debe recibir la ventana padre de Venus."""
from pathlib import Path

from ia.codigo import control


class ProcesoFalso:
    stdin = None
    stdout = object()
    def poll(self):
        return 1
    def wait(self, timeout=None):
        return 0


def test_servicio_captura_pasa_ventana_padre(monkeypatch):
    Vistos = {}
    def Popen(Args, **K):
        Vistos["args"] = Args
        return ProcesoFalso()
    monkeypatch.setattr(control, "_PythonCaptura", lambda: "python3")
    monkeypatch.setattr(control, "_RutaHelperCaptura", lambda: Path("/tmp/helper.py"))
    monkeypatch.setattr(control.subprocess, "Popen", Popen)
    monkeypatch.setattr(control.ServicioCaptura, "_Leer",
                        lambda self, T=30: "NODE 1")
    Servicio = control.ServicioCaptura("x11:0x123")
    assert Vistos["args"][-1] == "x11:0x123"
    Servicio.Proceso = ProcesoFalso()
