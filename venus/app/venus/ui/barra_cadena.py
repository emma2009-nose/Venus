"""Franja fina con el tamaño de la cadena de mensajes."""
import tkinter as tk

from .kit import tokens


class BarraCadena(tk.Canvas):
    """Muestra mensajes/turnos del historial y la cola pendiente."""

    Alto = 22

    def __init__(self, Master):
        self.paleta = tokens.Paleta()
        super().__init__(Master, height=self.Alto, bd=0,
                         highlightthickness=0,
                         bg=self.paleta["fondo"])
        self.Mensajes = 0
        self.Turnos = 0
        self.Cola = 0
        self.bind("<Configure>", lambda E: self.redibujar())
        self.redibujar()

    def Actualizar(self, Mensajes, Turnos=None, Cola=0):
        try:
            self.Mensajes = max(0, int(Mensajes or 0))
            self.Turnos = (max(0, int(Turnos))
                           if Turnos is not None
                           else (self.Mensajes + 1) // 2)
            self.Cola = max(0, int(Cola or 0))
            self.redibujar()
        except tk.TclError:
            pass

    def redibujar(self):
        Pal = tokens.Paleta()
        self.paleta = Pal
        try:
            self.configure(bg=Pal["fondo"])
            self.delete("all")
            Ancho = max(self.winfo_width(), 360)
            self.create_line(0, 0, Ancho, 0, fill=Pal["borde"])
            self.create_line(0, self.Alto - 1, Ancho, self.Alto - 1,
                             fill=Pal["borde"])
            Color = Pal["oro"] if self.Cola else Pal["medio"]
            self.create_oval(4, 8, 10, 14, outline="", fill=Color,
                             tags=("cadena:punto",))
            Texto = (f"Cadena: {self.Mensajes} mensajes"
                     f" · {self.Turnos} turnos")
            self.create_text(16, self.Alto // 2, anchor="w", text=Texto,
                             fill=Pal["medio"], font=tokens.Fuente("cuerpo"),
                             tags=("cadena:contador",))
            if self.Cola:
                self.create_text(Ancho - 4, self.Alto // 2, anchor="e",
                                 text=f"Cola: {self.Cola}", fill=Pal["oro"],
                                 font=tokens.Fuente("cuerpo"),
                                 tags=("cadena:cola",))
        except tk.TclError:
            pass
