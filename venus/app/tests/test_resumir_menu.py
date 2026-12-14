"""Menú «resumir»: opciones importante y detallado."""
from venus.ui.chat import VentanaMemoriza


def _Inst():
    return VentanaMemoriza.__new__(VentanaMemoriza)


def test_menu_resumir_ofrece_importante_y_detallado():
    Inst = _Inst()
    Filas = []
    Inst._AbrirMenuBoton = lambda Clave, Items, Ancho: Filas.extend(Items)
    Inst._AbrirMenuResumir()
    assert [F[0] for F in Filas] == ["importante", "detallado"]
    assert [F[2] for F in Filas] == [Inst._UsarResumir, Inst._UsarResumir2]


def test_importante_usa_el_prompt_resumir():
    Inst = _Inst()
    Vistos = []
    Inst._UsarBotonPrompt = lambda Nombre, **Campos: Vistos.append(
        (Nombre, Campos))
    Inst._UsarResumir()
    assert Vistos == [("resumir", {"Visible": "importante", "Texto": None})]


def test_detallado_usa_el_prompt_resumir2():
    Inst = _Inst()
    Vistos = []
    Inst._UsarBotonPrompt = lambda Nombre, **Campos: Vistos.append(
        (Nombre, Campos))
    Inst._UsarResumir2()
    assert Vistos == [("resumir2", {"Visible": "detallado", "Texto": None})]

def test_boton_pasa_la_variante_del_nivel(monkeypatch):
    import venus.ui.chat as ChatUI

    class Proveedor:
        Rol = "P"

    Vistos = []
    Inst = VentanaMemoriza.__new__(VentanaMemoriza)
    Inst._UltimoMensajeIA = lambda: "respuesta previa"
    Inst.Enviar = lambda *A, **K: None
    Inst.VentanaMemoriza = None
    monkeypatch.setattr(ChatUI, "CargarTodas",
                        lambda ParaUso=False: [Proveedor()])
    monkeypatch.setattr(ChatUI, "TextoEspecial",
                        lambda Nombre, Texto, Variante=None: (
                            Vistos.append(Variante) or "PROMPT"))

    for Nivel, Esperado in (("local8", "corta"), ("apiGratis", "corta"),
                            ("apiPago", "completa")):
        monkeypatch.setattr(ChatUI.limites, "nivelDeProveedor",
                            lambda P, N=Nivel: N)
        Inst._UsarBotonPrompt("resumir2", Visible="detallado")
        assert Vistos[-1] == Esperado
