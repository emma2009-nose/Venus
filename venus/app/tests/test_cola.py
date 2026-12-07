"""Tests de la cola de peticiones del chat."""
from venus.ui.cola import ColaPeticiones


def test_fifo():
    C = ColaPeticiones()
    C.Agregar("uno")
    C.Agregar("dos", "ia-dos", "visible-dos", SoloP=True)
    assert len(C) == 2
    assert C.Sacar()["texto"] == "uno"
    Item = C.Sacar()
    assert Item["texto_ia"] == "ia-dos"
    assert Item["solo_p"] is True
    assert C.Sacar() is None


def test_vaciar():
    C = ColaPeticiones()
    C.Agregar("uno")
    C.Vaciar()
    assert len(C) == 0
    assert C.Elementos() == []
