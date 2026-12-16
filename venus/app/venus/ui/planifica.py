import datetime
import json
import logging
import sys
import threading
import tkinter as tk
import tkinter.font as tkfont
from pathlib import Path
from tkinter import messagebox

from .. import state
from ..adjuntos_planifica import (CopiarAdjunto, DatosAdjunto,
                                  EsDocumento, EsImagen,
                                  ExtensionesCompatibles, ExtensionesDocumento,
                                  ExtensionesImagen, TextoDocumentos)
from ..config import NombrePredeterminado
from ..planificacion import (CrearEventosPlan, ErrorPlanificacion, FechaCorta,
                             FechaEspanol, FechaMaxima, RangoEspanol,
                             SesionPlanificacion, ValidarPlan)
from ..times import FormatearHora, FormatearRango
from .barra_adjuntos import BarraAdjuntos
from .kit import BotonCanvas, Enlace, Lienzo, tokens
from .kit.lienzo import _puntos_redondeados, linea, rect_redondeado, texto
from .selector_archivos import ElegirArchivos
from .tarjeta_adjunto import TarjetaAdjunto

MaxLineasEntrada = 6
DiasLargos = ("lunes", "martes", "miércoles", "jueves", "viernes",
              "sábado", "domingo")
DiasCortos = ("lun", "mar", "mié", "jue", "vie", "sáb", "dom")
MesesCortos = ("ene", "feb", "mar", "abr", "may", "jun", "jul", "ago",
               "sep", "oct", "nov", "dic")


class _HistorialPlanificacionesBD:
    """Adaptador para reutilizar VentanaHistorial con planificaciones."""

    def __init__(self, BaseDatos):
        self.BaseDatos = BaseDatos

    def ListarConversaciones(self):
        return self.BaseDatos.ListarPlanificaciones()

    def ObtenerConversacion(self, IdConv):
        return self.BaseDatos.ObtenerPlanificacion(IdConv)

    def RenombrarConversacion(self, IdConv, Titulo):
        self.BaseDatos.RenombrarPlanificacion(IdConv, Titulo)

    def EliminarConversacion(self, IdConv):
        self.BaseDatos.EliminarPlanificacion(IdConv)


class VentanaPlanifica:
    """Chat pequeño que arma el plan del día, la semana o el mes."""

    Ancho = 560
    Alto = 700

    def __init__(self, Calendario, CargarId=None):
        self.Calendario = Calendario
        self.BaseDatos = getattr(Calendario, "BaseDatos", None)
        self._CargarId = CargarId
        self.Ventana = tk.Toplevel(Calendario.Ventana)
        self.Ventana.title("Planifica")
        self.Pal = tokens.Paleta()
        self.Ventana.configure(bg=self.Pal["fondo"])
        self.Ventana.resizable(False, False)
        try:
            if Calendario.Ventana.winfo_viewable():
                self.Ventana.transient(Calendario.Ventana)
        except tk.TclError:
            pass
        self._Cerrado = False
        self._Ocupado = False
        self._Guardando = False
        self._Aprobado = False
        self._Solicitud = 0
        self._Propuesta = None
        self._BarraAcciones = None
        self._FilasOpciones = []
        self._Mensajes = []
        self._AdjuntosPendientes = []
        self._IdConversacion = None
        self._Marcador = True
        self._AutoAbajo = True
        self._AnchoChatActual = self.Ancho - 12
        self.Reloj = datetime.datetime.now
        self.Fecha = datetime.date.today()
        self.FechaMax = FechaMaxima(self.Fecha)
        self._FechaTexto = FechaEspanol(self.Fecha)
        self._FechaCorta = self._FechaTexto.rsplit(" de ", 1)[0]

        self._FuenteCuerpo = tkfont.Font(
            root=self.Ventana, font=tokens.Fuente("cuerpo"))
        self._FuentePequena = tkfont.Font(
            root=self.Ventana, font=tokens.Fuente("pequeno"))
        self._FuenteDato = tkfont.Font(
            root=self.Ventana, font=tokens.Fuente("dato"))
        self._FuenteTitulo = tkfont.Font(
            root=self.Ventana, font=tokens.Fuente("titulo"))
        self._FuenteMarca = tkfont.Font(
            root=self.Ventana, font=tokens.Fuente("marca"))
        self._FuenteMarca.configure(size=11)

        Nombre = getattr(state, "NombreUsuario", "") or ""
        if Nombre.strip().lower() == NombrePredeterminado.lower():
            Nombre = ""
        Nombre = Nombre.strip()
        if Nombre:
            Nombre = Nombre[:1].upper() + Nombre[1:]
        self.Sesion = SesionPlanificacion(
            Nombre=Nombre,
            Fecha=self.Fecha,
            Eventos=lambda: list(self.Calendario.Eventos),
            Reloj=self.Reloj,
        )
        self._Construir()
        if CargarId is not None and self.BaseDatos is not None:
            self._CargarPlanificacion(CargarId)
        else:
            self._AgregarMensajeIA(self.Sesion.SaludoInicial())
            self._Opciones(self.Sesion.OpcionesIniciales())
        self.Ventana.protocol("WM_DELETE_WINDOW", self.Cerrar)
        self._Centrar()
        self.Ventana.after(120, self._FocoEntrada)
        self.Ventana.after(180, self._AjustarAltoEntrada)

    # -------------------------------------------------------------- estructura
    def _Construir(self):
        self._Cabecera = Lienzo(
            self.Ventana, width=self.Ancho, height=96, takefocus=0)
        self._Cabecera.pack(side="top", fill="x")
        C = self._Cabecera
        Pal = self.Pal
        texto(C, 28, 18, "Planifica", "tituloGrande", Pal["texto"])
        texto(C, 29, 59, "Hoy · " + self._FechaCorta, "pequeno",
              Pal["medio"])
        AnchoCerrar = tokens.AnchoTexto(C, "Cerrar", "pequeno")
        XCerrar = self.Ancho - 28 - AnchoCerrar
        Enlace(C, "Cerrar", XCerrar, 30, self.Cerrar,
               Rol="pequeno", Color=Pal["medio"], ColorHover=Pal["oro"],
               ColorLinea=Pal["oro"], LineaSiempre=False)
        if self.BaseDatos is not None:
            AnchoHistorial = tokens.AnchoTexto(C, "Historial", "pequeno")
            Enlace(C, "Historial", XCerrar - 18 - AnchoHistorial, 30,
                   self._AbrirHistorial, Rol="pequeno",
                   Color=Pal["medio"], ColorHover=Pal["oro"],
                   ColorLinea=Pal["oro"], LineaSiempre=False)
        linea(C, 28, 94, self.Ancho - 28, 94, Pal["borde"])

        self._Pie = tk.Frame(self.Ventana, bg=Pal["fondo"])
        self._Pie.pack(side="bottom", fill="x")
        tk.Frame(self._Pie, bg=Pal["borde"], height=1).pack(
            fill="x", padx=(28, 28))
        self._Estado = tk.Label(
            self._Pie, text="", anchor="w", bg=Pal["fondo"],
            fg=Pal["medio"], font=self._FuentePequena)
        self._Estado.pack(fill="x", padx=(28, 28), pady=(5, 0))
        self.BarraAdjuntos = BarraAdjuntos(
            self._Pie, AlQuitar=self._QuitarAdjunto)
        self.BarraAdjuntos.pack(fill="x", padx=(28, 28))
        self._FilaEntrada = tk.Frame(self._Pie, bg=Pal["fondo"])
        self._FilaEntrada.pack(fill="x", padx=(28, 28), pady=(1, 16))
        self.Entrada = tk.Text(
            self._FilaEntrada, font=self._FuenteCuerpo, width=1, height=1,
            wrap="word", bd=0, relief="flat", highlightthickness=1,
            highlightbackground=Pal["bordeFuerte"],
            highlightcolor=Pal["oro"], bg=Pal["superficie"],
            fg=Pal["medio"], insertbackground=Pal["oro"],
            padx=7, pady=7)
        self.Entrada.pack(side="left", fill="x", expand=True)
        self._BotonEnviar = tk.Canvas(
            self._FilaEntrada, width=40, height=40, bg=Pal["fondo"],
            highlightthickness=0, bd=0, cursor="hand2")
        self._BotonEnviar.pack(side="right", padx=(10, 0))
        self._BotonEnviar.bind("<Button-1>", lambda E: self._Enviar())
        self._BotonAdjuntar = tk.Canvas(
            self._FilaEntrada, width=36, height=40, bg=Pal["fondo"],
            highlightthickness=0, bd=0, cursor="hand2")
        self._BotonAdjuntar.pack(side="right", padx=(6, 0))
        self._BotonAdjuntar.bind("<Button-1>", lambda E: self._ElegirAdjuntos())
        self._BotonAdjuntar.bind("<Enter>", self._EntrarAdjuntar)
        self._BotonAdjuntar.bind("<Leave>", self._SalirAdjuntar)
        self._PintarAdjuntar(False)
        self.Entrada.bind("<Return>", self._EnviarPorEnter)
        self.Entrada.bind("<Shift-Return>", self._SaltoDeLinea)
        self.Entrada.bind("<KeyPress>", self._AlEscribirEntrada, add="+")
        self.Entrada.bind("<KeyRelease>", self._AlSoltarTecla, add="+")
        self.Entrada.bind("<FocusOut>", self._AlSalirEntrada)
        self._PintarEnviar(True)
        self._Marcador = True
        self._PonerMarcador("Escribe tu respuesta…")

        self._MarcoChat = tk.Frame(self.Ventana, bg=Pal["fondo"])
        self._MarcoChat.pack(fill="both", expand=True)
        self._BarraChat = tk.Scrollbar(
            self._MarcoChat, orient="vertical", command=self._MoverBarra,
            width=8, bd=0, relief="flat", highlightthickness=0,
            troughcolor=Pal["fondo"], bg=Pal["bordeFuerte"],
            activebackground=Pal["oro"], takefocus=0)
        self._BarraChat.pack(side="right", fill="y")
        self.Area = tk.Canvas(
            self._MarcoChat, bg=Pal["fondo"], highlightthickness=0, bd=0)
        self.Area.pack(side="left", fill="both", expand=True)
        self.Area.configure(yscrollcommand=self._BarraChat.set)
        self.Interior = tk.Frame(self.Area, bg=Pal["fondo"])
        self._VentanaInterior = self.Area.create_window(
            (0, 0), window=self.Interior, anchor="nw", width=self.Ancho)
        self.Interior.bind("<Configure>", self._AlRedimensionarContenido)
        self.Area.bind("<Configure>", self._AlRedimensionarArea)
        self._VincularRueda(self.Area)
        tk.Frame(self.Interior, bg=Pal["fondo"], height=14).pack(
            fill="x")

    def _Centrar(self):
        Ancho, Alto = self.Ancho, self.Alto
        X = max(0, (self.Ventana.winfo_screenwidth() - Ancho) // 2)
        Y = max(0, (self.Ventana.winfo_screenheight() - Alto) // 2)
        self.Ventana.geometry(f"{Ancho}x{Alto}+{X}+{Y}")

    # --------------------------------------------------------------- scroll
    def _AlRedimensionarContenido(self, _Evento=None):
        self._ActualizarScrollRegion()

    def _AlRedimensionarArea(self, Evento):
        try:
            self._AnchoChatActual = Evento.width
            self.Area.itemconfigure(self._VentanaInterior, width=Evento.width)
        except tk.TclError:
            pass
        self._ActualizarScrollRegion()
        if self._AutoAbajo:
            try:
                self.Ventana.after_idle(self._IrAlFondo)
            except (RuntimeError, tk.TclError):
                pass

    def _ActualizarScrollRegion(self):
        try:
            self.Interior.update_idletasks()
            BBox = self.Area.bbox("all")
            if not BBox:
                return
            Ancho = max(self._AnchoChatActual, BBox[2], 1)
            Alto = max(BBox[3], self.Area.winfo_height(), 1)
            self.Area.configure(scrollregion=(0, 0, Ancho, Alto))
        except tk.TclError:
            pass

    def _MoverBarra(self, *Argumentos):
        try:
            self.Area.yview(*Argumentos)
            self._AutoAbajo = self.Area.yview()[1] >= 0.999
        except tk.TclError:
            pass

    def _Rueda(self, Evento):
        Numero = getattr(Evento, "num", 0)
        if Numero == 4:
            Arriba = True
        elif Numero == 5:
            Arriba = False
        else:
            Arriba = getattr(Evento, "delta", 0) > 0
        try:
            BBox = self.Area.bbox("all")
            if not BBox:
                return "break"
            AltoVisible = self.Area.winfo_height()
            AltoContenido = BBox[3]
            if AltoContenido <= AltoVisible:
                self.Area.yview_moveto(0)
                self._AutoAbajo = True
                return "break"
            Paso = max(24, int(self._FuenteCuerpo.metrics("linespace") * 3))
            Maximo = AltoContenido - AltoVisible
            Tope = max(0, min(Maximo, self.Area.canvasy(0)
                              + (-Paso if Arriba else Paso)))
            self.Area.yview_moveto(Tope / max(1, AltoContenido))
            self._AutoAbajo = Tope >= Maximo - 1
        except tk.TclError:
            pass
        return "break"

    def _IrAlFondo(self):
        if self._Cerrado:
            return
        try:
            self.Area.yview_moveto(1.0)
            self._AutoAbajo = True
        except tk.TclError:
            pass

    def _AlFinal(self):
        try:
            self.Interior.update_idletasks()
            self._ActualizarScrollRegion()
            self._AutoAbajo = True
            self._IrAlFondo()
        except (RuntimeError, tk.TclError):
            pass

    # --------------------------------------------------------------- entrada
    def _FocoEntrada(self):
        if not self._Cerrado and not self._Aprobado:
            try:
                self.Entrada.focus_set()
            except tk.TclError:
                pass

    def _AlEscribirEntrada(self, Evento=None):
        if not self._Marcador:
            return
        Caracter = getattr(Evento, "char", "") or ""
        Tecla = getattr(Evento, "keysym", "") or ""
        if not Caracter and Tecla not in ("BackSpace", "Delete"):
            return
        self.Entrada.delete("1.0", tk.END)
        self.Entrada.configure(fg=self.Pal["texto"])
        self._Marcador = False
        self.Entrada.mark_set(tk.INSERT, "end-1c")
        self.Entrada.see(tk.END)

    def _AlSoltarTecla(self, _Evento=None):
        self._AjustarAltoEntrada()

    def _AlSalirEntrada(self, _Evento=None):
        if self._Marcador:
            return
        if self.Entrada.get("1.0", "end-1c").strip():
            return
        if self._Aprobado:
            self._PonerMarcador("Plan guardado en tu Calendario.")
        elif not self._Ocupado:
            self._PonerMarcador("Escribe tu respuesta…")

    # ------------------------------------------------------------ adjuntos
    def _PintarAdjuntar(self, Activo=False):
        C = getattr(self, "_BotonAdjuntar", None)
        if C is None:
            return
        Pal = self.Pal
        if self._Ocupado or self._Aprobado or self._Guardando:
            Color = Pal["borde"]
            Icono = Pal["bajo"]
        else:
            Color = Pal["oro"] if Activo else Pal["bordeFuerte"]
            Icono = Pal["oro"] if Activo else Pal["medio"]
        try:
            C.delete("all")
            C.create_oval(4, 4, 35, 35, fill="", outline=Color, width=1)
            C.create_line(13, 19.5, 26, 19.5, fill=Icono, width=1.6)
            C.create_line(19.5, 13, 19.5, 26, fill=Icono, width=1.6)
        except tk.TclError:
            pass

    def _EntrarAdjuntar(self, _Evento=None):
        self._PintarAdjuntar(True)

    def _SalirAdjuntar(self, _Evento=None):
        self._PintarAdjuntar(False)

    def _ElegirAdjuntos(self):
        if self._Ocupado or self._Aprobado or self._Guardando:
            return
        PatronesDocumento = " ".join(
            "*" + Sufijo for Sufijo in sorted(ExtensionesDocumento))
        PatronesImagen = " ".join(
            "*" + Sufijo for Sufijo in ExtensionesImagen)
        Filtros = [
            ("Todos compatibles", " ".join(
                "*" + Sufijo for Sufijo in ExtensionesCompatibles)),
            ("Imágenes", PatronesImagen),
            ("Documentos", PatronesDocumento),
        ]
        try:
            Rutas = ElegirArchivos(
                self.Ventana, "Adjuntar a Planifica", Filtros)
        except Exception:
            logging.exception("No se pudo abrir el selector de adjuntos")
            return
        if Rutas:
            self._AdjuntarRutas(Rutas)
        self._FocoEntrada()

    def _AdjuntarRutas(self, Rutas):
        Rechazados = []
        Errores = []
        for Ruta in Rutas or []:
            Origen = Path(Ruta)
            if not Origen.is_file() or not (
                    EsDocumento(Origen) or EsImagen(Origen)):
                Rechazados.append(Origen.name or str(Ruta))
                continue
            try:
                Destino = CopiarAdjunto(Origen)
            except Exception as E:
                logging.exception("No se pudo adjuntar %s", Origen)
                Errores.append(f"{Origen.name}: {E}")
                continue
            Dato = DatosAdjunto(Destino, Nombre=Origen.name)
            self._AdjuntosPendientes.append(Dato)
            self.BarraAdjuntos.Agregar(
                Dato["n"], Dato["r"], Dato["t"], Dato["s"])
        if Rechazados:
            messagebox.showwarning(
                "Adjuntos",
                "Formato no compatible: " + ", ".join(Rechazados) +
                ".\nSe admiten imágenes, PDF, TXT, MD, CSV, JSON, HTML, "
                "DOCX, XLSX, PPTX, ODT, EPUB y MM.",
                parent=self.Ventana)
        if Errores:
            messagebox.showerror(
                "Adjuntos",
                "No se pudieron adjuntar:\n" + "\n".join(Errores),
                parent=self.Ventana)
        if self._AdjuntosPendientes:
            self._AlFinal()

    def _QuitarAdjunto(self, Indice):
        try:
            self._AdjuntosPendientes.pop(int(Indice))
        except (IndexError, TypeError, ValueError):
            pass
        try:
            self.BarraAdjuntos.Quitar(Indice)
        except tk.TclError:
            pass

    def _LimpiarAdjuntos(self):
        self._AdjuntosPendientes.clear()
        try:
            self.BarraAdjuntos.Limpiar()
        except (AttributeError, tk.TclError):
            pass
        self._PintarAdjuntar(False)

    def _PonerMarcador(self, Texto):
        if self.Entrada is None:
            return
        try:
            Estado = str(self.Entrada.cget("state"))
            if Estado == "disabled":
                self.Entrada.configure(state="normal")
            self.Entrada.delete("1.0", tk.END)
            self.Entrada.insert("1.0", Texto)
            self.Entrada.configure(fg=self.Pal["medio"])
            self._Marcador = True
            self.Entrada.mark_set(tk.INSERT, "end-1c")
            self.Entrada.see("1.0")
            if Estado == "disabled":
                self.Entrada.configure(state="disabled")
        except tk.TclError:
            pass
        self._AjustarAltoEntrada()

    def _AjustarAltoEntrada(self, _Evento=None):
        try:
            if self._Marcador:
                Lineas = 1
            else:
                self.Entrada.update_idletasks()
                if self.Entrada.winfo_width() <= 1:
                    return
                Cuenta = self.Entrada.count("1.0", "end-1c", "displaylines")
                if Cuenta is None:
                    Lineas = 1
                else:
                    Lineas = ((Cuenta[0] if isinstance(Cuenta, tuple)
                               else int(Cuenta)) + 1)
        except (tk.TclError, TypeError, ValueError):
            Lineas = 1
        Lineas = max(1, min(MaxLineasEntrada, Lineas))
        try:
            if int(self.Entrada.cget("height")) != Lineas:
                self.Entrada.configure(height=Lineas)
                if self._AutoAbajo:
                    self.Ventana.after_idle(self._IrAlFondo)
        except tk.TclError:
            pass

    def _PintarEnviar(self, Activo):
        C = self._BotonEnviar
        Pal = self.Pal
        C.delete("all")
        Color = Pal["oro"] if Activo else Pal["borde"]
        Flecha = Pal["oscuro"] if Activo else Pal["bajo"]
        C.create_oval(0, 0, 39, 39, fill=Color, outline="")
        C.create_line(11, 20, 28, 20, fill=Flecha, width=1.5)
        C.create_line(22, 14, 29, 20, 22, 26, fill=Flecha, width=1.5)

    def _ActivarEntrada(self, Activo):
        try:
            self.Entrada.configure(state="normal" if Activo else "disabled")
        except tk.TclError:
            return
        self._PintarEnviar(Activo)
        if Activo:
            if not self._Marcador:
                self.Entrada.configure(fg=self.Pal["texto"])
        else:
            if not self._Marcador:
                self.Entrada.configure(fg=self.Pal["bajo"])
        self._Ocupado = not Activo
        self._PintarAdjuntar(False)

    def _EnviarPorEnter(self, _Evento=None):
        self._Enviar()
        return "break"

    def _SaltoDeLinea(self, _Evento=None):
        if self._Ocupado or self._Aprobado or self._Guardando:
            return "break"
        if self._Marcador:
            return "break"
        self.Entrada.insert(tk.INSERT, "\n")
        self._AjustarAltoEntrada()
        return "break"

    def _Enviar(self):
        if self._Ocupado or self._Aprobado or self._Guardando:
            return "break"
        if self._Marcador:
            Texto = ""
        else:
            Texto = self.Entrada.get("1.0", "end-1c").strip()
        if not Texto and not self._AdjuntosPendientes:
            return "break"
        self._EnviarTexto(Texto)
        return "break"

    def _EnviarTexto(self, Texto, Adjuntos=None):
        Texto = (Texto or "").strip()
        Adjuntos = (list(self._AdjuntosPendientes) if Adjuntos is None
                    else [dict(A) for A in (Adjuntos or [])
                          if isinstance(A, dict)])
        if not Texto and not Adjuntos:
            return
        if self._Ocupado or self._Aprobado or self._Guardando:
            return
        self._LimpiarOpciones()
        self._QuitarAcciones()
        self._Propuesta = None
        self._PonerMarcador("Escribe tu respuesta…")
        self._AgregarMensajeUsuario(Texto, Adjuntos)
        self._LimpiarAdjuntos()
        TextoIA = Texto
        RutasDocumento = [A.get("r") for A in Adjuntos
                          if EsDocumento(A.get("r"))]
        try:
            Contexto = TextoDocumentos(RutasDocumento)
        except Exception:
            logging.exception("No se pudieron leer los documentos adjuntos")
            Contexto = ""
        if Contexto:
            TextoIA = ((TextoIA + "\n\n") if TextoIA else "") + \
                "[ARCHIVOS ADJUNTOS]\n" + Contexto
        if not TextoIA:
            HayImagen = any(EsImagen(A.get("r")) for A in Adjuntos)
            HayDocumento = bool(RutasDocumento)
            if HayImagen and HayDocumento:
                TextoIA = ("Mira los archivos e imágenes adjuntos y "
                           "ayúdame a planificar.")
            elif HayImagen:
                TextoIA = "Mira las imágenes adjuntas y ayúdame a planificar."
            else:
                TextoIA = "Revisa los archivos adjuntos y ayúdame a planificar."
        self._Solicitud += 1
        Solicitud = self._Solicitud
        self._ActivarEntrada(False)
        self._Estado.configure(text="Venus está escribiendo…")

        def Tarea():
            try:
                Datos = self.Sesion.Responder(TextoIA, Adjuntos=Adjuntos)
                Resultado = (True, Datos)
            except ErrorPlanificacion as E:
                Resultado = (False, str(E))
            except Exception:
                logging.exception("Error inesperado en Planifica")
                Resultado = (False, "Ocurrió un error inesperado. Inténtalo de nuevo.")
            if self._Cerrado:
                return
            try:
                self.Ventana.after(
                    0, lambda: self._AlResponder(Solicitud, Resultado))
            except (RuntimeError, tk.TclError):
                pass

        threading.Thread(target=Tarea, daemon=True).start()

    def _AlResponder(self, Solicitud, Resultado):
        if (self._Cerrado or Solicitud != self._Solicitud
                or not self.Ventana.winfo_exists()):
            return
        self._Estado.configure(text="")
        self._ActivarEntrada(True)
        Correcto, Dato = Resultado
        if not Correcto:
            self._AgregarAviso(Dato, self.Pal["rojo"])
            self._FocoEntrada()
            return
        self._MostrarRespuesta(Dato)
        self._GuardarConversacionAutomatica()
        self._FocoEntrada()

    # -------------------------------------------------------------- mensajes
    def _NuevaFila(self):
        Fila = tk.Frame(self.Interior, bg=self.Pal["fondo"])
        Fila.pack(fill="x", padx=(28, 28), pady=(0, 12))
        self._VincularRueda(Fila)
        return Fila

    def _Avatar(self, Fila):
        Pal = self.Pal
        C = tk.Canvas(Fila, width=26, height=26, bg=Pal["fondo"],
                      highlightthickness=0, bd=0)
        C.create_oval(0, 0, 25, 25, fill=Pal["superficie"],
                      outline=Pal["oro"], width=1)
        # El glifo de la V queda descentrado respecto a la caja tipográfica;
        # se compensa para que se vea centrado dentro del círculo.
        C.create_text(11.5, 13.0, text="V", fill=Pal["oro"],
                      font=self._FuenteMarca)
        C.pack(side="left", anchor="n", padx=(0, 8), pady=(2, 0))
        self._VincularRueda(C)
        return C

    def _Burbuja(self, Texto, EsIA, Master):
        Pal = self.Pal
        Fuente = self._FuenteCuerpo
        AnchoMax = 400 if EsIA else 350
        PadX, PadY = 14, 11
        Lineas = self._Envolver(Texto, Fuente, AnchoMax - 2 * PadX)
        AltoLinea = Fuente.metrics("linespace") + 2
        Ancho = min(AnchoMax, max(Fuente.measure(L) for L in Lineas) + 2 * PadX)
        Alto = len(Lineas) * AltoLinea + 2 * PadY
        C = tk.Canvas(Master, width=int(Ancho) + 2,
                      height=int(Alto) + 2, bg=Pal["fondo"],
                      highlightthickness=0, bd=0)
        Fondo = Pal["superficie"] if EsIA else Pal["borde"]
        Borde = Pal["borde"] if EsIA else Pal["bordeFuerte"]
        rect_redondeado(C, 1, 1, Ancho + 1, Alto + 1, 13,
                        Fondo, Borde, 1)
        for Indice, Linea in enumerate(Lineas):
            C.create_text(PadX + 1, PadY + 1 + Indice * AltoLinea,
                          text=Linea, anchor="nw", fill=Pal["texto"],
                          font=Fuente)
        return C

    def _Envolver(self, Texto, Fuente, Ancho):
        Lineas = []
        for Parrafo in str(Texto).splitlines() or [""]:
            Palabras = Parrafo.split()
            if not Palabras:
                Lineas.append("")
                continue
            Actual = ""
            for Palabra in Palabras:
                Prueba = Palabra if not Actual else Actual + " " + Palabra
                if Fuente.measure(Prueba) <= Ancho or not Actual:
                    Actual = Prueba
                else:
                    Lineas.append(Actual)
                    Actual = Palabra
            if Actual:
                Lineas.append(Actual)
        return Lineas or [""]

    def _AgregarMensajeIA(self, Texto, Datos=None, Registrar=True):
        Fila = self._NuevaFila()
        self._Avatar(Fila)
        Burbuja = self._Burbuja(Texto, True, Fila)
        Burbuja.pack(side="left")
        self._VincularRueda(Burbuja)
        if Registrar:
            Entrada = {"rol": "ia", "texto": Texto}
            if Datos and (Datos.get("bloques") or Datos.get("repeticiones")
                          or Datos.get("ocurrencias")):
                Entrada["plan"] = {
                    Clave: Datos.get(Clave)
                    for Clave in ("bloques", "repeticiones", "ocurrencias",
                                  "rango", "ambito", "reemplazar")
                }
            self._Mensajes.append(Entrada)
        self._AlFinal()

    def _AgregarMensajeUsuario(self, Texto, Adjuntos=None, Registrar=True):
        Texto = (Texto or "").strip()
        Adjuntos = [dict(A) for A in (Adjuntos or [])
                    if isinstance(A, dict)]
        if not Texto and not Adjuntos:
            return
        Fila = self._NuevaFila()
        Pal = self.Pal
        Contenedor = tk.Frame(Fila, bg=Pal["fondo"])
        Contenedor.pack(side="right", anchor="e")
        if Texto:
            Burbuja = self._Burbuja(Texto, False, Contenedor)
            Burbuja.pack(anchor="e")
            self._VincularRueda(Burbuja)
        for Dato in Adjuntos:
            Ruta = Dato.get("r") or Dato.get("n") or ""
            Tarjeta = TarjetaAdjunto(
                Contenedor,
                Nombre=Dato.get("n") or Path(str(Ruta)).name,
                Ruta=Ruta,
                Tipo=Dato.get("t") or Path(str(Ruta)).suffix,
                Tamano=Dato.get("s") or 0,
            )
            Tarjeta.pack(anchor="e", pady=(4, 0))
            self._VincularRueda(Tarjeta)
        self._VincularRueda(Contenedor)
        if Registrar:
            Entrada = {"rol": "user", "texto": Texto}
            if Adjuntos:
                Entrada["adjuntos"] = Adjuntos
            self._Mensajes.append(Entrada)
        self._AlFinal()

    def _AgregarAviso(self, Texto, Color=None):
        Pal = self.Pal
        Fila = tk.Frame(self.Interior, bg=Pal["fondo"])
        Fila.pack(fill="x", padx=(64, 28), pady=(0, 12))
        Ancho = max(220, self._AnchoTarjeta() - 24)
        Etiqueta = tk.Label(
            Fila, text=Texto, anchor="w", justify="left", wraplength=Ancho,
            bg=Pal["superficie"], fg=Color or Pal["medio"],
            font=self._FuentePequena, padx=12, pady=8,
            highlightthickness=1, highlightbackground=Pal["borde"])
        Etiqueta.pack(side="left")
        self._VincularRueda(Fila)
        self._AlFinal()

    # -------------------------------------------------------------- opciones
    def _LimpiarOpciones(self):
        for Fila in self._FilasOpciones:
            try:
                Fila.destroy()
            except tk.TclError:
                pass
        self._FilasOpciones = []

    def _Opciones(self, Opciones):
        self._LimpiarOpciones()
        MaxAncho = self._AnchoTarjeta()
        Pal = self.Pal
        Fuente = self._FuentePequena
        Medidas = []
        for Opcion in Opciones:
            Lineas = self._Envolver(Opcion, Fuente, MaxAncho)
            Ancho = min(MaxAncho, int(max(Fuente.measure(L) for L in Lineas) + 28))
            AltoLinea = Fuente.metrics("linespace") + 2
            Alto = len(Lineas) * AltoLinea + 14
            Medidas.append((Opcion, Lineas, Ancho, Alto, AltoLinea))
        Fila = None
        Usado = 0
        for Opcion, Lineas, Ancho, Alto, AltoLinea in Medidas:
            if Fila is None or Usado + Ancho + 8 > MaxAncho:
                Fila = tk.Frame(self.Interior, bg=Pal["fondo"])
                Fila.pack(fill="x", padx=(64, 28), pady=(0, 8))
                self._FilasOpciones.append(Fila)
                self._VincularRueda(Fila)
                Usado = 0
            C = tk.Canvas(Fila, width=Ancho, height=Alto, bg=Pal["fondo"],
                          highlightthickness=0, bd=0, cursor="hand2")
            Fondo = Pal["bordeFuerte"]
            C.create_polygon(
                _puntos_redondeados(0, 0, Ancho - 1, Alto - 1,
                                    min(15, Alto / 2)),
                smooth=True, splinesteps=18, fill=Pal["superficie"],
                outline=Fondo, width=1)
            for Indice, Linea in enumerate(Lineas):
                C.create_text(Ancho / 2, 7 + AltoLinea * Indice + AltoLinea / 2,
                              text=Linea, fill=Pal["oro"], font=Fuente)
            C.pack(side="left", padx=(0, 8))
            C.bind("<Button-1>", lambda E, T=Opcion: self._EnviarTexto(T))
            self._VincularRueda(C)
            Usado += Ancho + 8
        self._AlFinal()

    # -------------------------------------------------------------- propuesta
    def _LimpiarAcciones(self):
        if self._BarraAcciones is not None:
            try:
                self._BarraAcciones.destroy()
            except tk.TclError:
                pass
            self._BarraAcciones = None

    def _QuitarAcciones(self):
        self._LimpiarAcciones()

    def _MostrarRespuesta(self, Datos):
        self._AgregarMensajeIA(Datos["mensaje"], Datos=Datos)
        if (Datos.get("bloques") or Datos.get("repeticiones")
                or Datos.get("ocurrencias")):
            self._Propuesta = Datos
            Tarjeta = self._TarjetaPlan(Datos)
            Tarjeta.pack(padx=(64, 28), pady=(0, 10), anchor="w")
            self._VincularRueda(Tarjeta)
            self._BarraAcciones = self._CrearAcciones()
            self._BarraAcciones.pack(padx=(64, 28), pady=(0, 12),
                                     anchor="w")
            self._VincularRueda(self._BarraAcciones)
        else:
            self._Propuesta = None
            if Datos.get("opciones"):
                self._Opciones(Datos["opciones"])
        self._AlFinal()

    def _AnchoTarjeta(self):
        return max(280, self._AnchoChatActual - 64 - 28)

    def _DiaCorto(self, Fecha):
        return f"{DiasCortos[Fecha.weekday()]} {Fecha.day}"

    def _DiaCortoTexto(self, Texto):
        try:
            return self._DiaCorto(datetime.date.fromisoformat(str(Texto)))
        except ValueError:
            return str(Texto)

    def _RangoCorto(self, Desde, Hasta):
        if Desde == Hasta:
            return f"{Desde.day} {MesesCortos[Desde.month - 1]}"
        if Desde.year == Hasta.year and Desde.month == Hasta.month:
            return (f"{Desde.day}–{Hasta.day} "
                    f"{MesesCortos[Desde.month - 1]}")
        return (f"{Desde.day} {MesesCortos[Desde.month - 1]}–"
                f"{Hasta.day} {MesesCortos[Hasta.month - 1]}")

    def _DiasLegibles(self, Dias):
        Indices = []
        for Dia in Dias:
            try:
                Indices.append(DiasLargos.index(Dia))
            except ValueError:
                continue
        if not Indices:
            return ""
        if Indices == list(range(7)):
            return "todos los días"
        if Indices == list(range(5)):
            return "lunes a viernes"
        Nombres = [DiasCortos[Indice] for Indice in Indices]
        if len(Nombres) == 1:
            return Nombres[0]
        return ", ".join(Nombres[:-1]) + " y " + Nombres[-1]

    def _TituloPlan(self, Datos):
        Rango = Datos.get("rango") or {}
        try:
            Desde = datetime.date.fromisoformat(Rango["desde"])
            Hasta = datetime.date.fromisoformat(Rango["hasta"])
        except (KeyError, ValueError):
            return "Propuesta", ""
        Ambito = Datos.get("ambito")
        if Desde == Hasta:
            if Desde == self.Fecha:
                Titulo = "Propuesta para hoy"
            elif Desde == self.Fecha + datetime.timedelta(days=1):
                Titulo = "Propuesta para mañana"
            else:
                Titulo = ("Propuesta para el "
                          + DiasLargos[Desde.weekday()]
                          + f" {Desde.day}")
            Subtitulo = FechaCorta(Desde)
        else:
            if Ambito == "mes":
                Titulo = "Propuesta para el mes"
            else:
                Titulo = "Propuesta para la semana"
            Subtitulo = RangoEspanol(Desde, Hasta)
        if Datos.get("reemplazar"):
            Titulo += " (reemplazo)"
        return Titulo, Subtitulo

    def _RangoTarjetaCorto(self, Desde, Hasta):
        if Desde.year == Hasta.year:
            return f"{self._RangoCorto(Desde, Hasta)} {Desde.year}"
        return (f"{Desde.day} {MesesCortos[Desde.month - 1]} {Desde.year}–"
                f"{Hasta.day} {MesesCortos[Hasta.month - 1]} {Hasta.year}")

    def _BloquesPlanEnRango(self, Plan):
        Rango = Plan.get("rango") or {}
        try:
            Desde = datetime.date.fromisoformat(Rango["desde"])
            Hasta = datetime.date.fromisoformat(Rango["hasta"])
        except (KeyError, TypeError, ValueError):
            return []
        DesdeTexto, HastaTexto = Desde.isoformat(), Hasta.isoformat()
        return [
            Evento for Evento in (self.Calendario.Eventos or [])
            if Evento.get("origen") == "planifica"
            and DesdeTexto <= str(Evento.get("fecha", "") or "") <= HastaTexto
        ]

    def _TarjetaPlan(self, Datos):
        Pal = self.Pal
        Ancho = self._AnchoTarjeta()
        Bloques = Datos.get("bloques") or []
        Reps = Datos.get("repeticiones") or []
        Ocurrencias = Datos.get("ocurrencias") or []
        Cuenta = ("1 bloque" if len(Ocurrencias) == 1
                  else f"{len(Ocurrencias)} bloques")
        Titulo, Subtitulo = self._TituloPlan(Datos)
        Rango = Datos.get("rango") or {}
        try:
            DesdeRango = datetime.date.fromisoformat(Rango["desde"])
            HastaRango = datetime.date.fromisoformat(Rango["hasta"])
        except (KeyError, ValueError):
            DesdeRango = HastaRango = None
        if (self._FuentePequena.measure(Subtitulo)
                + self._FuenteDato.measure(Cuenta) + 6 > Ancho - 36
                and DesdeRango is not None):
            Subtitulo = self._RangoTarjetaCorto(DesdeRango, HastaRango)
        Fechas = sorted({B.get("fecha") for B in Bloques if B.get("fecha")})
        MostrarFechas = len(Fechas) > 1 or bool(Reps)
        Elementos = []
        if Reps:
            Elementos.append(("seccion", "Rutina semanal", 30))
            for Rep in sorted(Reps, key=lambda R: R.get("inicio", "")):
                Elementos.append(("repeticion", Rep, 48))
        if Bloques:
            if Reps:
                Elementos.append(("seccion", "Fechas puntuales", 30))
            if MostrarFechas:
                for FechaTexto in Fechas:
                    Elementos.append(("fecha", FechaTexto, 24))
                    for Bloque in [B for B in Bloques
                                   if B.get("fecha") == FechaTexto]:
                        Elementos.append(("bloque", Bloque, 36))
            else:
                for Bloque in Bloques:
                    Elementos.append(("bloque", Bloque, 36))
        Alto = 58 + sum(Item[2] for Item in Elementos) + 8
        C = tk.Canvas(self.Interior, width=Ancho, height=Alto,
                      bg=Pal["fondo"], highlightthickness=0, bd=0)
        rect_redondeado(C, 1, 1, Ancho - 1, Alto - 1, 14,
                        Pal["superficie"], Pal["borde"], 1)
        C.create_text(18, 11, text=Titulo, anchor="nw",
                      fill=Pal["texto"], font=self._FuenteTitulo)
        C.create_text(18, 37, text=Subtitulo, anchor="nw",
                      fill=Pal["bajo"], font=self._FuentePequena)
        C.create_text(Ancho - 18, 37, text=Cuenta, anchor="e",
                      fill=Pal["medio"], font=self._FuenteDato)
        linea(C, 18, 58, Ancho - 18, 58, Pal["borde"])
        Y = 58
        for Tipo, Dato, AltoItem in Elementos:
            if Tipo == "seccion":
                C.create_text(18, Y + 8, text=Dato, anchor="nw",
                              fill=Pal["medio"], font=self._FuentePequena)
            elif Tipo == "repeticion":
                self._DibujarRepeticion(C, Dato, Y, Ancho, Pal)
            elif Tipo == "fecha":
                Fecha = datetime.date.fromisoformat(Dato)
                C.create_text(18, Y + 5, text=FechaCorta(Fecha), anchor="nw",
                              fill=Pal["medio"], font=self._FuentePequena)
            elif Tipo == "bloque":
                self._DibujarFilaPlan(C, Dato, Y, Ancho, Pal)
            Y += AltoItem
        return C

    def _DibujarFilaPlan(self, C, Bloque, Y, Ancho, Pal, CentroY=None):
        Centro = Y + (18 if CentroY is None else CentroY)
        try:
            Horario = FormatearRango(Bloque["inicio"], Bloque["fin"])
        except (KeyError, ValueError):
            Horario = "{}–{}".format(Bloque.get("inicio", ""),
                                     Bloque.get("fin", ""))
        C.create_text(18, Centro, anchor="w", text=Horario,
                      fill=Pal["oro"], font=self._FuenteDato)
        Color = Pal["texto"] if Bloque.get("alarma") else Pal["medio"]
        C.create_text(128, Centro, anchor="w",
                      text=Bloque.get("actividad", ""), fill=Color,
                      font=self._FuenteCuerpo)
        C.create_text(Ancho - 18, Centro, anchor="e",
                      text=self._Duracion(Bloque.get("inicio"),
                                          Bloque.get("fin")),
                      fill=Pal["bajo"], font=self._FuenteDato)

    def _DibujarRepeticion(self, C, Rep, Y, Ancho, Pal):
        try:
            Horario = FormatearRango(Rep["inicio"], Rep["fin"])
        except (KeyError, ValueError):
            Horario = "{}–{}".format(Rep.get("inicio", ""),
                                     Rep.get("fin", ""))
        C.create_text(18, Y + 18, anchor="w", text=Horario,
                      fill=Pal["oro"], font=self._FuenteDato)
        Color = Pal["texto"] if Rep.get("alarma") else Pal["medio"]
        C.create_text(128, Y + 18, anchor="w",
                      text=Rep.get("actividad", ""), fill=Color,
                      font=self._FuenteCuerpo)
        C.create_text(Ancho - 18, Y + 18, anchor="e",
                      text=self._Duracion(Rep.get("inicio"), Rep.get("fin")),
                      fill=Pal["bajo"], font=self._FuenteDato)
        Detalle = ""
        try:
            Desde = datetime.date.fromisoformat(Rep["fechas"][0])
            Hasta = datetime.date.fromisoformat(Rep["fechas"][-1])
            Veces = len(Rep.get("fechas", []))
            Dias = self._DiasLegibles(Rep.get("dias", []))
            Detalle = (f"{Dias} · {self._RangoCorto(Desde, Hasta)} · "
                       f"{Veces} " + ("vez" if Veces == 1 else "veces"))
        except (KeyError, IndexError, ValueError):
            pass
        if Detalle:
            C.create_text(18, Y + 32, anchor="w", text=Detalle,
                          fill=Pal["bajo"], font=self._FuentePequena)

    def _Duracion(self, Inicio, Fin):
        try:
            HoraInicio, MinutoInicio = map(int, Inicio.split(":"))
            HoraFin, MinutoFin = map(int, Fin.split(":"))
            Minutos = (HoraFin * 60 + MinutoFin) - (HoraInicio * 60 + MinutoInicio)
        except (TypeError, ValueError, AttributeError):
            return ""
        Horas, Resto = divmod(max(0, Minutos), 60)
        if Horas and Resto:
            return f"{Horas} h {Resto:02d}"
        if Horas:
            return f"{Horas} h"
        return f"{Resto} min"

    def _CrearAcciones(self):
        Pal = self.Pal
        Ancho = self._AnchoTarjeta()
        Barra = Lienzo(self.Interior, width=Ancho, height=40, takefocus=0)
        Mitad = (Ancho - 12) / 2
        Ajustar = BotonCanvas(Barra, "Ajustar", 0, 0, Mitad, 40,
                              self._Ajustar, Variante="secundario")
        MeGusta = BotonCanvas(Barra, "Me gusta", Mitad + 12, 0, Mitad, 40,
                              self._MeGusta, Variante="primario")
        for Boton in (Ajustar, MeGusta):
            Barra.coords(Boton._Texto, Boton.X + Boton.Ancho / 2,
                         Boton.Y + Boton.Alto / 2)
            Barra.itemconfigure(Boton._Texto, anchor="center")
        return Barra

    def _Ajustar(self):
        if self._Aprobado or self._Ocupado:
            return
        self.Entrada.focus_set()

    def _MeGusta(self):
        if (self._Aprobado or self._Ocupado or self._Guardando
                or not self._Propuesta):
            return
        self._Guardando = True
        self._Estado.configure(text="Guardando el plan…")
        try:
            Datos = self._Propuesta
            Reemplazar = bool(Datos.get("reemplazar"))
            # Revalidar la propuesta original. La lista de ocurrencias ya está
            # expandida y no debe pasar otra vez por el tope de la respuesta
            # de la IA.
            Plan = ValidarPlan(
                Datos.get("bloques") or [], Datos.get("repeticiones") or [],
                self.Fecha, self.FechaMax, self.Reloj(),
                list(self.Calendario.Eventos), Reemplazar=Reemplazar)
        except ErrorPlanificacion as E:
            self._Guardando = False
            self._Estado.configure(text="")
            self._AgregarAviso("No se pudo guardar: " + str(E),
                               self.Pal["rojo"])
            return
        Eventos = CrearEventosPlan(Plan.get("ocurrencias") or [])
        if not Eventos:
            self._Guardando = False
            self._Estado.configure(text="")
            self._AgregarAviso("El plan no tiene horarios para guardar.",
                               self.Pal["rojo"])
            return
        try:
            FechaInicio = datetime.date.fromisoformat(
                Plan["rango"]["desde"])
            FechaFin = datetime.date.fromisoformat(
                Plan["rango"]["hasta"])
        except (KeyError, TypeError, ValueError):
            FechaInicio = self.Fecha
            FechaFin = self.Fecha
        Reemplazados = []
        if Reemplazar:
            Reemplazados = self._BloquesPlanEnRango(Plan)
            if Reemplazados and not messagebox.askyesno(
                    "Planifica",
                    "Se reemplazarán "
                    + ("1 bloque" if len(Reemplazados) == 1
                       else f"{len(Reemplazados)} bloques")
                    + " de Planifica del "
                    + RangoEspanol(FechaInicio, FechaFin)
                    + (" por 1 bloque nuevo." if len(Eventos) == 1
                       else f" por {len(Eventos)} bloques nuevos.")
                    + "\nSe conservarán los eventos manuales y los del chat."
                    "\n\n¿Continuar?",
                    parent=self.Ventana):
                self._Guardando = False
                self._Estado.configure(text="")
                return
        if Reemplazar:
            Guardado = self.Calendario.ReemplazarEventosPlan(
                Eventos, FechaInicio, FechaFin, FechaInicio)
        else:
            Guardado = self.Calendario.AgregarEventos(Eventos, FechaInicio)
        if not Guardado:
            self._Guardando = False
            self._Estado.configure(text="")
            self._AgregarAviso(
                "No pude guardar el plan en el Calendario. Inténtalo de nuevo.",
                self.Pal["rojo"])
            return
        self._Guardando = False
        self._Aprobado = False
        self._Propuesta = None
        self._QuitarAcciones()
        self._LimpiarOpciones()
        self._AgregarMensajeUsuario("Me gusta")
        Creados = list(Eventos)
        Fechas = sorted({E.get("fecha", "") for E in Creados})
        Cantidad = ("1 bloque" if len(Creados) == 1
                    else f"{len(Creados)} bloques")
        if len(Fechas) == 1:
            Dia = datetime.date.fromisoformat(Fechas[0])
            Destino = (" para hoy" if Dia == self.Fecha
                       else " para el " + FechaCorta(Dia))
        elif Fechas:
            Destino = f" en {len(Fechas)} días"
        else:
            Destino = ""
        if Reemplazar:
            Mensaje = f"Listo. Reemplacé tu rutina y creé {Cantidad}{Destino}:"
        else:
            Mensaje = f"Listo. Creé {Cantidad}{Destino}:"
        self._AgregarMensajeIA(Mensaje)
        if Creados:
            Tarjeta = self._TarjetaAlarmas(Creados)
            Tarjeta.pack(padx=(64, 28), pady=(0, 12), anchor="w")
            self._VincularRueda(Tarjeta)
        self._ActivarEntrada(True)
        self._PonerMarcador("Escribe tu respuesta…")
        self._Estado.configure(
            text="Plan guardado. Puedes pedir otro o seguir ajustando.")
        self._GuardarConversacionAutomatica()
        self._AlFinal()
        self._FocoEntrada()

    def _TarjetaAlarmas(self, Alarmas):
        Pal = self.Pal
        Ancho = self._AnchoTarjeta()
        Total = len(Alarmas)
        Fechas = sorted({E.get("fecha", "") for E in Alarmas})
        VariosDias = len(Fechas) > 1
        Mostradas = Alarmas[:6]
        Restantes = Total - len(Mostradas)
        AltoFilas = len(Mostradas) * 40 + (20 if Restantes else 0)
        Alto = 62 + AltoFilas + 47 + 8
        C = tk.Canvas(self.Interior, width=Ancho, height=Alto,
                      bg=Pal["fondo"], highlightthickness=0, bd=0)
        rect_redondeado(C, 1, 1, Ancho - 1, Alto - 1, 14,
                        Pal["superficie"], Pal["borde"], 1)
        self._DibujarCheck(C, 30, 29, Pal)
        C.create_text(52, 15, text="Bloques creados", anchor="nw",
                      fill=Pal["texto"], font=self._FuenteTitulo)
        if VariosDias:
            Subtitulo = (f"1 bloque en {len(Fechas)} días"
                         if Total == 1
                         else f"{Total} bloques en {len(Fechas)} días")
        else:
            if Fechas:
                try:
                    Dia = datetime.date.fromisoformat(Fechas[0])
                    NombreDia = ("hoy" if Dia == self.Fecha
                                 else "el " + FechaCorta(Dia))
                except ValueError:
                    NombreDia = "hoy"
            else:
                NombreDia = "hoy"
            Subtitulo = (("1 bloque" if Total == 1 else f"{Total} bloques")
                         + " para " + NombreDia)
        C.create_text(52, 38, text=Subtitulo, anchor="nw",
                      fill=Pal["bajo"], font=self._FuentePequena)
        linea(C, 18, 62, Ancho - 18, 62, Pal["borde"])
        for Indice, Evento in enumerate(Mostradas):
            FilaY = 62 + Indice * 40
            Centro = FilaY + 20
            self._DibujarCheck(C, 20, Centro, Pal)
            Hora = str(Evento.get("hora", "") or "")
            try:
                HoraTexto = FormatearHora(Hora)
            except ValueError:
                HoraTexto = Hora
            if VariosDias:
                HoraTexto = self._DiaCortoTexto(Evento.get("fecha")) + " · " + HoraTexto
                XTexto = 168
            else:
                XTexto = 133
            C.create_text(46, Centro, text=HoraTexto, anchor="w",
                          fill=Pal["oro"], font=self._FuenteDato)
            C.create_text(XTexto, Centro, text=Evento.get("titulo", ""),
                          anchor="w", fill=Pal["texto"],
                          font=self._FuenteCuerpo)
            if Indice:
                linea(C, 18, FilaY, Ancho - 18, FilaY, Pal["borde"])
        Pie = 62 + len(Mostradas) * 40
        if Restantes:
            C.create_text(46, Pie + 10, anchor="w",
                          text=f"… y {Restantes} bloques más",
                          fill=Pal["bajo"], font=self._FuentePequena)
            Pie += 20
        linea(C, 18, Pie, Ancho - 18, Pie, Pal["borde"])
        C.create_text(18, Pie + 24, text="Plan guardado en tu Calendario",
                      anchor="w", fill=Pal["bajo"], font=self._FuentePequena)
        TagAbrir = "alarmas:abrir"
        C.create_text(Ancho - 18, Pie + 24, text="Abrir", anchor="e",
                      fill=Pal["oro"], font=self._FuentePequena,
                      tags=(TagAbrir,))
        C.tag_bind(TagAbrir, "<Button-1>",
                   lambda E: self._AbrirCalendario())
        C.tag_bind(TagAbrir, "<Enter>",
                   lambda E: C.configure(cursor="hand2"))
        C.tag_bind(TagAbrir, "<Leave>",
                   lambda E: C.configure(cursor=""))
        return C

    def _DibujarCheck(self, C, X, Y, Pal):
        C.create_oval(X - 12, Y - 12, X + 12, Y + 12,
                      fill=Pal["verde"], outline="")
        C.create_line(X - 5, Y, X - 1.5, Y + 4, X + 5.5, Y - 4.3,
                      fill=Pal["oscuro"], width=1.5)

    def _DibujarCampana(self, C, X, Y, Pal):
        Color = Pal["oro"]
        C.create_arc(X + 3, Y + 1, X + 13, Y + 11, start=0, extent=180,
                     style="arc", outline=Color, width=1)
        C.create_line(X + 3, Y + 6, X + 2, Y + 11, X + 14, Y + 11,
                      X + 13, Y + 6, fill=Color, width=1)
        C.create_line(X + 8, Y, X + 8, Y + 1, fill=Color, width=1)
        C.create_oval(X + 6.3, Y + 13, X + 9.7, Y + 16.4,
                      fill=Color, outline="")

    # -------------------------------------------------------------- vida
    def _AbrirCalendario(self):
        Ventana = self.Calendario.Ventana
        self.Cerrar()
        try:
            Ventana.lift()
            Ventana.focus_set()
        except tk.TclError:
            pass

    def _VincularRueda(self, Widget):
        Eventos = (("<Button-4>", "<Button-5>") if sys.platform.startswith("linux")
                   else ("<MouseWheel>",))
        try:
            for Secuencia in Eventos:
                Widget.bind(Secuencia, self._Rueda, add="+")
            for Hijo in Widget.winfo_children():
                self._VincularRueda(Hijo)
        except (AttributeError, tk.TclError):
            pass

    # ------------------------------------------------------------- historial
    def _RecortarTitulo(self, Texto):
        Texto = " ".join(str(Texto or "").split())
        if len(Texto) > 64:
            Texto = Texto[:64].rsplit(" ", 1)[0].rstrip(" -:;,.…")
            Texto += "…"
        return Texto[:1].upper() + Texto[1:] if Texto else "Planificación"

    def _TituloConversacion(self):
        for Entrada in self._Mensajes:
            if Entrada.get("rol") != "user":
                continue
            Texto = self._RecortarTitulo(Entrada.get("texto") or "")
            if (Entrada.get("texto") or "").strip():
                return Texto
            Adjuntos = Entrada.get("adjuntos") or []
            if Adjuntos:
                Nombre = str(Adjuntos[0].get("n") or "archivo")
                return self._RecortarTitulo("Planifica con " + Nombre)
        return "Planificación " + self._FechaCorta

    def _TituloLibre(self, Titulo):
        if self.BaseDatos is None:
            return Titulo
        try:
            Existentes = {Fila[1] for Fila in
                          self.BaseDatos.ListarPlanificaciones()}
        except Exception:
            return Titulo
        if Titulo not in Existentes:
            return Titulo
        Numero = 2
        while f"{Titulo} ({Numero})" in Existentes:
            Numero += 1
        return f"{Titulo} ({Numero})"

    def _ContenidoConversacion(self):
        return json.dumps({
            "version": 1,
            "historial": self.Sesion.Historial,
            "mensajes": self._Mensajes,
        }, ensure_ascii=False)

    def _GuardarConversacionAutomatica(self):
        if self.BaseDatos is None:
            return
        if not any(M.get("rol") == "user" for M in self._Mensajes):
            return
        Contenido = self._ContenidoConversacion()
        try:
            if self._IdConversacion is not None and not (
                    self.BaseDatos.ExistePlanificacion(self._IdConversacion)):
                self._IdConversacion = None
            if self._IdConversacion is None:
                Titulo = self._TituloLibre(self._TituloConversacion())
                self._IdConversacion = self.BaseDatos.GuardarPlanificacion(
                    Titulo, Contenido)
            else:
                self.BaseDatos.ActualizarPlanificacion(
                    self._IdConversacion, Contenido)
        except Exception:
            logging.exception("No se pudo guardar la planificación")

    def _AbrirHistorial(self):
        if (self._Ocupado and not self._Aprobado) or self._Guardando:
            messagebox.showinfo(
                "Historial", "Espera a que Venus termine de responder.",
                parent=self.Ventana)
            return
        if self.BaseDatos is None:
            return
        self._GuardarConversacionAutomatica()
        try:
            from .chat import VentanaHistorial
            VentanaHistorial(
                self.Ventana, _HistorialPlanificacionesBD(self.BaseDatos),
                AlAbrir=self._CargarPlanificacion,
                IdActual=self._IdConversacion,
                Titulo="Historial de planificaciones",
                Subtitulo="Planificaciones guardadas en este equipo.",
                TituloRenombrar="Renombrar planificación",
                TextoRenombrar="Nuevo nombre de la planificación:",
                TextoVacio="Todavía no hay planificaciones guardadas.")
        except Exception:
            logging.exception("No se pudo abrir el historial de planificaciones")

    def _CargarPlanificacion(self, IdConv):
        if (self._Ocupado and not self._Aprobado) or self._Guardando:
            messagebox.showinfo(
                "Historial", "Espera a que Venus termine de responder.",
                parent=self.Ventana)
            return
        if self.BaseDatos is None:
            return
        Contenido = self.BaseDatos.ObtenerPlanificacion(IdConv)
        if not Contenido:
            messagebox.showerror(
                "Historial", "No se encontró esa planificación.",
                parent=self.Ventana)
            return
        try:
            Datos = json.loads(Contenido)
            if not isinstance(Datos, dict):
                raise ValueError("formato")
            Mensajes = Datos.get("mensajes") or []
            Historial = Datos.get("historial") or []
            if not isinstance(Mensajes, list) or not isinstance(Historial, list):
                raise ValueError("listas")
        except Exception:
            logging.exception("No se pudo abrir la planificación %s", IdConv)
            messagebox.showerror(
                "Historial", "Esa planificación está dañada y no se pudo abrir.",
                parent=self.Ventana)
            return
        self._Solicitud += 1
        self._LimpiarOpciones()
        self._QuitarAcciones()
        for Hijo in list(self.Interior.winfo_children()):
            try:
                Hijo.destroy()
            except tk.TclError:
                pass
        tk.Frame(self.Interior, bg=self.Pal["fondo"], height=14).pack(fill="x")
        self._Mensajes = [dict(M) for M in Mensajes if isinstance(M, dict)]
        self._Propuesta = None
        self._Aprobado = False
        self._Guardando = False
        self._Estado.configure(text="")
        self._LimpiarAdjuntos()
        self.Sesion.Historial = [dict(M) for M in Historial
                                 if isinstance(M, dict)]
        self._IdConversacion = IdConv
        self._ActivarEntrada(True)
        self._PonerMarcador("Escribe tu respuesta…")
        for Entrada in self._Mensajes:
            Rol = Entrada.get("rol")
            if Rol == "user":
                self._AgregarMensajeUsuario(
                    Entrada.get("texto") or "",
                    Entrada.get("adjuntos") or [], Registrar=False)
            elif Rol == "ia":
                DatosPlan = Entrada.get("plan")
                self._AgregarMensajeIA(
                    Entrada.get("texto") or "", Datos=DatosPlan,
                    Registrar=False)
                if DatosPlan and (DatosPlan.get("bloques")
                                  or DatosPlan.get("repeticiones")
                                  or DatosPlan.get("ocurrencias")):
                    Tarjeta = self._TarjetaPlan(DatosPlan)
                    Tarjeta.pack(padx=(64, 28), pady=(0, 10), anchor="w")
                    self._VincularRueda(Tarjeta)
        self._AlFinal()
        self._FocoEntrada()

    def Cerrar(self):
        if not self._Cerrado:
            self._GuardarConversacionAutomatica()
        self._Cerrado = True
        self._Solicitud += 1
        try:
            self.Ventana.destroy()
        except tk.TclError:
            pass
