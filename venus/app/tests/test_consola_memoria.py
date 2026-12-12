"""El chip «memoria» debe quedar centrado en la cabecera.

Se comprueba sobre un canvas Tk real, sin abrir ventana visible. Sin
``DISPLAY`` el test se omite.
"""
import os
import tkinter as tk

import pytest

from venus.ui.consola_cabecera import CabeceraConsola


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


def test_chip_memoria_centrado(Raiz):
    # Un canvas dentro de una raíz retirada mide 1 px: se mapea fuera de
    # pantalla para que Tk calcule el ancho real de la cabecera.
    Raiz.geometry("1200x120+3000+3000")
    Raiz.deiconify()
    Raiz.update()
    Cab = CabeceraConsola(
        Raiz, "normal", False, "Prueba", AlMemoria=lambda: None)
    Cab.pack(fill=tk.X)
    Raiz.update()
    Cab.redibujar()

    Textos = [Item for Item in Cab.find_withtag("cab:memoria")
              if Cab.type(Item) == "text"]
    assert Textos, "no se dibujó el texto del chip"
    for Item in Textos:
        _X, Y = Cab.coords(Item)
        assert Y == 32

    Ovalos = [Item for Item in Cab.find_withtag("cab:memoria")
              if Cab.type(Item) == "oval"]
    assert Ovalos, "no se dibujó el punto del chip"
    for Item in Ovalos:
        _X1, Y1, _X2, Y2 = Cab.coords(Item)
        assert (Y1 + Y2) / 2 == 32
