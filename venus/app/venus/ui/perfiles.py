import logging
import tkinter as tk
from tkinter import messagebox

from ia.codigo.proveedores import (
    BorrarIAsPerfil, BorrarPerfil, CambiarPerfil, CrearPerfil, LeerPerfil,
    LeerPerfilActivo, PerfilesDisponibles, RenombrarPerfil, Roles,
)
from .dialogs import PedirTextoDialogo
from .kit import BotonCanvas, Enlace, Lienzo, tokens
from .kit.lienzo import linea, rect_redondeado, texto


class VentanaPerfiles:
    def __init__(self, VentanaPadre, BaseDatos, AlCambiar=None, AbrirConfig=None):
        self.VentanaPadre = VentanaPadre
        self.BaseDatos = BaseDatos
        self.AlCambiar = AlCambiar
        self.AbrirConfig = AbrirConfig
        self.Ventana = tk.Toplevel(VentanaPadre)
        self.Ventana.title("Modo de IAs")
        self.Ventana.configure(bg=tokens.Paleta()["fondo"])
        try:
            if VentanaPadre.winfo_viewable():
                self.Ventana.transient(VentanaPadre)
        except tk.TclError:
            pass
        self.Lienzo = Lienzo(self.Ventana, width=700, height=600)
        self.Lienzo.pack(fill=tk.BOTH, expand=True)
        self.dibujar()
        self.Ventana.protocol("WM_DELETE_WINDOW", self.Cerrar)
        self._Centrar()

    def dibujar(self):
        C = self.Lienzo
        Pal = tokens.Paleta()
        C.configure(bg=Pal["fondo"])
        C.delete("all")
        Perfiles = PerfilesDisponibles()
        Activo = LeerPerfilActivo()
        Ancho = 700
        Alto = min(720, 210 + max(1, len(Perfiles)) * 96)
        C.configure(width=Ancho, height=Alto)
        self.Ventana.geometry(f"{Ancho}x{Alto}")
        texto(C, 28, 24, "Modo de IAs", "tituloGrande", Pal["texto"])
        texto(C, 28, 60, "Elige el modo activo. El chat usará sus APIs en el próximo mensaje.",
              "pequeno", Pal["medio"])
        AnchoCerrar = tokens.AnchoTexto(C, "Cerrar", "pequeno")
        Enlace(C, "Cerrar", Ancho - 28 - AnchoCerrar, 28, self.Cerrar,
               Rol="pequeno", Color=Pal["medio"], ColorHover=Pal["oro"],
               ColorLinea=Pal["oro"], LineaSiempre=False)
        linea(C, 28, 86, Ancho - 28, 86, Pal["borde"])

        Y = 104
        for Perfil in Perfiles:
            Nombre = Perfil["nombre"]
            Etiqueta = Perfil["etiqueta"]
            Ias = LeerPerfil(Nombre)
            rect_redondeado(C, 28, Y, Ancho - 28, Y + 84, 8,
                            Pal["superficie"], Pal["borde"], 1,
                            Tags=(f"perf:{Nombre}",))
            texto(C, 46, Y + 14, Etiqueta, "titulo", Pal["texto"],
                  Tags=(f"perf:{Nombre}",))
            if Nombre == Activo:
                texto(C, 46 + tokens.AnchoTexto(C, Etiqueta, "titulo") + 10,
                      Y + 18, "activo", "dato", Pal["oro"],
                      Tags=(f"perf:{Nombre}",))
            Detalle = " · ".join(
                f"{Roles[I]['nombre']}: {Ias[I].Modelo or '—'}"
                for I in (1, 2, 3, 4))
            texto(C, 46, Y + 44, self._Recortar(Detalle, 82), "dato", Pal["medio"],
                  Tags=(f"perf:{Nombre}",))
            if Nombre == Activo:
                texto(C, 46, Y + 62, "en uso", "dato", Pal["bajo"],
                      Tags=(f"perf:{Nombre}",))
            else:
                self._Enlace(C, "Usar", Ancho - 160, Y + 18,
                             lambda N=Nombre: self._Usar(N), Pal)
            self._Enlace(C, "Renombrar equipo", Ancho - 160, Y + 62,
                         lambda N=Nombre, E=Etiqueta: self._Renombrar(N, E), Pal)
            C.tag_bind(f"perf:{Nombre}", "<Button-3>",
                       lambda E, N=Nombre, Et=Etiqueta: self._Menu(E, N, Et))
            C.tag_bind(f"perf:{Nombre}", "<Button-2>",
                       lambda E, N=Nombre, Et=Etiqueta: self._Menu(E, N, Et))
            Y += 96

        Pie = Alto - 58
        linea(C, 28, Pie - 12, Ancho - 28, Pie - 12, Pal["borde"])
        BotonCanvas(C, "Nuevo perfil", 28, Pie, 150, 38, self._NuevoPerfil,
                    Variante="primario")
        BotonCanvas(C, "Editar APIs", 190, Pie, 150, 38, self._Editar,
                    Variante="secundario")
        BotonCanvas(C, "Borrar perfil", 352, Pie, 150, 38,
                    self._BorrarPerfilActivo, Variante="secundario")
        AnchoBorrar = tokens.AnchoTexto(C, "Borrar todas las IAs", "pequeno")
        Enlace(C, "Borrar todas las IAs", Ancho - 28 - AnchoBorrar, Pie + 12,
               self._BorrarIAs, Rol="pequeno", Color=Pal["medio"],
               ColorHover=Pal["rojo"], ColorLinea=Pal["rojo"], LineaSiempre=False)

    def _Enlace(self, C, Texto, X, Y, Comando, Pal):
        Ancho = tokens.AnchoTexto(C, Texto, "pequeno")
        Enlace(C, Texto, X + 120 - Ancho, Y, Comando, Rol="pequeno",
               Color=Pal["medio"], ColorHover=Pal["oro"], ColorLinea=Pal["oro"],
               LineaSiempre=False)

    def _Menu(self, Evento, Nombre, Etiqueta):
        Pal = tokens.Paleta()
        Menu = tk.Menu(self.Ventana, tearoff=0, bd=0, bg=Pal["superficie"],
                       fg=Pal["texto"], activebackground=Pal["oro"],
                       activeforeground=Pal["oscuro"])
        Menu.add_command(label="Usar",
                         command=lambda: self._Usar(Nombre))
        Menu.add_command(label="Renombrar equipo",
                         command=lambda: self._Renombrar(Nombre, Etiqueta))
        Menu.add_separator()
        Menu.add_command(label="Borrar perfil",
                         command=lambda: self._BorrarPerfil(Nombre, Etiqueta))
        try:
            Menu.tk_popup(Evento.x_root, Evento.y_root)
        finally:
            Menu.grab_release()
        return "break"

    @staticmethod
    def _Recortar(Texto, Limite):
        return Texto if len(Texto) <= Limite else Texto[:Limite - 1].rstrip() + "…"

    def _Usar(self, Nombre):
        if not CambiarPerfil(Nombre):
            return
        if self.AlCambiar:
            try:
                self.AlCambiar()
            except Exception:
                logging.exception("Falló al avisar del cambio de modo de IAs")
        self.dibujar()

    def _Editar(self):
        Abrir = self.AbrirConfig
        self.Cerrar()
        if Abrir:
            Abrir()

    def _NuevoPerfil(self):
        Texto = PedirTextoDialogo(
            self.Ventana, "Nuevo modo", "Nombre del nuevo modo:", Inicial="")
        if Texto is None:
            return
        Nombre = CrearPerfil(Texto)
        if not Nombre:
            messagebox.showerror("Modo de IAs", "Ese nombre ya existe o no es válido.",
                                 parent=self.Ventana)
            return
        if not CambiarPerfil(Nombre):
            return
        if self.AlCambiar:
            try:
                self.AlCambiar()
            except Exception:
                logging.exception("Falló al avisar del nuevo modo de IAs")
        self.dibujar()
        if self.AbrirConfig:
            self._Editar()

    def _BorrarIAs(self):
        Activo = LeerPerfilActivo()
        Etiqueta = next(
            (P["etiqueta"] for P in PerfilesDisponibles() if P["nombre"] == Activo),
            Activo)
        if not messagebox.askyesno(
            "Borrar IAs",
            f"¿Borrar todas las IAs (APIs y modelos) de «{Etiqueta}»?\n\n"
            "Solo se borran las de este modo. No se tocan los prompts, "
            "los cuadernos ni los otros modos.",
            parent=self.Ventana,
        ):
            return
        if not BorrarIAsPerfil(Activo):
            return
        if self.AlCambiar:
            try:
                self.AlCambiar()
            except Exception:
                logging.exception("Falló al avisar del borrado de IAs")
        self.dibujar()

    def _Renombrar(self, Nombre, Etiqueta):
        Nuevo = PedirTextoDialogo(
            self.Ventana, "Renombrar perfil",
            "Nuevo nombre visible del perfil:", Inicial=Etiqueta)
        if Nuevo is None:
            return
        if not RenombrarPerfil(Nombre, Nuevo):
            messagebox.showerror(
                "Renombrar perfil",
                "El nombre está vacío, es demasiado largo o no se pudo guardar.",
                parent=self.Ventana)
            return
        if LeerPerfilActivo() == Nombre and self.AlCambiar:
            try:
                self.AlCambiar()
            except Exception:
                logging.exception("Falló al avisar del renombrado")
        self.dibujar()

    def _BorrarPerfilActivo(self):
        Activo = LeerPerfilActivo()
        Etiqueta = next(
            (P["etiqueta"] for P in PerfilesDisponibles()
             if P["nombre"] == Activo), Activo)
        self._BorrarPerfil(Activo, Etiqueta)

    def _BorrarPerfil(self, Nombre, Etiqueta):
        if not messagebox.askyesno(
            "Borrar perfil",
            f"¿Borrar el perfil «{Etiqueta}» completo?\n\n"
            "Se borran sus APIs y modelos. No se tocan los prompts, "
            "los cuadernos ni los otros modos.",
            parent=self.Ventana,
        ):
            return
        EraActivo = LeerPerfilActivo() == Nombre
        if not BorrarPerfil(Nombre):
            messagebox.showerror("Borrar perfil", "No se pudo borrar este perfil.",
                                 parent=self.Ventana)
            return
        if EraActivo and self.AlCambiar:
            try:
                self.AlCambiar()
            except Exception:
                logging.exception("Falló al avisar del borrado del perfil")
        self.dibujar()

    def Cerrar(self):
        try:
            self.Ventana.destroy()
        except tk.TclError:
            pass

    def _Centrar(self):
        self.Ventana.update_idletasks()
        Ancho = max(self.Ventana.winfo_reqwidth(), 700)
        Alto = max(self.Ventana.winfo_reqheight(), 600)
        X = (self.Ventana.winfo_screenwidth() - Ancho) // 2
        Y = (self.Ventana.winfo_screenheight() - Alto) // 3
        self.Ventana.geometry(f"{Ancho}x{Alto}+{max(X, 0)}+{max(Y, 0)}")
