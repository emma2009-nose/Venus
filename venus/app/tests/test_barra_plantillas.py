"""Test de la flecha «plantillas» de la barra de voz.

Se crea una raíz de Tk **retirada**: no aparece ninguna ventana, pero el
canvas existe de verdad y se puede comprobar que la zona nueva está dibujada
y que su clic llama a lo que tiene que llamar. Sin DISPLAY se omite.
"""
import gc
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
        Ventana.quit()
        Ventana.destroy()
    except tk.TclError:
        pass
    # Tcl no es thread-safe: liberar aquí los objetos Tk antes de que otros
    # tests (p. ej. captura de pantalla) lancen hilos.
    gc.collect()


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


def test_idioma_y_instrucciones_en_la_misma_fila(Raiz):
    Barra = BarraVoz(Raiz)
    Barra.pack(fill=tk.X)
    Raiz.geometry("1100x200")
    Raiz.update_idletasks()
    Barra.abrir()
    Barra.update_idletasks()
    assert Barra._Alto() == 82
    assert Barra.find_withtag("voz:idioma:es")
    BIdioma = Barra.bbox("voz:idioma:es")
    BInst = Barra.bbox("voz:instrucciones")
    assert BIdioma and BInst
    assert abs((BIdioma[1] + BIdioma[3]) - (BInst[1] + BInst[3])) <= 2
    BPlantillas = Barra.bbox("voz:plantillas")
    assert BPlantillas
    assert BPlantillas[0] >= BInst[0] and BPlantillas[2] <= BInst[2]


def test_idioma_se_oculta_al_cerrar(Raiz):
    Barra = BarraVoz(Raiz)
    Barra.pack(fill=tk.X)
    Raiz.geometry("1100x200")
    Raiz.update_idletasks()
    Barra.abrir()
    Barra.update_idletasks()
    assert Barra.find_withtag("voz:idioma:es")
    Barra.cerrar()
    Barra.update_idletasks()
    assert not Barra.find_withtag("voz:idioma:es")
