"""Acciones de ratón sostenido y movimiento suave."""
from ia.codigo import control


class _Fake:
    def __init__(self):
        self.Eventos = []
    def Mover(self, *A): self.Eventos.append(("mover", A))
    def MoverSuave(self, *A): self.Eventos.append(("suave", A))
    def Presionar(self, B): self.Eventos.append(("down", B))
    def Soltar(self, B): self.Eventos.append(("up", B))
    def Click(self, B): self.Eventos.append(("click", B))
    def PresionarTecla(self, T): self.Eventos.append(("keydown", T))
    def SoltarTecla(self, T): self.Eventos.append(("keyup", T))


def _FakeDispositivo(monkeypatch):
    F = _Fake()
    monkeypatch.setattr(control, "Dispositivo",
                        type("D", (), {"Obtener": staticmethod(lambda: F)}))
    return F


def test_mantener_presiona_y_suelta(monkeypatch):
    F = _FakeDispositivo(monkeypatch)
    R = control.EjecutarAccion(
        {"tipo": "mantener", "x": 100, "y": 200, "segundos": 0.01},
        {"ancho": 1920, "alto": 1080,
         "pantalla_ancho": 1920, "pantalla_alto": 1080})
    assert R.startswith("OK")
    assert [E[0] for E in F.Eventos][-2:] == ["down", "up"]


def test_arrastrar_presiona_mueve_y_suelta(monkeypatch):
    F = _FakeDispositivo(monkeypatch)
    R = control.EjecutarAccion(
        {"tipo": "arrastrar", "x": 10, "y": 20,
         "x2": 300, "y2": 400, "segundos": 0.01},
        {"ancho": 1920, "alto": 1080,
         "pantalla_ancho": 1920, "pantalla_alto": 1080})
    assert R.startswith("OK")
    assert ("down", "izq") in F.Eventos
    assert ("up", "izq") in F.Eventos
    assert any(E[0] == "suave" for E in F.Eventos)


def test_tecla_con_duracion(monkeypatch):
    F = _FakeDispositivo(monkeypatch)
    R = control.EjecutarAccion(
        {"tipo": "tecla", "tecla": "w", "duracion": 0.01},
        {"ancho": 1920, "alto": 1080,
         "pantalla_ancho": 1920, "pantalla_alto": 1080})
    assert R.startswith("OK")
    assert [E[0] for E in F.Eventos][-2:] == ["keydown", "keyup"]
