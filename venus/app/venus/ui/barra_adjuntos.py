"""Tarjetas de manuales integrados, al estilo de un adjunto de chat."""
import tkinter as tk

from .kit import tokens


def _Tamano(Bytes):
    try:
        Bytes = float(Bytes)
    except (TypeError, ValueError):
        return ""
    for Unidad, Factor in (("GB", 1024 ** 3), ("MB", 1024 ** 2),
                           ("KB", 1024)):
        if Bytes >= Factor:
            return f"{Bytes / Factor:.1f} {Unidad}"
    return f"{int(Bytes)} B"


class BarraAdjuntos(tk.Frame):
    """Franja compacta con los manuales agregados en esta sesión."""

    Maximo = 6

    def __init__(self, Master, AlQuitar=None):
        self.paleta = tokens.Paleta()
        super().__init__(Master, bg=self.paleta["fondo"])
        self.AlQuitar = AlQuitar
        self._Items = []

    def Agregar(self, Nombre, Ruta, Tipo="", Tamano=0):
        Clave = str(Ruta or Nombre or "").strip()
        if not Clave:
            return
        for Indice, Item in enumerate(self._Items):
            if Item["clave"] == Clave:
                self._Items[Indice] = {
                    "clave": Clave, "nombre": Nombre, "ruta": str(Ruta),
                    "tipo": Tipo, "tamano": Tamano}
                self.redibujar()
                return
        self._Items.append({
            "clave": Clave, "nombre": Nombre, "ruta": str(Ruta),
            "tipo": Tipo, "tamano": Tamano})
        if len(self._Items) > self.Maximo:
            self._Items = self._Items[-self.Maximo:]
        self.redibujar()

    def Quitar(self, Indice):
        try:
            self._Items.pop(int(Indice))
        except (IndexError, TypeError, ValueError):
            return
        self.redibujar()

    def Limpiar(self):
        self._Items.clear()
        self.redibujar()

    def redibujar(self):
        Pal = tokens.Paleta()
        self.paleta = Pal
        self.configure(bg=Pal["fondo"])
        for Hijo in self.winfo_children():
            Hijo.destroy()
        for Indice, Item in enumerate(self._Items):
            Tarjeta = tk.Frame(
                self, bg=Pal["superficie"], bd=0, highlightthickness=1,
                highlightbackground=Pal["borde"],
            )
            Tarjeta.pack(side=tk.LEFT, padx=(0, 8), pady=(2, 4))
            Extension = str(Item.get("tipo") or "").lstrip(".").upper()[:4]
            if not Extension:
                Extension = "FILE"
            Icono = tk.Label(
                Tarjeta, text=Extension, bd=0, padx=7, pady=6,
                bg=Pal["oro"], fg=Pal["oscuro"],
                font=(tokens.Fuente("pequeno")[0], 9, "bold"),
            )
            Icono.pack(side=tk.LEFT, padx=(6, 4), pady=4)
            Info = tk.Frame(Tarjeta, bg=Pal["superficie"])
            Info.pack(side=tk.LEFT, padx=(0, 4), pady=4)
            Nombre = str(Item.get("nombre") or "manual")
            if len(Nombre) > 34:
                Nombre = Nombre[:33].rstrip() + "…"
            tk.Label(
                Info, text=Nombre, anchor="w", bd=0,
                bg=Pal["superficie"], fg=Pal["texto"],
                font=tokens.Fuente("pequeno"),
            ).pack(anchor="w")
            Detalle = f"{Extension} · {_Tamano(Item.get('tamano'))}".strip(" ·")
            if Detalle:
                tk.Label(
                    Info, text=Detalle, anchor="w", bd=0,
                    bg=Pal["superficie"], fg=Pal["medio"],
                    font=tokens.Fuente("dato"),
                ).pack(anchor="w")
            Cerrar = tk.Label(
                Tarjeta, text="×", bd=0, padx=6, cursor="hand2",
                bg=Pal["superficie"], fg=Pal["medio"],
                font=(tokens.Fuente("cuerpo")[0], 14, "bold"),
            )
            Cerrar.pack(side=tk.RIGHT, padx=2)
            Cerrar.bind("<Button-1>", lambda E, I=Indice: self._Quitar(I))
