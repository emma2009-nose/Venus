"""Tarjetas de manuales integrados."""
import os
import tkinter as tk
from pathlib import Path

import pytest

from venus.ui.barra_adjuntos import BarraAdjuntos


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


def test_muestra_tarjeta_de_pdf(Raiz):
    B = BarraAdjuntos(Raiz)
    B.pack(fill=tk.X)
    B.Agregar("MFSS59_2.pdf", Path("/tmp/MFSS59_2.pdf"), ".pdf", 856727)
    B.update_idletasks()
    Textos = []
    for F in B.winfo_children():
        for W in F.winfo_children():
            if isinstance(W, tk.Label):
                Textos.append(W.cget("text"))
            for Hijo in W.winfo_children():
                if isinstance(Hijo, tk.Label):
                    Textos.append(Hijo.cget("text"))
    assert "MFSS59_2.pdf" in Textos
    assert "PDF" in Textos


def test_quitar_tarjeta(Raiz):
    B = BarraAdjuntos(Raiz)
    B.pack(fill=tk.X)
    B.Agregar("manual.pdf", Path("/tmp/manual.pdf"), ".pdf", 100)
    B.Quitar(0)
    B.update_idletasks()
    assert not B.winfo_children()
