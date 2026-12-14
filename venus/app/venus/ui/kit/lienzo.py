import tkinter as tk

from . import tokens


class Lienzo(tk.Canvas):
    def __init__(self, Master, **Opciones):
        self.paleta = tokens.Paleta()
        Opciones.setdefault("bg", self.paleta["fondo"])
        Opciones.setdefault("highlightthickness", 0)
        Opciones.setdefault("bd", 0)
        Opciones.setdefault("takefocus", 1)
        super().__init__(Master, **Opciones)
        self.al_redimensionar = None
        self._Tarea = None
        self.bind("<Configure>", self._Programar, add="+")

    def _Programar(self, _Evento=None):
        if self._Tarea is not None:
            try:
                self.after_cancel(self._Tarea)
            except tk.TclError:
                pass
        self._Tarea = self.after_idle(self._Redibujar)

    def _Redibujar(self):
        self._Tarea = None
        if callable(self.al_redimensionar):
            self.al_redimensionar(self.winfo_width(), self.winfo_height())

    def destruir(self):
        if self._Tarea is not None:
            try:
                self.after_cancel(self._Tarea)
            except tk.TclError:
                pass
            self._Tarea = None
        self.destroy()


def texto(Lienzo, X, Y, Texto, Rol="cuerpo", Color=None, Anchor="nw",
          Ancho=0, Justify="left", Tags=()):
    return Lienzo.create_text(
        int(X), int(Y), text=Texto, anchor=Anchor,
        fill=Color or Lienzo.paleta["texto"], font=tokens.Fuente(Rol),
        width=Ancho or 0, justify=Justify, tags=Tags,
    )


def linea(Lienzo, X1, Y1, X2, Y2, Color, Grosor=1, Tags=()):
    return Lienzo.create_line(
        int(X1), int(Y1), int(X2), int(Y2), fill=Color,
        width=Grosor, capstyle="butt", tags=Tags,
    )


def rect(Lienzo, X1, Y1, X2, Y2, Color, Borde="", Grosor=1, Tags=()):
    return Lienzo.create_rectangle(
        int(X1), int(Y1), int(X2), int(Y2), fill=Color,
        outline=Borde, width=Grosor, tags=Tags,
    )


def punto(Lienzo, X, Y, Radio=3, Color=None, Tags=()):
    return Lienzo.create_oval(
        int(X - Radio), int(Y - Radio), int(X + Radio), int(Y + Radio),
        fill=Color or Lienzo.paleta["oro"], outline="", tags=Tags,
    )


def flecha(Lienzo, X, Y, Color, Tamano=5, Tags=()):
    return [
        linea(Lienzo, X - Tamano, Y, X + 1, Y, Color, 1, Tags),
        linea(Lienzo, X - Tamano + 3, Y - 4, X + 1, Y, Color, 1, Tags),
        linea(Lienzo, X - Tamano + 3, Y + 4, X + 1, Y, Color, 1, Tags),
    ]


def DibujarCheck(Canvas, X, Y, Activo, Tag, Pal):
    """Casilla de selección dibujada en un Canvas (estilo del Historial)."""
    Canvas.create_rectangle(
        X, Y, X + 15, Y + 15, fill=Pal["superficie"],
        outline=Pal["oro"] if Activo else Pal["bordeFuerte"],
        width=1, tags=(Tag,))
    if Activo:
        Canvas.create_line(X + 4, Y + 8, X + 7, Y + 11,
                           fill=Pal["oro"], width=1, tags=(Tag,))
        Canvas.create_line(X + 7, Y + 11, X + 12, Y + 5,
                           fill=Pal["oro"], width=1, tags=(Tag,))


def _puntos_redondeados(X1, Y1, X2, Y2, Radio):
    R = max(0, min(Radio, (X2 - X1) // 2, (Y2 - Y1) // 2))
    return [
        X1 + R, Y1, X2 - R, Y1, X2, Y1, X2, Y1 + R,
        X2, Y2 - R, X2, Y2, X2 - R, Y2, X1 + R, Y2,
        X1, Y2, X1, Y2 - R, X1, Y1 + R, X1, Y1,
    ]


def rect_redondeado(Lienzo, X1, Y1, X2, Y2, Radio=8, Color=None,
                    Borde="", Grosor=1, Tags=()):
    Color = Color or Lienzo.paleta["superficie"]
    Puntos = _puntos_redondeados(X1, Y1, X2, Y2, Radio)
    if Borde:
        Lienzo.create_polygon(
            Puntos, smooth=True, splinesteps=18, fill=Borde,
            outline=Borde, width=1, tags=Tags,
        )
        PuntosInteriores = _puntos_redondeados(
            X1 + Grosor, Y1 + Grosor, X2 - Grosor, Y2 - Grosor,
            max(0, Radio - Grosor),
        )
        Lienzo.create_polygon(
            PuntosInteriores, smooth=True, splinesteps=18, fill=Color,
            outline="", tags=Tags,
        )
    else:
        Lienzo.create_polygon(
            Puntos, smooth=True, splinesteps=18, fill=Color,
            outline="", tags=Tags,
        )
