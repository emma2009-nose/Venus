import tkinter as tk

from .kit import BotonCanvas, Enlace, Lienzo, tokens
from .kit.lienzo import _puntos_redondeados, linea, rect_redondeado, texto

# Franjas del menú Planifica. De momento todas comparten la misma franja:
# el menú replica las ocho filas del prototipo, listas para personalizarse.
Horarios = ("12:00 → 1:00",) * 8


class VentanaPlanifica:
    """Menú de planificación que se despliega desde Calendario."""

    Ancho = 480
    Alto = 700

    def __init__(self, VentanaPadre):
        self.Ventana = tk.Toplevel(VentanaPadre)
        self.Ventana.title("Planifica")
        self.Ventana.configure(bg=tokens.Paleta()["fondo"])
        self.Ventana.resizable(False, False)
        try:
            if VentanaPadre.winfo_viewable():
                self.Ventana.transient(VentanaPadre)
        except tk.TclError:
            pass
        self.Lienzo = Lienzo(self.Ventana, width=self.Ancho, height=self.Alto)
        self.Lienzo.pack()
        self.Dibujar()
        self.Ventana.protocol("WM_DELETE_WINDOW", self.Cerrar)
        self._Centrar()

    def _Centrar(self):
        self.Ventana.update_idletasks()
        Ancho = self.Ventana.winfo_width()
        Alto = self.Ventana.winfo_height()
        X = max(0, (self.Ventana.winfo_screenwidth() - Ancho) // 2)
        Y = max(0, (self.Ventana.winfo_screenheight() - Alto) // 2)
        self.Ventana.geometry(f"+{X}+{Y}")

    def Dibujar(self):
        C = self.Lienzo
        Pal = tokens.Paleta()
        C.configure(bg=Pal["fondo"])
        C.delete("all")
        texto(C, 28, 22, "Planifica", "tituloGrande", Pal["texto"])
        texto(C, 28, 60, "Elige un horario para tu plan.", "pequeno",
              Pal["medio"])
        Enlace(C, "Cerrar", self.Ancho - 62, 30, self.Cerrar,
               Rol="pequeno", Color=Pal["medio"], ColorHover=Pal["oro"],
               ColorLinea=Pal["oro"], LineaSiempre=False)
        linea(C, 28, 94, self.Ancho - 28, 94, Pal["borde"])

        for Indice, Franja in enumerate(Horarios):
            Y = 112 + Indice * 71
            FilaInicio = 28
            FilaFin = self.Ancho - 28
            rect_redondeado(C, FilaInicio, Y, FilaFin, Y + 61, 10,
                            Pal["superficie"], Pal["borde"], 1)
            C.create_text(FilaInicio + 18, Y + 24, text=Franja, anchor="w",
                          fill=Pal["texto"],
                          font=("DejaVu Sans", 15, "bold"))
            texto(C, FilaInicio + 18, Y + 43, "pm", "dato", Pal["medio"])
            self._Pildora(C, FilaFin - 136, Y + 14, 120, 33,
                          self._AbrirHorario, Indice, Pal)

    def _Pildora(self, C, X, Y, Ancho, Alto, Comando, Indice, Pal):
        """Botón en forma de píldora con la flecha, como en el prototipo."""
        Tag = f"planifica:horario:{Indice}"
        Fondo = (f"{Tag}:fondo",)
        Flecha = (f"{Tag}:flecha",)
        Centro = Y + Alto / 2

        C.create_polygon(
            _puntos_redondeados(X, Y, X + Ancho, Y + Alto, Alto / 2),
            smooth=True, splinesteps=18, fill=Pal["bordeFuerte"],
            outline="", tags=(Tag, f"{Tag}:borde"))
        C.create_polygon(
            _puntos_redondeados(X + 1, Y + 1, X + Ancho - 1, Y + Alto - 1,
                                Alto / 2 - 1),
            smooth=True, splinesteps=18, fill=Pal["bordeFuerte"],
            outline="", tags=(Tag, *Fondo))
        C.create_line(X + 28, Centro, X + Ancho - 34, Centro,
                      fill=Pal["texto"], width=1, tags=(Tag, *Flecha))
        C.create_polygon(
            X + Ancho - 37, Centro - 8, X + Ancho - 21, Centro,
            X + Ancho - 37, Centro + 8,
            fill=Pal["texto"], outline="", tags=(Tag, *Flecha))

        def Entrar(_Evento=None):
            C.itemconfigure(Fondo, fill=Pal["oro"])
            C.itemconfigure(Flecha, fill=Pal["oscuro"])
            C.configure(cursor="hand2")

        def Salir(_Evento=None):
            C.itemconfigure(Fondo, fill=Pal["bordeFuerte"])
            C.itemconfigure(Flecha, fill=Pal["texto"])
            C.configure(cursor="")

        C.tag_bind(Tag, "<Enter>", Entrar)
        C.tag_bind(Tag, "<Leave>", Salir)
        C.tag_bind(Tag, "<Button-1>",
                   lambda E, I=Indice: (Comando(I), "break")[1])

    def _AbrirHorario(self, Indice):
        """Abre el detalle de una franja con los tres botones del prototipo."""
        Franja = Horarios[Indice]
        V = tk.Toplevel(self.Ventana)
        V.title(f"Horario #{Indice + 1} - {Franja}")
        V.configure(bg=tokens.Paleta()["fondo"])
        V.geometry("430x300")
        V.resizable(False, False)
        V.transient(self.Ventana)
        Pal = tokens.Paleta()
        C = Lienzo(V, width=430, height=300)
        C.pack(fill=tk.BOTH, expand=True)
        texto(C, 22, 20, f"Horario #{Indice + 1}", "tituloGrande",
              Pal["texto"])
        Enlace(C, "Cerrar", 352, 28, V.destroy, Rol="pequeno",
               Color=Pal["medio"], ColorHover=Pal["oro"],
               ColorLinea=Pal["oro"], LineaSiempre=False)
        linea(C, 22, 58, 408, 58, Pal["borde"])
        C.create_text(22, 80, text=Franja, anchor="w", fill=Pal["texto"],
                      font=("DejaVu Sans", 15, "bold"))
        texto(C, 22, 102, "pm", "dato", Pal["medio"])
        texto(C, 22, 132, "Elige una opción para esta franja.", "pequeno",
              Pal["medio"])
        BotonCanvas(C, "Aceptar", 22, 236, 112, 38, V.destroy,
                    Variante="primario")
        BotonCanvas(C, "Cancelar", 146, 236, 112, 38, V.destroy,
                    Variante="secundario")
        BotonCanvas(C, "Revisar", 270, 236, 112, 38, V.destroy,
                    Variante="secundario")

    def Cerrar(self):
        try:
            self.Ventana.destroy()
        except tk.TclError:
            pass
