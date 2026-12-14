"""Menú «explicar»: opciones analogía y detallado."""
from venus.ui.chat import VentanaMemoriza


def _Inst():
    return VentanaMemoriza.__new__(VentanaMemoriza)


def test_menu_explicar_ofrece_analogia_y_detallado():
    Inst = _Inst()
    Filas = []
    Inst._AbrirMenuBoton = lambda Clave, Items, Ancho: Filas.extend(Items)
    Inst._AbrirMenuExplicar()
    assert [F[0] for F in Filas] == ["analogía", "detallado"]
    assert [F[2] for F in Filas] == [Inst._UsarExplicar1, Inst._UsarExplicar2]


def test_analogia_usa_el_prompt_explicar():
    Inst = _Inst()
    Vistos = []
    Inst._UsarExplicar = lambda **Campos: Vistos.append(Campos)
    Inst._UsarExplicar1()
    assert Vistos == [{"Visible": "analogía"}]


def test_detallado_usa_el_prompt_explicar2():
    Inst = _Inst()
    Vistos = []
    Inst._UsarPromptProfesor = (
        lambda Nombre, Visible, **Kw: Vistos.append((Nombre, Visible, Kw)))
    Inst._UsarExplicar2()
    assert Vistos == [("explicar2", "detallado", {})]
