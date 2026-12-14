"""El selector de plantillas es un Toplevel con el estilo del Historial."""
import gc
import os
import tkinter as tk

import pytest

from venus import instrucciones
from venus.ui import chat as ChatUI

pytestmark = pytest.mark.skipif(
    not os.environ.get("DISPLAY"), reason="necesita un servidor gráfico")


class Stub:
    def __init__(self, Raiz):
        self.VentanaMemoriza = Raiz
        self._InstruccionesChat = ""


def _Hijos(Widget):
    for Hijo in Widget.winfo_children():
        yield Hijo
        yield from _Hijos(Hijo)


def _Ventana(Raiz, Titulo):
    return next(
        W for W in _Hijos(Raiz)
        if isinstance(W, tk.Toplevel) and W.title() == Titulo)


def _Textos(Widget):
    """Textos dibujados en los Canvas de una ventana."""
    return [Texto for W in _Hijos(Widget) if isinstance(W, tk.Canvas)
            for Item in W.find_all()
            if W.type(Item) == "text"
            for Texto in [W.itemcget(Item, "text")]]


def _Lista(Ventana):
    # El Lienzo de la ventana tiene atributo «paleta»; el canvas de la lista no.
    return next(W for W in _Hijos(Ventana)
                if isinstance(W, tk.Canvas) and not hasattr(W, "paleta"))


def _Abrir(Raiz):
    ChatUI.VentanaMemoriza._EditarInstrucciones(Stub(Raiz))
    Raiz.update()
    Dialogo = _Ventana(Raiz, "Instrucciones de este chat")
    next(W for W in _Hijos(Dialogo)
         if isinstance(W, tk.Button)
         and W.cget("text").startswith("usar una guardada")).invoke()
    Raiz.update()
    return Dialogo, _Ventana(Raiz, "Plantillas de instrucciones")


@pytest.fixture
def Raiz(tmp_path, monkeypatch):
    monkeypatch.setattr(instrucciones, "Carpeta", lambda: tmp_path / "plantillas")
    try:
        Ventana = tk.Tk()
    except tk.TclError:
        pytest.skip("no se pudo abrir Tk")
    Ventana.geometry("+2000+2000")
    yield Ventana
    try:
        Ventana.destroy()
    except tk.TclError:
        pass
    gc.collect()


def test_boton_abre_toplevel_con_estilo_historial(Raiz):
    instrucciones.Guardar("uno", "texto uno")
    instrucciones.Guardar("dos", "texto dos")
    Dialogo, Ventana = _Abrir(Raiz)
    assert not any(isinstance(W, tk.Menubutton) for W in _Hijos(Dialogo))
    assert not any(isinstance(W, tk.Listbox) for W in _Hijos(Ventana))
    Textos = _Textos(Ventana)
    assert "Plantillas" in Textos
    assert "Cerrar" in Textos
    assert {"uno", "dos"} <= set(Textos)


def test_clic_en_fila_aplica_la_plantilla_y_cierra(Raiz):
    instrucciones.Guardar("uno", "texto uno")
    instrucciones.Guardar("dos", "texto dos")
    Dialogo, Ventana = _Abrir(Raiz)
    Nombres = instrucciones.Listar()
    Lista = _Lista(Ventana)
    # Primera fila: y=8..50; clic fuera del checkbox (x=100).
    Lista.event_generate("<Button-1>", x=100, y=20)
    Lista.event_generate("<ButtonRelease-1>", x=100, y=20)
    Raiz.update()
    Caja = next(W for W in _Hijos(Dialogo) if isinstance(W, tk.Text))
    assert Caja.get("1.0", "end-1c").strip() == instrucciones.Leer(Nombres[0])
    assert not any(isinstance(W, tk.Toplevel)
                   and W.title() == "Plantillas de instrucciones"
                   for W in _Hijos(Raiz))


def test_marcar_checkbox_y_pulsar_usar(Raiz):
    instrucciones.Guardar("uno", "texto uno")
    instrucciones.Guardar("dos", "texto dos")
    Dialogo, Ventana = _Abrir(Raiz)
    Nombres = instrucciones.Listar()
    Lista = _Lista(Ventana)
    Lienzo = next(W for W in _Hijos(Ventana) if hasattr(W, "paleta"))
    # Marcar la casilla de la primera fila (x < 34): no aplica todavía.
    Lista.event_generate("<Button-1>", x=20, y=20)
    Lista.event_generate("<ButtonRelease-1>", x=20, y=20)
    Raiz.update()
    assert Ventana.winfo_exists()
    # Pulsar el botón «Usar» de abajo: aplica lo marcado y cierra.
    Lienzo.event_generate("<Button-1>", x=60, y=458)
    Lienzo.event_generate("<ButtonRelease-1>", x=60, y=458)
    Raiz.update()
    Caja = next(W for W in _Hijos(Dialogo) if isinstance(W, tk.Text))
    assert Caja.get("1.0", "end-1c").strip() == instrucciones.Leer(Nombres[0])
    assert not any(isinstance(W, tk.Toplevel)
                   and W.title() == "Plantillas de instrucciones"
                   for W in _Hijos(Raiz))
