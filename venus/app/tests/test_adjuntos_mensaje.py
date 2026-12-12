"""Adjuntos en el mensaje del usuario y en la cola."""
import os
import tkinter as tk
from pathlib import Path

import pytest

from venus.ui import chat as ChatUI
from venus.ui.cola import ColaPeticiones


pytestmark = pytest.mark.skipif(
    not os.environ.get("DISPLAY"), reason="necesita un servidor gráfico")


class ChatFalso:
    def __init__(self, Texto):
        self.Transcripcion = Texto
        self._Registro = []
        self._RangosMensajes = []
    def _DesplazarAlFinal(self):
        pass


@pytest.fixture
def Raiz():
    try:
        V = tk.Tk()
    except tk.TclError:
        pytest.skip("no se pudo abrir Tk")
    V.withdraw()
    yield V
    try:
        V.destroy()
    except tk.TclError:
        pass


def test_agregar_texto_inserta_tarjeta(Raiz):
    Texto = tk.Text(Raiz)
    Falso = ChatFalso(Texto)
    Ruta = Path("/tmp/Informe_Modo_Web_Venus.txt")
    ChatUI.VentanaMemoriza.AgregarTexto(Falso, "User", "resumen", Adjuntos=[Ruta])
    assert "resumen" in Texto.get("1.0", "end")
    assert Texto.window_names()


def test_cola_conserva_adjuntos():
    C = ColaPeticiones()
    Ruta = Path("/tmp/manual.pdf")
    C.Agregar("resumen", Adjuntos=[Ruta])
    Item = C.Sacar()
    assert Item["adjuntos"] == [Ruta]
    assert Item["texto"] == "resumen"
