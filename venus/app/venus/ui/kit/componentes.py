
from . import tokens


class Enlace:
    _Secuencia = 0

    def __init__(self, Lienzo, Texto, X, Y, Comando, Rol="cuerpo",
                 Color=None, ColorHover=None, ColorLinea=None,
                 LineaSiempre=False, ConFlecha=False, Fondo=None, Centrar=False):
        Enlace._Secuencia += 1
        self.Lienzo = Lienzo
        self.Texto = Texto
        self.Comando = Comando
        self.Tag = f"enlace:{Enlace._Secuencia}"
        self.paleta = Lienzo.paleta
        self.Color = Color or self.paleta["texto"]
        self.ColorHover = ColorHover or self.paleta["oro"]
        self.ColorLinea = ColorLinea or self.paleta["oro"]
        self.LineaSiempre = LineaSiempre
        self.ConFlecha = ConFlecha
        self.Fondo = Fondo or self.paleta["fondo"]
        self.Rol = Rol
        self.XBase = int(X)
        self.Y = int(Y)
        self.Centrar = Centrar
        self.X = int(X)
        self._Hover = False
        self._Foco = False
        self._Desplazada = False
        self._Crear()

    def _Crear(self):
        self.AnchoTexto = tokens.AnchoTexto(self.Lienzo, self.Texto, self.Rol)
        self.AltoTexto = tokens.AltoTexto(self.Lienzo, self.Rol)
        if self.Centrar:
            self.X = int(self.XBase - self.AnchoTexto / 2)
        self.Ancho = self.AnchoTexto + (18 if self.ConFlecha else 0)
        self._Hit = self.Lienzo.create_rectangle(
            self.X - 2, self.Y - 4, self.X + self.Ancho + 2,
            self.Y + self.AltoTexto + 6,
            fill=self.Fondo, outline="", tags=(self.Tag, f"{self.Tag}:hit"),
        )
        self.Lienzo.tag_lower(f"{self.Tag}:hit")
        self._Texto = self.Lienzo.create_text(
            self.X, self.Y, text=self.Texto, anchor="nw",
            fill=self.Color, font=tokens.Fuente(self.Rol), tags=(self.Tag,),
        )
        LineaY = self.Y + self.AltoTexto + 2
        ColorLinea = self.ColorLinea if self.LineaSiempre else self.Fondo
        self._Linea = self.Lienzo.create_line(
            self.X, LineaY, self.X + self.AnchoTexto, LineaY,
            fill=ColorLinea, width=1, tags=(self.Tag,),
        )
        self._Flecha = []
        if self.ConFlecha:
            FX = self.X + self.AnchoTexto + 8
            YF = self.Y + self.AltoTexto // 2
            self._Flecha = [
                self.Lienzo.create_line(FX, YF, FX + 9, YF,
                                        fill=self.ColorLinea, width=1, tags=(self.Tag,)),
                self.Lienzo.create_line(FX + 5, YF - 4, FX + 9, YF,
                                        fill=self.ColorLinea, width=1, tags=(self.Tag,)),
                self.Lienzo.create_line(FX + 5, YF + 4, FX + 9, YF,
                                        fill=self.ColorLinea, width=1, tags=(self.Tag,)),
            ]
        self.Lienzo.tag_bind(self.Tag, "<Enter>", self._Entrar)
        self.Lienzo.tag_bind(self.Tag, "<Leave>", self._Salir)
        self.Lienzo.tag_bind(self.Tag, "<Button-1>", self._Pulsar)

    def _Entrar(self, _Evento=None):
        self._Hover = True
        self.Lienzo.configure(cursor="hand2")
        self._Pintar()

    def _Salir(self, _Evento=None):
        self._Hover = False
        self.Lienzo.configure(cursor="")
        self._Pintar()

    def _Pulsar(self, _Evento=None):
        self.Lienzo.focus_set()
        if callable(self.Comando):
            self.Comando()
        return "break"

    def enfocar(self, Activo):
        self._Foco = bool(Activo)
        self._Pintar()

    def _Pintar(self):
        Activo = self._Hover or self._Foco
        Color = self.ColorHover if Activo else self.Color
        self.Lienzo.itemconfigure(self._Texto, fill=Color)
        ColorLinea = self.ColorLinea if (Activo or self.LineaSiempre) else self.Fondo
        self.Lienzo.itemconfigure(self._Linea, fill=ColorLinea,
                                  width=2 if self._Foco else 1)
        if self.ConFlecha:
            if Activo and not self._Desplazada:
                for Item in self._Flecha:
                    self.Lienzo.move(Item, 3, 0)
                self._Desplazada = True
            elif not Activo and self._Desplazada:
                for Item in self._Flecha:
                    self.Lienzo.move(Item, -3, 0)
                self._Desplazada = False

    def destruir(self):
        self.Lienzo.delete(self.Tag)


class BotonCanvas:
    _Secuencia = 0

    def __init__(self, Lienzo, Texto, X, Y, Ancho, Alto, Comando,
                 Variante="primario", ConFlecha=False):
        BotonCanvas._Secuencia += 1
        self.Lienzo = Lienzo
        self.Texto = Texto
        self.Comando = Comando
        self.Variante = Variante
        self.ConFlecha = ConFlecha
        self.X = int(X)
        self.Y = int(Y)
        self.Ancho = int(Ancho)
        self.Alto = int(Alto)
        self.Tag = f"boton:{BotonCanvas._Secuencia}"
        self.paleta = Lienzo.paleta
        self._Hover = False
        self._Foco = False
        self._Presionado = False
        self._Crear()

    def _Colores(self):
        Pal = self.paleta
        if self.Variante == "primario":
            return Pal["oro"], Pal["oro"], Pal["oscuro"], Pal["oroOscuro"], Pal["oscuro"]
        return Pal["superficie"], Pal["bordeFuerte"], Pal["texto"], Pal["superficie"], Pal["oro"]

    def _Crear(self):
        from .lienzo import _puntos_redondeados
        Fondo, Borde, Texto, _HoverFondo, _HoverTexto = self._Colores()
        self._Puntos = _puntos_redondeados(self.X, self.Y, self.X + self.Ancho,
                                           self.Y + self.Alto, 7)
        self.Lienzo.create_polygon(
            self._Puntos, smooth=True, splinesteps=18, fill=Borde,
            outline=Borde, width=1, tags=(self.Tag, f"{self.Tag}:borde"),
        )
        self._PuntosInteriores = _puntos_redondeados(
            self.X + 1, self.Y + 1, self.X + self.Ancho - 1,
            self.Y + self.Alto - 1, 6)
        self.Lienzo.create_polygon(
            self._PuntosInteriores, smooth=True, splinesteps=18, fill=Fondo,
            outline="", tags=(self.Tag, f"{self.Tag}:fondo"),
        )
        self._Texto = self.Lienzo.create_text(
            self.X + 16, self.Y + self.Alto / 2, text=self.Texto, anchor="w",
            fill=Texto, font=tokens.Fuente("cuerpoFuerte"),
            tags=(self.Tag, f"{self.Tag}:texto"),
        )
        self._Flecha = []
        if self.ConFlecha:
            FX = self.X + self.Ancho - 22
            FY = self.Y + self.Alto / 2
            Color = Texto
            self._Flecha = [
                self.Lienzo.create_line(FX - 6, FY, FX + 5, FY, fill=Color,
                                        width=1, tags=(self.Tag, f"{self.Tag}:flecha")),
                self.Lienzo.create_line(FX + 1, FY - 4, FX + 5, FY, fill=Color,
                                        width=1, tags=(self.Tag, f"{self.Tag}:flecha")),
                self.Lienzo.create_line(FX + 1, FY + 4, FX + 5, FY, fill=Color,
                                        width=1, tags=(self.Tag, f"{self.Tag}:flecha")),
            ]
        PuntosFoco = _puntos_redondeados(self.X - 2, self.Y - 2,
                                         self.X + self.Ancho + 2,
                                         self.Y + self.Alto + 2, 9)
        self._FocoId = self.Lienzo.create_polygon(
            PuntosFoco, smooth=True, splinesteps=18, fill="",
            outline=self.paleta["oro"], width=2, state="hidden",
            tags=(self.Tag, f"{self.Tag}:foco"),
        )
        self.Lienzo.tag_bind(self.Tag, "<Enter>", self._Entrar)
        self.Lienzo.tag_bind(self.Tag, "<Leave>", self._Salir)
        self.Lienzo.tag_bind(self.Tag, "<Button-1>", self._Presionar)
        self.Lienzo.tag_bind(self.Tag, "<ButtonRelease-1>", self._Soltar)

    def _Entrar(self, _Evento=None):
        self._Hover = True
        self.Lienzo.configure(cursor="hand2")
        self._Pintar()

    def _Salir(self, _Evento=None):
        self._Hover = False
        self.Lienzo.configure(cursor="")
        if self._Presionado:
            self._Mover(-1)
            self._Presionado = False
        self._Pintar()

    def _Presionar(self, _Evento=None):
        if not self._Presionado:
            self._Mover(1)
            self._Presionado = True
        return "break"

    def _Soltar(self, _Evento=None):
        if self._Presionado:
            self._Mover(-1)
            self._Presionado = False
            if callable(self.Comando):
                self.Comando()
        return "break"

    def _Mover(self, Dy):
        for Item in self.Lienzo.find_withtag(self.Tag):
            self.Lienzo.move(Item, 0, Dy)

    def enfocar(self, Activo):
        self._Foco = bool(Activo)
        self.Lienzo.itemconfigure(self._FocoId, state="normal" if self._Foco else "hidden")

    def _Pintar(self):
        Fondo, Borde, Texto, HoverFondo, HoverTexto = self._Colores()
        if self.Variante == "primario":
            self.Lienzo.itemconfigure(f"{self.Tag}:borde", fill=HoverFondo if self._Hover else Borde)
            self.Lienzo.itemconfigure(f"{self.Tag}:fondo", fill=HoverFondo if self._Hover else Fondo)
            self.Lienzo.itemconfigure(f"{self.Tag}:texto", fill=HoverTexto)
            for Item in self.Lienzo.find_withtag(f"{self.Tag}:flecha"):
                self.Lienzo.itemconfigure(Item, fill=HoverTexto)
        else:
            self.Lienzo.itemconfigure(f"{self.Tag}:borde", fill=HoverTexto if self._Hover else Borde)
            self.Lienzo.itemconfigure(f"{self.Tag}:fondo", fill=HoverFondo)
            self.Lienzo.itemconfigure(f"{self.Tag}:texto",
                                      fill=HoverTexto if self._Hover else Texto)
            for Item in self.Lienzo.find_withtag(f"{self.Tag}:flecha"):
                self.Lienzo.itemconfigure(Item, fill=HoverTexto if self._Hover else Texto)

    def destruir(self):
        self.Lienzo.delete(self.Tag)
