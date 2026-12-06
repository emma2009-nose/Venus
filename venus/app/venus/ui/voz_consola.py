"""Barra de voz de la consola de Venus.

Un botón «voz» arriba de la transcripción que despliega la barra de
velocidad y el selector de idioma de la lectura (solo español e inglés).
"""

import tkinter as tk

from .kit import tokens
from .kit.lienzo import linea, rect_redondeado, texto

VEL_MIN = 100
VEL_MAX = 260
VEL_DEF = 170

ALTO_CERRADA = 34
ALTO_ABIERTA = 106


class BarraVoz(tk.Canvas):
    """Botón con la velocidad y el idioma de la voz."""

    def __init__(self, Master, Velocidad=VEL_DEF, Idioma="es", Activa=True,
                 AlVelocidad=None, AlIdioma=None, AlInstrucciones=None,
                 Instrucciones=False, AlPlantillas=None):
        self.paleta = tokens.Paleta()
        super().__init__(
            Master, height=ALTO_CERRADA, bg=self.paleta["fondo"],
            highlightthickness=0, bd=0)
        self.Velocidad = self._VelocidadValida(Velocidad)
        self.Idioma = "en" if str(Idioma).lower().startswith("en") else "es"
        self.Activa = bool(Activa)
        self.AlVelocidad = AlVelocidad
        self.AlIdioma = AlIdioma
        self.AlInstrucciones = AlInstrucciones
        self.AlPlantillas = AlPlantillas
        self.Instrucciones = bool(Instrucciones)
        self.Abierta = False
        self._Arrastrando = False
        self._XEscala = (100, 400)
        self._Redibujando = False
        self.bind("<Configure>", lambda E: self.redibujar())
        self.bind("<B1-Motion>", self._MoverEscala, add="+")
        self.bind("<ButtonRelease-1>", self._SoltarEscala, add="+")
        self.redibujar()

    # ------------------------------------------------------------------
    # API
    # ------------------------------------------------------------------
    @staticmethod
    def _VelocidadValida(Valor):
        try:
            Valor = int(Valor)
        except (TypeError, ValueError):
            Valor = VEL_DEF
        return max(VEL_MIN, min(VEL_MAX, Valor))

    def actualizar(self, Velocidad=None, Idioma=None, Activa=None):
        if Velocidad is not None:
            self.Velocidad = self._VelocidadValida(Velocidad)
        if Idioma is not None:
            self.Idioma = "en" if str(Idioma).lower().startswith("en") else "es"
        if Activa is not None:
            self.Activa = bool(Activa)
        self.redibujar()

    def abrir(self):
        if not self.Abierta:
            self.Abierta = True
            self.redibujar()

    def cerrar(self):
        if self.Abierta:
            self.Abierta = False
            self.redibujar()

    # ------------------------------------------------------------------
    # Dibujo
    # ------------------------------------------------------------------
    def _Alto(self):
        return ALTO_ABIERTA if self.Abierta else ALTO_CERRADA

    def redibujar(self):
        if self._Redibujando:
            return
        self._Redibujando = True
        try:
            self.paleta = tokens.Paleta()
            Pal = self.paleta
            self.configure(bg=Pal["fondo"])
            Alto = self._Alto()
            if int(self.cget("height")) != Alto:
                self.configure(height=Alto)
            self.delete("all")
            Ancho = max(self.winfo_width(), 700)
            linea(self, 0, Alto - 1, Ancho, Alto - 1, Pal["borde"])

            # Botón «voz» (abre y cierra la barra).
            ColorBoton = Pal["oro"] if self.Abierta else Pal["medio"]
            rect_redondeado(
                self, 16, 6, 96, 29, 8, Pal["superficie"],
                Pal["oro"] if self.Abierta else Pal["borde"], 1,
                ("voz:boton",))
            texto(self, 32, 17, "voz", "dato", ColorBoton, "w",
                  Tags=("voz:boton",))
            texto(self, 78, 17, "▴" if self.Abierta else "▾", "dato",
                  ColorBoton, "center", Tags=("voz:boton",))
            Estado = "activada" if self.Activa else "apagada"
            Idioma = "español" if self.Idioma == "es" else "english"
            ColorEstado = Pal["medio"] if self.Activa else Pal["bajo"]
            texto(self, 108, 17,
                  f"{Idioma} · velocidad {self.Velocidad} · {Estado}",
                  "dato", ColorEstado, "w", Tags=("voz:estado",))

            # Botón «instrucciones»: abre el editor del chat actual, y su
            # flecha abre las plantillas guardadas para aplicarlas de golpe.
            ColorInst = Pal["oro"] if self.Instrucciones else Pal["medio"]
            BordeInst = Pal["oro"] if self.Instrucciones else Pal["borde"]
            rect_redondeado(
                self, Ancho - 202, 6, Ancho - 44, 29, 8,
                Pal["superficie"], BordeInst, 1, ("voz:instrucciones",))
            texto(self, Ancho - 192, 17, "instrucciones", "dato",
                  ColorInst, "w", Tags=("voz:instrucciones",))
            rect_redondeado(
                self, Ancho - 40, 6, Ancho - 16, 29, 8,
                Pal["superficie"], BordeInst, 1, ("voz:plantillas",))
            texto(self, Ancho - 28, 17, "▾", "dato", ColorInst, "center",
                  Tags=("voz:plantillas",))

            if not self.Abierta:
                return

            # Barra de velocidad.
            texto(self, 18, 52, "velocidad", "dato", Pal["medio"], "w")
            X0, X1 = self._XEscala
            # Zona de clic cómoda sobre toda la barra (debajo del trazo).
            self.create_rectangle(
                X0, 48, X1, 68, fill=Pal["fondo"], outline="",
                tags=("voz:escala",))
            linea(self, X0, 58, X1, 58, Pal["bordeFuerte"], 2,
                  ("voz:escala",))
            Fraccion = ((self.Velocidad - VEL_MIN) /
                        max(1, (VEL_MAX - VEL_MIN)))
            XKnob = X0 + (X1 - X0) * max(0.0, min(1.0, Fraccion))
            linea(self, X0, 58, XKnob, 58, Pal["oro"], 2, ("voz:escala",))
            self.create_oval(
                XKnob - 6, 52, XKnob + 6, 64, fill=Pal["oro"], outline="",
                tags=("voz:escala",))
            texto(self, X1 + 12, 52, str(self.Velocidad), "dato", Pal["oro"], "w")

            # Selector de idioma: solo español e inglés.
            XIdioma = Ancho - 268
            texto(self, XIdioma, 52, "idioma", "dato", Pal["medio"], "w")
            for Clave, Etiqueta, Inicio, Fin in (
                    ("es", "español", Ancho - 208, Ancho - 132),
                    ("en", "english", Ancho - 124, Ancho - 36)):
                Activo = self.Idioma == Clave
                rect_redondeado(
                    self, Inicio, 46, Fin, 70, 8,
                    Pal["oro"] if Activo else Pal["superficie"],
                    Pal["oro"] if Activo else Pal["borde"], 1,
                    (f"voz:idioma:{Clave}",))
                texto(self, (Inicio + Fin) / 2, 58, Etiqueta, "dato",
                      Pal["oscuro"] if Activo else Pal["medio"], "center",
                      Tags=(f"voz:idioma:{Clave}",))
            texto(self, 18, 88,
                  "La voz lee las respuestas de la IA en todos los modos.",
                  "dato", Pal["bajo"], "w")
        finally:
            self._Redibujando = False
            self._EnlazarZonas()

    def _EnlazarZonas(self):
        self.tag_bind("voz:boton", "<Button-1>", self._PulsarBoton)
        self.tag_bind("voz:boton", "<Enter>",
                      lambda E: self.configure(cursor="hand2"))
        self.tag_bind("voz:boton", "<Leave>",
                      lambda E: self.configure(cursor=""))
        self.tag_bind("voz:escala", "<Button-1>", self._PulsarEscala)
        self.tag_bind("voz:escala", "<Enter>",
                      lambda E: self.configure(cursor="hand2"))
        self.tag_bind("voz:escala", "<Leave>",
                      lambda E: self.configure(cursor=""))
        for Clave in ("es", "en"):
            self.tag_bind(f"voz:idioma:{Clave}", "<Button-1>",
                          lambda E, C=Clave: self._ElegirIdioma(C))
            self.tag_bind(f"voz:idioma:{Clave}", "<Enter>",
                          lambda E: self.configure(cursor="hand2"))
            self.tag_bind(f"voz:idioma:{Clave}", "<Leave>",
                          lambda E: self.configure(cursor=""))
        self.tag_bind("voz:instrucciones", "<Button-1>",
                      self._PulsarInstrucciones)
        self.tag_bind("voz:instrucciones", "<Enter>",
                      lambda E: self.configure(cursor="hand2"))
        self.tag_bind("voz:instrucciones", "<Leave>",
                      lambda E: self.configure(cursor=""))
        self.tag_bind("voz:plantillas", "<Button-1>", self._PulsarPlantillas)
        self.tag_bind("voz:plantillas", "<Enter>",
                      lambda E: self.configure(cursor="hand2"))
        self.tag_bind("voz:plantillas", "<Leave>",
                      lambda E: self.configure(cursor=""))

    # ------------------------------------------------------------------
    # Interacción
    # ------------------------------------------------------------------
    def _PulsarBoton(self, _Evento=None):
        self.Abierta = not self.Abierta
        self.redibujar()
        return "break"

    def _PulsarInstrucciones(self, _Evento=None):
        if callable(self.AlInstrucciones):
            self.AlInstrucciones()
        return "break"

    def _PulsarPlantillas(self, Evento=None):
        if callable(self.AlPlantillas):
            self.AlPlantillas(Evento)
        return "break"

    def marcar_instrucciones(self, Activo):
        """Pinta el botón encendido si este chat tiene instrucciones."""
        Activo = bool(Activo)
        if Activo != self.Instrucciones:
            self.Instrucciones = Activo
            self.redibujar()

    def _PulsarEscala(self, Evento):
        if not self.Abierta:
            return "break"
        self._Arrastrando = True
        self._FijarVelocidad(Evento.x)
        return "break"

    def _MoverEscala(self, Evento):
        if not (self._Arrastrando and self.Abierta):
            return None
        self._FijarVelocidad(Evento.x)
        return "break"

    def _SoltarEscala(self, _Evento=None):
        self._Arrastrando = False
        return None

    def _FijarVelocidad(self, X):
        X0, X1 = self._XEscala
        Fraccion = (float(X) - X0) / max(1, (X1 - X0))
        Fraccion = max(0.0, min(1.0, Fraccion))
        Valor = int(round(VEL_MIN + Fraccion * (VEL_MAX - VEL_MIN)))
        if Valor == self.Velocidad:
            return
        self.Velocidad = Valor
        self.redibujar()
        if callable(self.AlVelocidad):
            self.AlVelocidad(Valor)

    def _ElegirIdioma(self, Clave):
        Clave = "en" if Clave == "en" else "es"
        if Clave == self.Idioma:
            return "break"
        self.Idioma = Clave
        self.redibujar()
        if callable(self.AlIdioma):
            self.AlIdioma(Clave)
        return "break"
