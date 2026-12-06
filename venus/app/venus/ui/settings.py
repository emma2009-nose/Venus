import logging
import sqlite3
import tkinter as tk
from tkinter import messagebox

from ia.codigo.proveedores import CarpetaBase, CrearEstructura

from .. import state
from ..config import NombrePredeterminado, Paletas, RutaTema
from ..system import AbrirConSistema
from ..theme import CambiarTemaEnVivo, TemaEnUso
from .dialogs import PedirNombreDialogo
from .kit import BotonCanvas, Enlace, Lienzo, tokens
from .kit.lienzo import linea, texto


class VentanaAjustes:
    def __init__(self, VentanaPadre, BaseDatos, ModuloNotas,
                 AbrirConfig, AbrirPerfiles=None):
        self.VentanaPadre = VentanaPadre
        self.BaseDatos = BaseDatos
        self.ModuloNotas = ModuloNotas
        self.AbrirConfig = AbrirConfig
        self.AbrirPerfiles = AbrirPerfiles or AbrirConfig
        self.VentanaAjustes = None
        self.VentanaIa = None

    def MostrarVentanaAjustes(self):
        if self.VentanaAjustes is not None and self.VentanaAjustes.winfo_exists():
            self.VentanaAjustes.lift()
            return
        self.VentanaAjustes = tk.Toplevel(self.VentanaPadre)
        self.VentanaAjustes.title("Ajustes")
        self.VentanaAjustes.resizable(False, False)
        self.VentanaAjustes.configure(bg=tokens.Paleta()["fondo"])
        try:
            if self.VentanaPadre.winfo_viewable():
                self.VentanaAjustes.transient(self.VentanaPadre)
        except tk.TclError:
            pass
        C = Lienzo(self.VentanaAjustes, width=440, height=430)
        C.pack(fill=tk.BOTH, expand=True)
        Pal = tokens.Paleta()
        texto(C, 28, 24, "Ajustes", "tituloGrande", Pal["texto"])
        AnchoCerrar = tokens.AnchoTexto(C, "Cerrar", "pequeno")
        Enlace(C, "Cerrar", 412 - AnchoCerrar, 30, self.VentanaAjustes.destroy,
               Rol="pequeno", Color=Pal["medio"], ColorHover=Pal["oro"],
               ColorLinea=Pal["oro"], LineaSiempre=False)
        linea(C, 28, 70, 412, 70, Pal["borde"])

        Opciones = (
            ("IAs y modelos", self.MenuIa),
            ("Ayuda y notas", self.ModuloNotas.MostrarVentanaNotas),
            ("Cambiar nombre", self.CambiarNombre),
            (f"Tema: {Paletas[TemaEnUso()]['nombre']}", self.CambiarTema),
        )
        Y = 92
        for Etiqueta, Comando in Opciones:
            BotonCanvas(C, Etiqueta, 28, Y, 384, 46, Comando,
                        Variante="secundario")
            Y += 60
        texto(C, 28, 358,
              "Venus · cuatro agentes, un archivo, una consola.",
              "dato", Pal["bajo"])
        self.VentanaAjustes.protocol("WM_DELETE_WINDOW", self.VentanaAjustes.destroy)
        self._Centrar(self.VentanaAjustes, 440, 430)

    def MenuIa(self, VentanaPadre=None):
        """Menú de IAs. Se puede abrir desde Ajustes o directamente (chip de Inicio)."""
        if self.VentanaIa is not None and self.VentanaIa.winfo_exists():
            self.VentanaIa.lift()
            return
        if VentanaPadre is None:
            if (self.VentanaAjustes is not None
                    and self.VentanaAjustes.winfo_exists()):
                VentanaPadre = self.VentanaAjustes
            else:
                VentanaPadre = self.VentanaPadre
        self.VentanaIa = tk.Toplevel(VentanaPadre)
        self.VentanaIa.title("IA")
        self.VentanaIa.resizable(False, False)
        self.VentanaIa.configure(bg=tokens.Paleta()["fondo"])
        try:
            self.VentanaIa.transient(VentanaPadre)
        except tk.TclError:
            pass
        C = Lienzo(self.VentanaIa, width=400, height=330)
        C.pack(fill=tk.BOTH, expand=True)
        Pal = tokens.Paleta()
        texto(C, 28, 24, "IA", "tituloGrande", Pal["texto"])
        linea(C, 28, 70, 372, 70, Pal["borde"])
        Opciones = (
            ("Perfiles de IA", self.AbrirPerfiles),
            ("Editar APIs y modelos", self.AbrirConfig),
            ("Abrir carpeta de IAs", self.AbrirCarpetaIAs),
        )
        Y = 92
        for Etiqueta, Comando in Opciones:
            BotonCanvas(C, Etiqueta, 28, Y, 344, 46, Comando,
                        Variante="secundario")
            Y += 60
        AnchoCerrar = tokens.AnchoTexto(C, "Cerrar", "pequeno")
        Enlace(C, "Cerrar", 200 - AnchoCerrar / 2, 286,
               self.VentanaIa.destroy, Rol="pequeno", Color=Pal["medio"],
               ColorHover=Pal["oro"], ColorLinea=Pal["oro"], LineaSiempre=False)
        self._Centrar(self.VentanaIa, 400, 330)

    def AbrirCarpetaIAs(self):
        try:
            CrearEstructura(1)
            AbrirConSistema(CarpetaBase())
        except Exception as E:
            logging.exception("No se pudo abrir la carpeta de IAs")
            Padre = next((V for V in (self.VentanaIa, self.VentanaAjustes)
                          if V is not None and V.winfo_exists()), None)
            messagebox.showerror("IAs", f"No se pudo abrir la carpeta:\n\n{E}",
                                 parent=Padre)

    def CambiarNombre(self):
        Actual = state.NombreUsuario if state.NombreUsuario != NombrePredeterminado else ""
        Nuevo = PedirNombreDialogo(
            self.VentanaAjustes, "Cambiar nombre",
            "Escribe tu nuevo nombre:", Actual, "Guardar", "Cancelar")
        if Nuevo is None:
            return
        try:
            self.BaseDatos.GuardarAjuste("nombre_usuario", Nuevo)
            self.BaseDatos.GuardarAjuste("nombre_pedido", "1")
        except sqlite3.Error as E:
            logging.exception("No se pudo guardar el nombre")
            messagebox.showerror("Error", f"No se pudo guardar el nombre:\n\n{E}",
                                 parent=self.VentanaAjustes)
            return
        state.NombreUsuario = Nuevo or NombrePredeterminado
        Inicio = getattr(self.VentanaPadre, "Inicio", None)
        if Inicio is not None:
            try:
                Inicio.refrescar()
            except Exception:
                logging.exception("No se pudo refrescar Inicio tras cambiar el nombre")
        messagebox.showinfo("Nombre", f"Nombre guardado: {state.NombreUsuario}",
                            parent=self.VentanaAjustes)

    def CambiarTema(self):
        Pal = tokens.Paleta()
        V = tk.Toplevel(self.VentanaAjustes)
        V.title("Tema")
        V.resizable(False, False)
        V.configure(bg=Pal["fondo"])
        C = Lienzo(V, width=420, height=300)
        C.pack(fill=tk.BOTH, expand=True)
        Elegido = {"tema": TemaEnUso()}

        def Dibujar():
            ActualPal = tokens.Paleta()
            C.delete("all")
            texto(C, 28, 24, "Tema", "tituloGrande", ActualPal["texto"])
            linea(C, 28, 70, 392, 70, ActualPal["borde"])
            for Indice, (Clave, Datos) in enumerate(Paletas.items()):
                Y = 96 + Indice * 54
                Activo = Clave == Elegido["tema"]
                C.create_oval(30, Y + 4, 44, Y + 18,
                              outline=ActualPal["oro"] if Activo else ActualPal["bordeFuerte"],
                              width=1, tags=(f"tema:{Clave}",))
                if Activo:
                    C.create_oval(34, Y + 8, 40, Y + 14,
                                  fill=ActualPal["oro"], outline="",
                                  tags=(f"tema:{Clave}",))
                texto(C, 56, Y, Datos["nombre"], "cuerpo", ActualPal["texto"],
                      Tags=(f"tema:{Clave}",))
                C.tag_bind(f"tema:{Clave}", "<Button-1>",
                           lambda E, K=Clave: (Elegido.update(tema=K), Dibujar()))
                C.tag_bind(f"tema:{Clave}", "<Enter>",
                           lambda E: C.configure(cursor="hand2"))
                C.tag_bind(f"tema:{Clave}", "<Leave>",
                           lambda E: C.configure(cursor=""))
            BotonCanvas(C, "Aplicar tema", 244, 232, 148, 38, Aplicar,
                        Variante="primario", ConFlecha=True)

        def Aplicar():
            Tema = Elegido["tema"]
            try:
                RutaTema.parent.mkdir(parents=True, exist_ok=True)
                RutaTema.write_text(Tema, encoding="utf-8")
            except OSError as E:
                logging.exception("No se pudo guardar el tema")
                messagebox.showerror("Tema", f"No se pudo guardar el tema:\n\n{E}",
                                     parent=V)
                return
            V.destroy()
            CambiarTemaEnVivo(self.VentanaPadre, Tema)

        Dibujar()
        self._Centrar(V, 420, 300)

    def _Centrar(self, Ventana, Ancho, Alto):
        Ventana.update_idletasks()
        X = (Ventana.winfo_screenwidth() - Ancho) // 2
        Y = (Ventana.winfo_screenheight() - Alto) // 3
        Ventana.geometry(f"{Ancho}x{Alto}+{max(X, 0)}+{max(Y, 0)}")
