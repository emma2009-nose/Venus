"""Tests de la cola de peticiones del chat."""
from venus.ui.cola import ColaPeticiones


def test_fifo():
    C = ColaPeticiones()
    C.Agregar("uno")
    C.Agregar("dos", "ia-dos", "visible-dos")
    assert len(C) == 2
    assert C.Sacar()["texto"] == "uno"
    assert C.Sacar()["texto_ia"] == "ia-dos"
    assert C.Sacar() is None


def test_vaciar():
    C = ColaPeticiones()
    C.Agregar("uno")
    C.Vaciar()
    assert len(C) == 0
    assert C.Elementos() == []
