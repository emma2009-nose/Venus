"""Adjuntos en el mensaje del usuario y en la cola."""
import os
import tkinter as tk
from pathlib import Path

import pytest

from venus.ui import chat as ChatUI
from venus.text import ParsearHistorial
from venus.ui.cola import ColaPeticiones


pytestmark = pytest.mark.skipif(
    not os.environ.get("DISPLAY"), reason="necesita un servidor gráfico")


class ChatFalso:
    def __init__(self, Texto):
        self.Transcripcion = Texto
        self._Registro = []
        self._AdjuntosRegistro = []
        self._RangosMensajes = []
    def _DatoAdjunto(self, Dato):
        return ChatUI.VentanaMemoriza._DatoAdjunto(Dato)
    def _ResolverAdjuntos(self, Datos):
        return ChatUI.VentanaMemoriza._ResolverAdjuntos(self, Datos)
    def AgregarTexto(self, Quien, Texto, Razonamiento="", Adjuntos=None):
        return ChatUI.VentanaMemoriza.AgregarTexto(
            self, Quien, Texto, Razonamiento, Adjuntos=Adjuntos)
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


def test_historial_guarda_y_recupera_adjuntos():
    Falso = ChatFalso(None)
    Falso._Registro = [("User", "resumen de esto")]
    Falso._AdjuntosRegistro = [[Path("/home/emmanuel/.venus/manuales/a.pdf")]]
    Texto = ChatUI.VentanaMemoriza._TextoHistorial(Falso, ConAdjuntos=True)
    assert "[[VENUS_ADJUNTO:" in Texto
    Turnos = ParsearHistorial(Texto)
    assert Turnos[0]["content"] == "resumen de esto"
    assert Turnos[0]["adjuntos"][0]["n"] == "a.pdf"


def test_historial_viejo_sin_adjuntos():
    Turnos = ParsearHistorial("User: hola\n\nVenus: qué tal\n\n")
    assert Turnos[0]["content"] == "hola"
    assert "adjuntos" not in Turnos[0]


def test_copiar_chat_no_incluye_marcadores():
    Falso = ChatFalso(None)
    Falso._Registro = [("User", "hola")]
    Falso._AdjuntosRegistro = [[Path("/home/emmanuel/.venus/manuales/a.pdf")]]
    Texto = ChatUI.VentanaMemoriza._TextoHistorial(Falso)
    assert "VENUS_ADJUNTO" not in Texto


def test_cargar_historial_reinserta_tarjetas(Raiz):
    Texto = tk.Text(Raiz)
    Falso = ChatFalso(Texto)
    Falso._ResolverAdjuntos = lambda Datos: [
        {"n": D["n"], "t": D["t"], "s": D["s"],
         "r": str(Path("/home/emmanuel/.venus/manuales") / D["r"])}
        for D in (Datos or [])]
    Contenido = (
        'User: hola\n[[VENUS_ADJUNTO:{"n":"a.pdf","t":".pdf",'
        '"s":10,"r":"a.pdf"}]]\n\nVenus: vale\n\n')
    ChatUI.VentanaMemoriza._InsertarHistorialGuardado(Falso, Contenido)
    assert "hola" in Texto.get("1.0", "end")
    assert Texto.window_names()
