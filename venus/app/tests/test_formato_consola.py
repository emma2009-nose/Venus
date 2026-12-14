"""La consola pinta las respuestas de Venus con formato y guarda texto plano."""
import os
import tkinter as tk

import pytest

from venus.ui import chat as ChatUI

pytestmark = pytest.mark.skipif(
    not os.environ.get("DISPLAY"), reason="necesita un servidor gráfico")


class ChatFalso:
    def __init__(self, Texto):
        self.Transcripcion = Texto
        self._Registro = []
        self._AdjuntosRegistro = []
        self._RangosMensajes = []

    def _DesplazarAlFinal(self):
        pass

    def _InsertarFormateado(self, Texto, Base):
        return ChatUI.VentanaMemoriza._InsertarFormateado(self, Texto, Base)


@pytest.fixture
def Raiz():
    try:
        Ventana = tk.Tk()
    except tk.TclError:
        pytest.skip("no se pudo abrir Tk")
    Ventana.withdraw()
    yield Ventana
    try:
        Ventana.destroy()
    except tk.TclError:
        pass


def test_respuesta_con_negritas_y_listas_usa_tags(Raiz):
    Texto = tk.Text(Raiz)
    Falso = ChatFalso(Texto)
    ChatUI.VentanaMemoriza.AgregarTexto(
        Falso, "Venus",
        "**IDEA CENTRAL:** Uno.\n\n1. Paso\n2. Otro\n\n## RESUMEN")
    Visible = Texto.get("1.0", "end")
    assert "IDEA CENTRAL:" in Visible
    assert "**" not in Visible
    assert "##" not in Visible
    assert Texto.tag_ranges("formato_negrita")
    assert Texto.tag_ranges("formato_lista")
    assert Texto.tag_ranges("formato_titulo")


def test_registro_guarda_texto_plano(Raiz):
    Texto = tk.Text(Raiz)
    Falso = ChatFalso(Texto)
    ChatUI.VentanaMemoriza.AgregarTexto(
        Falso, "Venus", "**IDEA CENTRAL:** Uno.\n\nDos.")
    assert Falso._Registro[0][1] == "IDEA CENTRAL: Uno.\n\nDos."
