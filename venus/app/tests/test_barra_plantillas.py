"""Test de la flecha «plantillas» de la barra de voz.

Se crea una raíz de Tk **retirada**: no aparece ninguna ventana, pero el
canvas existe de verdad y se puede comprobar que la zona nueva está dibujada
y que su clic llama a lo que tiene que llamar. Sin DISPLAY se omite.
"""
import os
import tkinter as tk

import pytest

from venus.ui.voz_consola import BarraVoz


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


def test_la_flecha_de_plantillas_se_dibuja(Raiz):
    Barra = BarraVoz(Raiz)
    Barra.pack(fill=tk.X)
    Barra.update_idletasks()
    Barra.redibujar()
    assert Barra.find_withtag("voz:plantillas"), "falta la zona del desplegable"
    assert Barra.find_withtag("voz:instrucciones"), "falta el botón de siempre"


def test_pulsar_la_flecha_avisa(Raiz):
    Pulsado = {}

    def AlPlantillas(Evento):
        Pulsado["evento"] = Evento

    Barra = BarraVoz(Raiz, AlPlantillas=AlPlantillas)
    Barra.pack(fill=tk.X)
    Resultado = Barra._PulsarPlantillas(None)
    assert Resultado == "break"
    assert "evento" in Pulsado


def test_sin_callback_no_revienta(Raiz):
    Barra = BarraVoz(Raiz)
    Barra.pack(fill=tk.X)
    assert Barra._PulsarPlantillas(None) == "break"


def test_el_boton_de_instrucciones_sigue_intacto(Raiz):
    Llamado = {}
    Barra = BarraVoz(Raiz, AlInstrucciones=lambda: Llamado.setdefault("ok", 1))
    Barra.pack(fill=tk.X)
    assert Barra._PulsarInstrucciones(None) == "break"
    assert Llamado.get("ok") == 1
