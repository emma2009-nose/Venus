"""El chip «memoria» debe quedar centrado en la cabecera.

Se comprueba sobre un canvas Tk real, sin abrir ventana visible. Sin
``DISPLAY`` el test se omite.
"""
import gc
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
        Ventana.quit()
        Ventana.destroy()
    except tk.TclError:
        pass
    # Tcl no es thread-safe: liberar aquí los objetos Tk antes de que otros
    # tests (p. ej. captura de pantalla) lancen hilos.
    gc.collect()


def _cabecera(Raiz, Ancho, Perfil="Prueba", Web=False):
    Cab = CabeceraConsola(
        Raiz, "normal", False, Perfil, AlMemoria=lambda: None, Web=Web)
    Cab.pack(fill=tk.X)
    # La raíz está retirada: se simula el ancho real sin mapear la ventana.
    Cab.winfo_width = lambda: Ancho
    Cab.redibujar()
    return Cab


def test_chip_memoria_centrado(Raiz):
    Cab = _cabecera(Raiz, 1200)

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




def test_orden_idiomas_memoria_perfil(Raiz):
    Cab = _cabecera(Raiz, 1106, "Venus")
    Modo = Cab.bbox("cab:modo:normal")
    Idioma = Cab.bbox("cab:idioma")
    Memoria = Cab.bbox("cab:memoria")
    Perfil = Cab.bbox("cab:perfil")
    assert Modo and Idioma and Memoria and Perfil
    assert Modo[2] < Idioma[0]
    assert Idioma[2] <= Memoria[0]
    assert Memoria[2] <= Perfil[0]


def test_ventana_estrecha_conserva_idiomas_y_oculta_memoria(Raiz):
    Cab = _cabecera(Raiz, 900, "Venus")
    assert Cab.bbox("cab:idioma"), "idiomas debería seguir visible"
    assert Cab.bbox("cab:perfil"), "el perfil debería seguir visible"
    assert Cab.bbox("cab:memoria") is None, "memoria se omite si no cabe"


def _textos_memoria(Cab):
    return [Cab.itemcget(Item, "text")
            for Item in Cab.find_withtag("cab:memoria")
            if Cab.type(Item) == "text"]


def test_chip_historial_en_consola_web(Raiz):
    Cab = _cabecera(Raiz, 1200, Web=True)
    assert _textos_memoria(Cab) == ["historial"]
    Ovalos = [Item for Item in Cab.find_withtag("cab:memoria")
              if Cab.type(Item) == "oval"]
    assert Ovalos == [], "historial es un botón, no un interruptor"
    assert Cab.bbox("cab:memoria"), "historial debe ocupar su hueco"


def test_actualizar_cambia_entre_memoria_e_historial(Raiz):
    Cab = _cabecera(Raiz, 1200, Web=False)
    assert _textos_memoria(Cab) == ["memoria"]
    Cab.Actualizar("normal", False, "Prueba", Web=True)
    assert _textos_memoria(Cab) == ["historial"]
    Cab.Actualizar("normal", False, "Prueba", Web=False)
    assert _textos_memoria(Cab) == ["memoria"]


def test_idioma_visible_en_venus_y_generacion(Raiz):
    Cab = _cabecera(Raiz, 1106, "Venus")
    Cab.Actualizar("venus", False, "Venus")
    assert Cab.bbox("cab:idioma"), "Venus debe tener el menú de idioma"
    Cab.Actualizar("generacion", False, "Venus")
    assert Cab.bbox("cab:idioma"), "la pestaña Venus también cubre generación"
