"""El modo web debe recibir los mensajes de sistema (inglés, rol, instrucciones)."""
from ia.codigo.ai import NodoIA


class MotorFalso:
    def __init__(self):
        self.Visto = None

    def Llamar(self, Conversacion, Tokens=None, AlFragmento=None,
               Adjuntos=None):
        self.Visto = Conversacion
        return "respuesta", "stop"


def test_web_recibe_el_sistema():
    Nodo = object.__new__(NodoIA)
    Nodo.EsWeb = True
    Nodo.Prompts = []
    Nodo.Nombre = "P"
    Nodo.Turno = 0
    Nodo.Nivel = "apiPago"
    Nodo.ModeloActivo = "modelo"
    Nodo.MaxTokens = 100
    Nodo.MaxContinuaciones = 2
    Nodo.Motor = MotorFalso()

    Salida = Nodo.Completar(
        [{"role": "user", "content": "hola"}],
        SistemaExtra="SISTEMA DE PRUEBA", IgnorarPrompts=True)

    assert Salida == "respuesta"
    assert Nodo.Motor.Visto[0]["role"] == "system"
    assert Nodo.Motor.Visto[0]["content"] == "SISTEMA DE PRUEBA"
    assert Nodo.Motor.Visto[-1]["content"] == "hola"
