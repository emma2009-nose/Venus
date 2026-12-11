"""La captura de DeepSeek no debe incluir el bloque de razonamiento."""
from web_bridge import TextoDe


class NodoFalso:
    def __init__(self, Completo, SinRazonamiento):
        self.Completo = Completo
        self.SinRazonamiento = SinRazonamiento

    def inner_text(self):
        return self.Completo

    def evaluate(self, _Script, _Selector):
        return self.SinRazonamiento


def test_texto_sin_thought():
    Nodo = NodoFalso(
        "The user wants...\n{\"accion\":\"terminal\",\"comando\":\"ls\"}",
        "{\"accion\":\"terminal\",\"comando\":\"ls\"}")
    assert TextoDe(Nodo, ".ds-think-content") == (
        "{\"accion\":\"terminal\",\"comando\":\"ls\"}")


def test_texto_sin_excluir():
    Nodo = NodoFalso("respuesta", "respuesta")
    assert TextoDe(Nodo) == "respuesta"
