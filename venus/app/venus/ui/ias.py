import logging
import tkinter as tk
from tkinter import messagebox

from ia.codigo.proveedores import (
    CarpetaIA, CrearEstructura, GuardarCuaderno, GuardarPrompts, Ids,
    LeerCuaderno, LeerPrompts, Roles,
)
from ..system import AbrirConSistema
from .acciones import instalar_texto
from .kit import BotonCanvas, Enlace, Lienzo, tokens
from .kit.lienzo import linea, rect_redondeado, texto

Ayuda = ("Los prompts propios se envían como mensajes de sistema, en orden. "
         "Una copia idéntica de un prompt de fábrica se omite; los personalizados "
         "quedan como overrides heredados. El cuaderno es memoria compartida: "
         "esta IA escribe en el suyo y lee los de las otras 3.")


class VentanaIAs:
    def __init__(self, VentanaPadre, IdInicial=1):
        self.VentanaPadre = VentanaPadre
        self.IdActual = IdInicial
        self._Cargando = False
        self._Tabs = {}
        self._TareaEstado = None
        self._GrabAnterior = None
        try:
            self._GrabAnterior = VentanaPadre.grab_current()
        except tk.TclError:
            pass
        self.Ventana = tk.Toplevel(VentanaPadre)
        self.Ventana.title("Prompts y cuadernos")
        self.Ventana.configure(bg=tokens.Paleta()["fondo"])
        self.Ventana.minsize(960, 720)
        try:
            self.Ventana.transient(VentanaPadre)
        except tk.TclError:
            pass
        self.Lienzo = Lienzo(self.Ventana, width=960, height=720)
        self.Lienzo.pack(fill=tk.BOTH, expand=True)
        self._Construir()
        self._CargarRol(IdInicial)
        self.Ventana.protocol("WM_DELETE_WINDOW", self._Cerrar)
        self._Centrar()
        # Si la ventana padre era modal (p. ej. la configuración de IAs), este
        # grab se transfiere aquí. Sin esto la ventana se abre pero no recibe
        # clics: todos siguen yendo a la ventana padre.
        try:
            self.Ventana.grab_set()
        except tk.TclError:
            pass

    def _Construir(self):
        C = self.Lienzo
        Pal = tokens.Paleta()
        texto(C, 28, 22, "Prompts y cuadernos", "tituloGrande", Pal["texto"])
        AnchoCerrar = tokens.AnchoTexto(C, "Cerrar", "pequeno")
        Enlace(C, "Cerrar", 932 - AnchoCerrar, 28, self._Cerrar,
               Rol="pequeno", Color=Pal["medio"], ColorHover=Pal["oro"],
               ColorLinea=Pal["oro"], LineaSiempre=False)
        texto(C, 28, 64, Ayuda, "pequeno", Pal["medio"], Ancho=880)
        linea(C, 28, 100, 932, 100, Pal["borde"])

        for Indice, IdIA in enumerate(Ids[:4]):
            Rol = Roles[IdIA]
            X = 28 + Indice * 226
            Rect = rect_redondeado(
                C, X, 112, X + 210, 152, 7, Pal["superficie"], Pal["borde"], 1,
                Tags=(f"tab:{IdIA}",))
            Texto = C.create_text(
                X + 105, 132, text=f'[{Rol["clave"]}] {Rol["nombre"]}',
                fill=Pal["medio"], font=tokens.Fuente("cuerpoFuerte"),
                tags=(f"tab:{IdIA}",))
            self._Tabs[IdIA] = (Rect, Texto)
            C.tag_bind(f"tab:{IdIA}", "<Button-1>",
                       lambda E, I=IdIA: self._CambiarRol(I))

        self._Textos = {}
        self._TextosIds = {}
        Bloques = (
            ("prompt1", "Prompt 1", 170, 190, 80),
            ("prompt2", "Prompt 2", 286, 306, 80),
            ("cuaderno", "Cuaderno (la app también escribe aquí)", 402, 422, 188),
        )
        for Clave, Titulo, YLabel, YTexto, Alto in Bloques:
            texto(C, 28, YLabel, Titulo, "pequeno", Pal["texto"])
            rect_redondeado(C, 28, YTexto, 932, YTexto + Alto, 6,
                            Pal["superficie"], Pal["borde"], 1)
            T = tk.Text(
                C, font=tokens.Fuente("dato"), wrap="word", undo=True,
                bd=0, highlightthickness=0, bg=Pal["superficie"],
                fg=Pal["texto"], insertbackground=Pal["oro"],
                padx=8, pady=6,
            )
            self._Textos[Clave] = T
            self._TextosIds[Clave] = C.create_window(
                32, YTexto + 4, window=T, anchor="nw",
                width=892, height=Alto - 8)
            T.bind("<MouseWheel>", lambda E, W=T: self._Rueda(E, W))
            T.bind("<Button-4>", lambda E, W=T: self._Rueda(E, W))
            T.bind("<Button-5>", lambda E, W=T: self._Rueda(E, W))
            instalar_texto(T, Editable=True)

        Pie = 650
        BotonCanvas(C, "Guardar", 28, Pie, 140, 40, self._GuardarRol,
                    Variante="primario")
        BotonCanvas(C, "Recargar", 182, Pie, 140, 40, self._RecargarRol,
                    Variante="secundario")
        Enlace(C, "Abrir carpeta", 344, Pie + 14, self._AbrirCarpeta,
               Rol="pequeno", Color=Pal["medio"], ColorHover=Pal["oro"],
               ColorLinea=Pal["oro"], LineaSiempre=False)
        Enlace(C, "Archivar prompts", 780, Pie + 14, self._ArchivarPrompts,
               Rol="pequeno", Color=Pal["medio"], ColorHover=Pal["oro"],
               ColorLinea=Pal["oro"], LineaSiempre=False)
        self._EstadoId = texto(C, 500, Pie + 14, "", "dato", Pal["verde"])

    @staticmethod
    def _Rueda(Evento, Widget):
        Arriba = getattr(Evento, "num", None) == 4 or getattr(Evento, "delta", 0) > 0
        Widget.yview_scroll(-2 if Arriba else 2, "units")
        return "break"

    def _Texto(self, Clave):
        return self._Textos[Clave].get("1.0", "end-1c")

    def _PonerTexto(self, Clave, Valor):
        T = self._Textos[Clave]
        T.delete("1.0", tk.END)
        T.insert("1.0", Valor or "")
        T.edit_modified(False)

    def _CargarRol(self, IdIA):
        self._Cargando = True
        try:
            Prompts = LeerPrompts(IdIA)
            self._PonerTexto("prompt1", Prompts[0] if len(Prompts) > 0 else "")
            self._PonerTexto("prompt2", Prompts[1] if len(Prompts) > 1 else "")
            self._PonerTexto("cuaderno", LeerCuaderno(IdIA))
            self.IdActual = IdIA
            Pal = tokens.Paleta()
            for Ident, (Rect, Texto) in self._Tabs.items():
                Activo = Ident == IdIA
                self.Lienzo.itemconfigure(
                    Rect, fill=Pal["oro"] if Activo else Pal["superficie"],
                    outline=Pal["oro"] if Activo else Pal["borde"])
                self.Lienzo.itemconfigure(
                    Texto, fill=Pal["oscuro"] if Activo else Pal["medio"])
            try:
                from ia.codigo.migracion_prompts import ClasificarPromptsIA
                Etiquetas = []
                for Info in ClasificarPromptsIA(IdIA):
                    Nombre = ("fábrica (omitida)"
                              if Info["estado"] == "oficial"
                              else "override heredado"
                              if Info["estado"] == "personalizado"
                              else "vacío")
                    Etiquetas.append(f"P{Info['numero']}: {Nombre}")
                self.Lienzo.itemconfigure(
                    self._EstadoId, text=" · ".join(Etiquetas))
            except Exception:
                self.Lienzo.itemconfigure(self._EstadoId, text="")
        finally:
            self._Cargando = False

    def _GuardarRol(self, Silencioso=False):
        if self._Cargando:
            return False
        IdIA = self.IdActual
        try:
            GuardarPrompts(IdIA, self._Texto("prompt1"), self._Texto("prompt2"))
            if not Silencioso or self._Textos["cuaderno"].edit_modified():
                GuardarCuaderno(IdIA, self._Texto("cuaderno"))
                self._Textos["cuaderno"].edit_modified(False)
        except OSError as E:
            logging.exception("No se pudieron guardar prompts/cuaderno")
            messagebox.showerror("IAs", f"No se pudo guardar:\n\n{E}",
                                 parent=self.Ventana)
            return False
        self.Lienzo.itemconfigure(self._EstadoId, text="Guardado.")
        if not Silencioso:
            self._CancelarAvisoEstado()
            self._TareaEstado = self.Ventana.after(1500, self._LimpiarEstado)
        return True

    def _LimpiarEstado(self):
        self._TareaEstado = None
        try:
            self.Lienzo.itemconfigure(self._EstadoId, text="")
        except tk.TclError:
            pass

    def _CancelarAvisoEstado(self):
        if getattr(self, "_TareaEstado", None) is not None:
            try:
                self.Ventana.after_cancel(self._TareaEstado)
            except tk.TclError:
                pass
            self._TareaEstado = None

    def _RecargarRol(self):
        if self._GuardarRol(Silencioso=True):
            self._CargarRol(self.IdActual)
            self.Lienzo.itemconfigure(self._EstadoId, text="Recargado.")

    def _CambiarRol(self, IdIA):
        if IdIA == self.IdActual:
            return
        if not self._GuardarRol(Silencioso=True):
            return
        self._CargarRol(IdIA)

    def _ArchivarPrompts(self):
        from ia.codigo import migracion_prompts
        try:
            Informe = migracion_prompts.ArchivarPromptsLegados()
        except Exception as E:
            logging.exception("No se pudieron archivar los prompts por IA")
            messagebox.showerror("Prompts", f"No se pudo archivar:\n\n{E}",
                                 parent=self.Ventana)
            return
        Personalizados = sum(
            1 for E in Informe["entradas"]
            if E["estado"] == "personalizado" and E.get("archivo"))
        Copias = sum(
            1 for E in Informe["entradas"]
            if E["estado"] == "oficial" and E.get("archivo"))
        messagebox.showinfo(
            "Prompts",
            "Copia de migración creada. No se borró ningún original.\n\n"
            "Los prompts personalizados siguen activos como overrides heredados; "
            "los agentes ignoran las copias oficiales.\n\n"
            f"Copias oficiales archivadas: {Copias}\n"
            f"Prompts personalizados archivados: {Personalizados}\n\n"
            f"Carpeta:\n{Informe['destino']}",
            parent=self.Ventana)

    def _AbrirCarpeta(self):
        try:
            CrearEstructura(self.IdActual)
            AbrirConSistema(CarpetaIA(self.IdActual))
        except Exception as E:
            logging.exception("No se pudo abrir la carpeta de la IA")
            messagebox.showerror("IAs", f"No se pudo abrir la carpeta:\n\n{E}",
                                 parent=self.Ventana)

    def Mostrar(self, IdIA=None):
        if IdIA is not None and IdIA != self.IdActual:
            self._CambiarRol(IdIA)
        self.Ventana.lift()
        self.Ventana.focus_set()

    def _Cerrar(self):
        # Si no se puede guardar, la ventana sigue abierta para no perder lo
        # que el usuario acaba de escribir.
        if not self._GuardarRol(Silencioso=True):
            return
        self._CancelarAvisoEstado()
        try:
            self.Ventana.grab_release()
        except tk.TclError:
            pass
        self.Ventana.destroy()
        Anterior = self._GrabAnterior
        self._GrabAnterior = None
        if Anterior is not None:
            try:
                if Anterior.winfo_exists():
                    Anterior.grab_set()
            except tk.TclError:
                pass

    def _Centrar(self):
        self.Ventana.update_idletasks()
        Ancho = max(self.Ventana.winfo_reqwidth(), 960)
        Alto = max(self.Ventana.winfo_reqheight(), 720)
        X = (self.Ventana.winfo_screenwidth() - Ancho) // 2
        Y = (self.Ventana.winfo_screenheight() - Alto) // 3
        self.Ventana.geometry(f"{Ancho}x{Alto}+{max(X, 0)}+{max(Y, 0)}")
