"""Franja de mensajes en cola con editar, borrar y subir."""
import tkinter as tk

from .kit import tokens


class BarraCola(tk.Frame):
    """Lista compacta de peticiones pendientes."""

    def __init__(self, Master, AlEditar=None, AlBorrar=None, AlSubir=None,
                 AlPrimera=None):
        self.paleta = tokens.Paleta()
        super().__init__(Master, bg=self.paleta["fondo"])
        self.AlEditar = AlEditar
        self.AlBorrar = AlBorrar
        self.AlSubir = AlSubir
        self.AlPrimera = AlPrimera
        self._Items = []

    def Actualizar(self, Items):
        self._Items = list(Items or [])
        for Hijo in self.winfo_children():
            Hijo.destroy()
        if not self._Items:
            return
        Pal = tokens.Paleta()
        for Indice, Item in enumerate(self._Items):
            Fila = tk.Frame(self, bg=Pal["fondo"])
            Fila.pack(side=tk.TOP, fill=tk.X, pady=(0, 1))
            Texto = str((Item or {}).get("texto") or "").strip()
            if len(Texto) > 72:
                Texto = Texto[:71].rstrip() + "…"
            tk.Label(
                Fila, text=f"{Indice + 1}. {Texto}", anchor="w", bd=0,
                bg=Pal["fondo"], fg=Pal["medio"],
                font=tokens.Fuente("cuerpo"),
            ).pack(side=tk.LEFT, fill=tk.X, expand=True)
            if Indice == 0:
                # En la primera fila, ↑ envía esa petición al chat ahora.
                self._Boton(Fila, "↑", Pal["medio"],
                            lambda I=Indice: self._Llamar(self.AlPrimera, I))
            else:
                self._Boton(Fila, "↑", Pal["medio"],
                            lambda I=Indice: self._Llamar(self.AlSubir, I))
            self._Boton(Fila, "✎", Pal["medio"],
                        lambda I=Indice: self._Llamar(self.AlEditar, I))
            self._Boton(Fila, "×", Pal["medio"],
                        lambda I=Indice: self._Llamar(self.AlBorrar, I))

    def _Boton(self, Padre, Texto, Color, Comando):
        Familia = tokens.Fuente("cuerpo")[0]
        Boton = tk.Label(
            Padre, text=Texto, bd=0, padx=10, pady=1, cursor="hand2",
            bg=self.paleta["fondo"], fg=Color,
            font=(Familia, 14, "bold"),
        )
        Boton.pack(side=tk.RIGHT)
        Boton.bind("<Button-1>", lambda E: (Comando(), "break")[1])
        Boton.bind("<Enter>", lambda E: Boton.configure(fg=self.paleta["oro"]))
        Boton.bind("<Leave>", lambda E: Boton.configure(fg=Color))
        return Boton

    def _Llamar(self, Funcion, Indice):
        if callable(Funcion):
            Funcion(Indice)
