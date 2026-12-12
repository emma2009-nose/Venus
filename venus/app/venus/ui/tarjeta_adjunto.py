"""Tarjeta visual de un archivo adjunto."""
import tkinter as tk
from pathlib import Path

from .kit import tokens


def TamanoLegible(Bytes):
    try:
        Bytes = float(Bytes)
    except (TypeError, ValueError):
        return ""
    for Unidad, Factor in (("GB", 1024 ** 3), ("MB", 1024 ** 2),
                           ("KB", 1024)):
        if Bytes >= Factor:
            return f"{Bytes / Factor:.1f} {Unidad}"
    return f"{int(Bytes)} B"


class TarjetaAdjunto(tk.Frame):
    """Icono + nombre + tipo/tamaño. Opcionalmente con botón ×."""

    def __init__(self, Master, Nombre, Ruta="", Tipo="", Tamano=0,
                 AlQuitar=None, Indice=None):
        Pal = tokens.Paleta()
        super().__init__(Master, bg=Pal["superficie"], bd=0,
                         highlightthickness=1,
                         highlightbackground=Pal["borde"])
        self.Nombre = str(Nombre or Path(str(Ruta)).name or "archivo")
        self.Ruta = str(Ruta or "")
        self.Tipo = str(Tipo or "").lstrip(".")
        self.Tamano = Tamano
        Extension = self.Tipo.upper()[:4] or "FILE"
        Icono = tk.Label(
            self, text=Extension, bd=0, padx=7, pady=6,
            bg=Pal["oro"], fg=Pal["oscuro"],
            font=(tokens.Fuente("pequeno")[0], 9, "bold"),
        )
        Icono.pack(side=tk.LEFT, padx=(6, 4), pady=4)
        Info = tk.Frame(self, bg=Pal["superficie"])
        Info.pack(side=tk.LEFT, padx=(0, 4), pady=4)
        Nombre = self.Nombre
        if len(Nombre) > 34:
            Nombre = Nombre[:33].rstrip() + "…"
        tk.Label(
            Info, text=Nombre, anchor="w", bd=0,
            bg=Pal["superficie"], fg=Pal["texto"],
            font=tokens.Fuente("pequeno"),
        ).pack(anchor="w")
        Detalle = f"{Extension} · {TamanoLegible(self.Tamano)}".strip(" ·")
        if Detalle:
            tk.Label(
                Info, text=Detalle, anchor="w", bd=0,
                bg=Pal["superficie"], fg=Pal["medio"],
                font=tokens.Fuente("dato"),
            ).pack(anchor="w")
        if callable(AlQuitar):
            Cerrar = tk.Label(
                self, text="×", bd=0, padx=6, cursor="hand2",
                bg=Pal["superficie"], fg=Pal["medio"],
                font=(tokens.Fuente("cuerpo")[0], 14, "bold"),
            )
            Cerrar.pack(side=tk.RIGHT, padx=2)
            Cerrar.bind("<Button-1>",
                        lambda E, I=Indice: AlQuitar(I))
