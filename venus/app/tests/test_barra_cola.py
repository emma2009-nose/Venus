"""Franja de cola con acciones."""
import os
import tkinter as tk

import pytest

from venus.ui.barra_cola import BarraCola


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


def test_muestra_acciones_y_avisa(Raiz):
    Acciones = []
    Barra = BarraCola(
        Raiz, AlEditar=lambda I: Acciones.append(("editar", I)),
        AlBorrar=lambda I: Acciones.append(("borrar", I)),
        AlSubir=lambda I: Acciones.append(("subir", I)),
        AlPrimera=lambda I: Acciones.append(("primera", I)))
    Barra.pack(fill=tk.X)
    Barra.Actualizar([{"texto": "primero"}, {"texto": "segundo"}])
    Barra.update_idletasks()
    Botones = [W for Fila in Barra.winfo_children()
               for W in Fila.winfo_children()
               if isinstance(W, tk.Label) and W.cget("text") in ("↑", "✎", "×")]
    # Las dos filas muestran ↑ (la primera lo envía al chat).
    assert len(Botones) == 6
    Barra._Llamar(Barra.AlPrimera, 0)
    Barra._Llamar(Barra.AlSubir, 1)
    Barra._Llamar(Barra.AlEditar, 0)
    Barra._Llamar(Barra.AlBorrar, 0)
    assert [A[0] for A in Acciones] == [
        "primera", "subir", "editar", "borrar"]
