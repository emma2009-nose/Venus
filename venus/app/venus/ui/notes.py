"""Ventana «Ayuda y notas»: guía rápida de Venus y un bloc de notas local.

La ventana tenía antes solo una cabecera, así que el botón «Ayuda y notas»
de Ajustes abría una ventana vacía. Aquí se explica lo básico de la app y se
guarda un bloc de notas rápidas en la tabla de ajustes.
"""
import logging
import sqlite3
import tkinter as tk

from .acciones import instalar_texto
from .kit import BotonCanvas, Enlace, Lienzo, tokens
from .kit.lienzo import linea, rect_redondeado, texto

ClaveNotas = "notas_ayuda"

Ayuda = """CÓMO MOVERTE
La barra de la izquierda abre Consola, Manuales, Cuadernos, Calendario y Ajustes.
El chip de la cabecera y el engranaje también abren Ajustes.

CONSOLA
Escribe abajo y pulsa Enter (Shift+Enter hace un salto de línea).
El botón ··· de la cabecera abre historial, copiar el chat, equipo, terminal y más.
Las pestañas Normal / Profesor / Venus cambian el modo; «generación» se activa
en la barra inferior. Cada modo usa las IAs de forma distinta.

MANUALES
Agrega archivos .txt o .docx. Venus busca fragmentos y cita el manual cuando
es relevante. Con clic derecho sobre un manual puedes renombrarlo o borrarlo.

CUADERNOS
Crea una biblioteca y dentro sus cuadernos. Todo se guarda solo.
«Revisar con Venus» marca posibles errores de lo que has escrito.

CALENDARIO
Cada día puede tener notas con título, hora y texto. Venus avisa con una
notificación del sistema a la hora, aunque la ventana esté cerrada.

AJUSTES
Ahí están las APIs y modelos, los modos de IAs, el tema y tu nombre.
Los prompts y los cuadernos de cada IA viven en ~/.venus/ias/."""


class VentanaNotas:
    def __init__(self, VentanaPadre, BaseDatos):
        self.VentanaPadre = VentanaPadre
        self.BaseDatos = BaseDatos
        self.VentanaNotas = None

    def MostrarVentanaNotas(self):
        if self.VentanaNotas is not None and self.VentanaNotas.winfo_exists():
            self.VentanaNotas.lift()
            self.VentanaNotas.focus_set()
            return

        self.VentanaNotas = tk.Toplevel(self.VentanaPadre)
        self.VentanaNotas.title("Ayuda y notas")
        self.VentanaNotas.geometry("720x660")
        self.VentanaNotas.minsize(720, 660)
        self.VentanaNotas.configure(bg=tokens.Paleta()["fondo"])
        try:
            if self.VentanaPadre.winfo_viewable():
                self.VentanaNotas.transient(self.VentanaPadre)
        except tk.TclError:
            pass
        C = Lienzo(self.VentanaNotas, width=720, height=660)
        C.pack(fill=tk.BOTH, expand=True)
        self.Lienzo = C
        Pal = tokens.Paleta()

        texto(C, 28, 22, "Ayuda y notas", "tituloGrande", Pal["texto"])
        texto(C, 28, 58, "Lo esencial de Venus y un bloc para lo que no quieras perder.",
              "pequeno", Pal["medio"])
        AnchoCerrar = tokens.AnchoTexto(C, "Cerrar", "pequeno")
        Enlace(C, "Cerrar", 692 - AnchoCerrar, 28, self._Cerrar,
               Rol="pequeno", Color=Pal["medio"], ColorHover=Pal["oro"],
               ColorLinea=Pal["oro"], LineaSiempre=False)
        linea(C, 28, 88, 692, 88, Pal["borde"])

        texto(C, 28, 100, "Guía rápida", "dato", Pal["bajo"])
        rect_redondeado(C, 28, 120, 692, 386, 8, Pal["superficie"],
                        Pal["borde"], 1)
        AyudaTexto = tk.Text(
            C, wrap="word", bd=0, highlightthickness=0,
            bg=Pal["superficie"], fg=Pal["texto"],
            font=tokens.Fuente("pequeno"), padx=12, pady=10,
            cursor="xterm", takefocus=1,
        )
        BarraAyuda = tk.Scrollbar(C, orient="vertical", command=AyudaTexto.yview)
        AyudaTexto.configure(yscrollcommand=BarraAyuda.set)
        C.create_window(30, 122, window=AyudaTexto, anchor="nw",
                        width=642, height=262)
        C.create_window(676, 122, window=BarraAyuda, anchor="nw",
                        width=14, height=262)
        AyudaTexto.insert("1.0", Ayuda)
        AyudaTexto.configure(state="disabled")
        instalar_texto(AyudaTexto, Editable=False)

        texto(C, 28, 400, "Tus notas (se guardan en este equipo)", "dato",
              Pal["bajo"])
        rect_redondeado(C, 28, 420, 692, 574, 8, Pal["superficie"],
                        Pal["borde"], 1)
        self.Campo = tk.Text(
            C, wrap="word", undo=True, bd=0, highlightthickness=0,
            bg=Pal["superficie"], fg=Pal["texto"],
            insertbackground=Pal["oro"], font=tokens.Fuente("cuerpo"),
            padx=12, pady=10,
        )
        BarraNotas = tk.Scrollbar(C, orient="vertical", command=self.Campo.yview)
        self.Campo.configure(yscrollcommand=BarraNotas.set)
        C.create_window(30, 422, window=self.Campo, anchor="nw",
                        width=642, height=150)
        C.create_window(676, 422, window=BarraNotas, anchor="nw",
                        width=14, height=150)
        self.Campo.insert("1.0", self._LeerNotas())
        self.Campo.edit_modified(False)
        instalar_texto(self.Campo, Editable=True)

        BotonCanvas(C, "Guardar notas", 28, 592, 170, 38, self._Guardar,
                    Variante="primario")
        self._Estado = texto(C, 214, 604, "Se guardan en ~/.venus/venus.db",
                             "dato", Pal["bajo"])
        Enlace(C, "Cerrar", 692 - AnchoCerrar, 604, self._Cerrar,
               Rol="pequeno", Color=Pal["medio"], ColorHover=Pal["oro"],
               ColorLinea=Pal["oro"], LineaSiempre=False)

        self.VentanaNotas.protocol("WM_DELETE_WINDOW", self._Cerrar)
        # Al cambiar de tema se cierran las ventanas: guardar antes.
        self.VentanaNotas.cerrarGuardando = self._Cerrar
        self._Centrar(720, 660)

    def _LeerNotas(self):
        try:
            return self.BaseDatos.LeerAjuste(ClaveNotas) or ""
        except sqlite3.Error:
            logging.exception("No se pudieron leer las notas rápidas")
            return ""

    def _Guardar(self):
        try:
            self.BaseDatos.GuardarAjuste(
                ClaveNotas, self.Campo.get("1.0", "end-1c"))
        except sqlite3.Error:
            logging.exception("No se pudieron guardar las notas rápidas")
            self._PonerEstado("No se pudieron guardar las notas.")
            return
        self.Campo.edit_modified(False)
        self._PonerEstado("Notas guardadas.")

    def _PonerEstado(self, Mensaje):
        try:
            self.Lienzo.itemconfigure(self._Estado, text=Mensaje)
        except (tk.TclError, AttributeError):
            pass

    def _Cerrar(self):
        # Al cerrar se guarda sin preguntar: son notas rápidas.
        try:
            if self.Campo.winfo_exists() and self.Campo.edit_modified():
                self._Guardar()
        except (tk.TclError, AttributeError):
            pass
        try:
            self.VentanaNotas.destroy()
        except tk.TclError:
            pass

    def _Centrar(self, Ancho, Alto):
        self.VentanaNotas.update_idletasks()
        X = max(0, (self.VentanaNotas.winfo_screenwidth() - Ancho) // 2)
        Y = max(0, (self.VentanaNotas.winfo_screenheight() - Alto) // 3)
        self.VentanaNotas.geometry(f"{Ancho}x{Alto}+{X}+{Y}")
