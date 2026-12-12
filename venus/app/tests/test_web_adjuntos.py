"""Los adjuntos de chat deben llegar al motor web."""
from pathlib import Path

from ia.codigo.ai import NodoIA


class MotorFalso:
    def __init__(self):
        self.Adjuntos = None
    def Llamar(self, Conversacion, Tokens=None, AlFragmento=None,
               Adjuntos=None):
        self.Adjuntos = Adjuntos
        return "ok", "stop"


def test_nodo_web_pasa_adjuntos_al_motor():
    Nodo = object.__new__(NodoIA)
    Nodo.EsWeb = True
    Nodo.Prompts = []
    Nodo.Nombre = "P"
    Nodo.Turno = 0
    Nodo.Nivel = "apiPago"
    Nodo.ModeloActivo = "modelo"
    Nodo.MaxTokens = 100
    Nodo.MaxContinuaciones = 0
    Nodo.Motor = MotorFalso()
    Ruta = Path("/home/emmanuel/.venus/manuales/a.pdf")
    assert Nodo.Completar(
        [{"role": "user", "content": "hola"}],
        Adjuntos=[Ruta], IgnorarPrompts=True) == "ok"
    assert Nodo.Motor.Adjuntos == [Ruta]
