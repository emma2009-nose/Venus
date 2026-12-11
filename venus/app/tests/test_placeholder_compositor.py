"""El placeholder del compositor no debe ser texto editable."""
import os
import tkinter as tk

import pytest

from venus.ui.consola_cabecera import CompositorConsola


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


def test_placeholder_es_etiqueta_y_campo_queda_vacio(Raiz):
    C = CompositorConsola(Raiz)
    C.pack(fill=tk.X)
    C.MostrarPlaceholder("Modo Venus")
    C.update_idletasks()
    assert C.Placeholder.cget("text") == "Modo Venus"
    assert C.Campo.get("1.0", "end-1c") == ""
    assert C.Placeholder.winfo_manager() == "place"


def test_ocultar_placeholder(Raiz):
    C = CompositorConsola(Raiz)
    C.pack(fill=tk.X)
    C.MostrarPlaceholder("Modo Venus")
    C.OcultarPlaceholder()
    C.update_idletasks()
    assert not C.Placeholder.place_info()
