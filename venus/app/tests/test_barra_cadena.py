"""Franja de cadena: cuenta mensajes/turnos y cola."""
import os
import tkinter as tk

import pytest

from venus.ui.barra_cadena import BarraCadena


pytestmark = pytest.mark.skipif(
    not os.environ.get("DISPLAY"), reason="necesita un servidor gráfico")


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


def test_muestra_cadena_y_turnos(Raiz):
    Barra = BarraCadena(Raiz)
    Barra.pack(fill=tk.X)
    Barra.update_idletasks()
    Barra.Actualizar(4, 2, 0)
    Textos = [Barra.itemcget(I, "text")
              for I in Barra.find_withtag("cadena:contador")]
    assert "4 mensajes" in Textos[0]
    assert "2 turnos" in Textos[0]


def test_muestra_cola(Raiz):
    Barra = BarraCadena(Raiz)
    Barra.pack(fill=tk.X)
    Barra.update_idletasks()
    Barra.Actualizar(6, 3, 2)
    assert Barra.find_withtag("cadena:cola")
    assert Barra.Cola == 2
