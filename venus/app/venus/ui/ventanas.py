"""Utilidades de ventanas para que una ventana nueva quede delante."""
from __future__ import annotations

import tkinter as tk


def AlFrente(Ventana, Foco=None):
    """Sube la ventana, le da foco y la mantiene encima un instante.

    En Wayland, ``transient`` respecto a la ventana principal puede dejar
    una ventana nueva debajo de la consola. El pulso de ``-topmost`` la
    trae al frente y, al quitarlo, conserva el foco.
    """
    if Ventana is None:
        return
    try:
        if not Ventana.winfo_exists():
            return
        Ventana.update_idletasks()
        Ventana.deiconify()
        Ventana.lift()
        try:
            (Foco or Ventana).focus_force()
        except tk.TclError:
            Ventana.focus_force()
        try:
            def Subir(_Evento=None):
                try:
                    Ventana.attributes("-topmost", True)
                    Ventana.lift()
                except tk.TclError:
                    pass

            def Bajar(_Evento=None):
                try:
                    Ventana.attributes("-topmost", False)
                except tk.TclError:
                    pass

            Subir()
            Ventana.bind("<FocusIn>", Subir, add="+")
            Ventana.bind("<FocusOut>", Bajar, add="+")
            def Revisar():
                try:
                    if not Ventana.focus_displayof():
                        Bajar()
                except tk.TclError:
                    pass

            Ventana.after(900, Revisar)
        except tk.TclError:
            pass
    except tk.TclError:
        pass
