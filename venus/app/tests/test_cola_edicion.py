"""Editar, borrar y subir peticiones en cola."""
from venus.ui.cola import ColaPeticiones


def test_editar_borrar_y_subir():
    Cola = ColaPeticiones()
    Cola.Agregar("uno")
    Cola.Agregar("dos")
    Cola.Agregar("tres")
    assert Cola.Subir(2) is True
    assert [I["texto"] for I in Cola.Elementos()] == ["uno", "tres", "dos"]
    assert Cola.Actualizar(1, "tres editado") is True
    assert Cola.Elementos()[1]["texto"] == "tres editado"
    assert Cola.Eliminar(0) is True
    assert [I["texto"] for I in Cola.Elementos()] == ["tres editado", "dos"]
    assert Cola.Eliminar(99) is False
    assert Cola.Subir(0) is False
