"""Franja de manuales adjuntos del compositor."""
import tkinter as tk

from .kit import tokens
from .tarjeta_adjunto import TarjetaAdjunto


class BarraAdjuntos(tk.Frame):
    """Muestra los manuales agregados en esta sesión."""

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
        self.redibujar()

    def Quitar(self, Indice):
        try:
            self._Items.pop(int(Indice))
        except (IndexError, TypeError, ValueError):
            return
        self.redibujar()

    def _Quitar(self, Indice):
        if callable(self.AlQuitar):
            self.AlQuitar(Indice)
        else:
            self.Quitar(Indice)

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
            Tarjeta = TarjetaAdjunto(
                self, Nombre=Item.get("nombre"), Ruta=Item.get("ruta"),
                Tipo=Item.get("tipo"), Tamano=Item.get("tamano"),
                AlQuitar=self._Quitar, Indice=Indice,
            )
            Tarjeta.pack(side=tk.LEFT, padx=(0, 8), pady=(2, 4))
