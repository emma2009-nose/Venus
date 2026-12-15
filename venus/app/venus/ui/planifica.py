import datetime
import logging
import threading
import tkinter as tk
import tkinter.font as tkfont

from .. import state
from ..config import NombrePredeterminado
from ..planificacion import (CrearEventosPlan, ErrorPlanificacion,
                             FechaEspanol, SesionPlanificacion, ValidarBloques)
from .kit import BotonCanvas, Enlace, Lienzo, tokens
from .kit.lienzo import _puntos_redondeados, linea, rect_redondeado, texto


class VentanaPlanifica:
    """Chat pequeño que arma el plan del día y crea sus alarmas."""

    Ancho = 560
    Alto = 700

    def __init__(self, Calendario):
        self.Calendario = Calendario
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
        self._Marcador = True
        self.Reloj = datetime.datetime.now
        self.Fecha = datetime.date.today()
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
            Eventos=lambda: self.Calendario.EventosDelDia(self.Fecha),
            Reloj=self.Reloj,
        )
        self._Construir()
        self._AgregarMensajeIA(self.Sesion.SaludoInicial())
        self.Ventana.protocol("WM_DELETE_WINDOW", self.Cerrar)
        self._Centrar()
        self.Ventana.after(120, self._FocoEntrada)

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
        Enlace(C, "Cerrar", self.Ancho - 28 - AnchoCerrar, 30, self.Cerrar,
               Rol="pequeno", Color=Pal["medio"], ColorHover=Pal["oro"],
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
        FilaEntrada = tk.Frame(self._Pie, bg=Pal["fondo"])
        FilaEntrada.pack(fill="x", padx=(28, 28), pady=(1, 16))
        self.Entrada = tk.Entry(
            FilaEntrada, font=self._FuenteCuerpo, bd=0, relief="flat",
            highlightthickness=1, highlightbackground=Pal["bordeFuerte"],
            highlightcolor=Pal["oro"], bg=Pal["superficie"],
            fg=Pal["medio"], insertbackground=Pal["oro"],
            disabledbackground=Pal["superficie"],
            disabledforeground=Pal["medio"])
        self.Entrada.pack(side="left", fill="x", expand=True, ipady=11)
        self._BotonEnviar = tk.Canvas(
            FilaEntrada, width=40, height=40, bg=Pal["fondo"],
            highlightthickness=0, bd=0, cursor="hand2")
        self._BotonEnviar.pack(side="right", padx=(10, 0))
        self._BotonEnviar.bind("<Button-1>", lambda E: self._Enviar())
        self.Entrada.bind("<Return>", lambda E: self._EnviarPorEnter())
        self.Entrada.bind("<KeyPress>", self._AlEscribirEntrada, add="+")
        self.Entrada.bind("<FocusOut>", self._AlSalirEntrada)
        self._PintarEnviar(True)
        self._Marcador = True
        self.Entrada.insert(0, "Escribe tu respuesta…")

        self._MarcoChat = tk.Frame(self.Ventana, bg=Pal["fondo"])
        self._MarcoChat.pack(fill="both", expand=True)
        self.Area = tk.Canvas(
            self._MarcoChat, bg=Pal["fondo"], highlightthickness=0, bd=0)
        self.Area.pack(fill="both", expand=True)
        self.Interior = tk.Frame(self.Area, bg=Pal["fondo"])
        self._VentanaInterior = self.Area.create_window(
            (0, 0), window=self.Interior, anchor="nw", width=self.Ancho)
        self.Interior.bind("<Configure>", self._AlRedimensionarContenido)
        self.Area.bind("<Configure>", self._AlRedimensionarArea)
        for Widget in (self.Area, self.Interior):
            self._VincularRueda(Widget)
        tk.Frame(self.Interior, bg=Pal["fondo"], height=14).pack(
            fill="x")

    def _Centrar(self):
        Ancho, Alto = self.Ancho, self.Alto
        X = max(0, (self.Ventana.winfo_screenwidth() - Ancho) // 2)
        Y = max(0, (self.Ventana.winfo_screenheight() - Alto) // 2)
        self.Ventana.geometry(f"{Ancho}x{Alto}+{X}+{Y}")

    def _AlRedimensionarContenido(self, _Evento=None):
        try:
            self.Area.configure(scrollregion=self.Area.bbox("all"))
        except tk.TclError:
            pass

    def _AlRedimensionarArea(self, Evento):
        try:
            self.Area.itemconfigure(self._VentanaInterior, width=Evento.width)
        except tk.TclError:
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
        self.Entrada.delete(0, tk.END)
        self.Entrada.configure(fg=self.Pal["texto"])
        self._Marcador = False
        self.Entrada.icursor("end")

    def _AlSalirEntrada(self, _Evento=None):
        if self.Entrada.get().strip():
            return
        if self._Aprobado:
            self._PonerMarcador("Plan guardado en tu Calendario.")
        elif not self._Ocupado:
            self._PonerMarcador("Escribe tu respuesta…")

    def _PonerMarcador(self, Texto):
        if self.Entrada is None:
            return
        try:
            Estado = str(self.Entrada.cget("state"))
            if Estado == "disabled":
                self.Entrada.configure(state="normal")
            self.Entrada.delete(0, tk.END)
            self.Entrada.insert(0, Texto)
            self.Entrada.configure(fg=self.Pal["medio"])
            self._Marcador = True
            if Estado == "disabled":
                self.Entrada.configure(state="disabled")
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

    def _EnviarPorEnter(self):
        self._Enviar()

    def _Enviar(self):
        if self._Ocupado or self._Aprobado or self._Guardando:
            return "break"
        if self._Marcador:
            return "break"
        Texto = self.Entrada.get().strip()
        if not Texto:
            return "break"
        self._EnviarTexto(Texto)
        return "break"

    def _EnviarTexto(self, Texto):
        Texto = (Texto or "").strip()
        if not Texto or self._Ocupado or self._Aprobado or self._Guardando:
            return
        self._LimpiarOpciones()
        self._QuitarAcciones()
        self._Propuesta = None
        self._PonerMarcador("Escribe tu respuesta…")
        self._AgregarMensajeUsuario(Texto)
        self._Solicitud += 1
        Solicitud = self._Solicitud
        self._ActivarEntrada(False)
        self._Estado.configure(text="Venus está escribiendo…")

        def Tarea():
            try:
                Datos = self.Sesion.Responder(Texto)
                Resultado = (True, Datos)
            except ErrorPlanificacion as E:
                Resultado = (False, str(E))
            except Exception as E:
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
        C.create_text(13, 12, text="V", fill=Pal["oro"],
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

    def _AgregarMensajeIA(self, Texto):
        Fila = self._NuevaFila()
        self._Avatar(Fila)
        Burbuja = self._Burbuja(Texto, True, Fila)
        Burbuja.pack(side="left")
        self._VincularRueda(Burbuja)
        self._AlFinal()

    def _AgregarMensajeUsuario(self, Texto):
        Fila = self._NuevaFila()
        Burbuja = self._Burbuja(Texto, False, Fila)
        Burbuja.pack(side="right")
        self._VincularRueda(Burbuja)
        self._AlFinal()

    def _AgregarAviso(self, Texto, Color=None):
        Pal = self.Pal
        Fila = tk.Frame(self.Interior, bg=Pal["fondo"])
        Fila.pack(fill="x", padx=(64, 28), pady=(0, 12))
        Etiqueta = tk.Label(
            Fila, text=Texto, anchor="w", justify="left", wraplength=430,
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
        MaxAncho = self.Ancho - 64 - 28
        Pal = self.Pal
        Fuente = self._FuentePequena
        Medidas = []
        for Opcion in Opciones:
            Lineas = self._Envolver(Opcion, Fuente, 430)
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
        self._AgregarMensajeIA(Datos["mensaje"])
        Bloques = Datos.get("bloques") or []
        if Bloques:
            self._Propuesta = Bloques
            Tarjeta = self._TarjetaPropuesta(Bloques)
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

    def _TarjetaPropuesta(self, Bloques):
        Pal = self.Pal
        Ancho = self.Ancho - 64 - 28
        Alto = 58 + len(Bloques) * 36 + 7
        C = tk.Canvas(self.Interior, width=Ancho, height=Alto,
                      bg=Pal["fondo"], highlightthickness=0, bd=0)
        rect_redondeado(C, 1, 1, Ancho - 1, Alto - 1, 14,
                        Pal["superficie"], Pal["borde"], 1)
        C.create_text(18, 11, text="Propuesta para hoy", anchor="nw",
                      fill=Pal["texto"], font=self._FuenteTitulo)
        C.create_text(18, 37, text=self._FechaCorta, anchor="nw",
                      fill=Pal["bajo"], font=self._FuentePequena)
        Alarmas = sum(1 for B in Bloques if B.get("alarma"))
        Cuenta = ("1 bloque" if len(Bloques) == 1
                  else f"{len(Bloques)} bloques")
        if Alarmas:
            Cuenta += " · " + ("1 alarma" if Alarmas == 1
                               else f"{Alarmas} alarmas")
        C.create_text(Ancho - 18, 25, text=Cuenta, anchor="e",
                      fill=Pal["medio"], font=self._FuenteDato)
        linea(C, 18, 58, Ancho - 18, 58, Pal["borde"])
        for Indice, Bloque in enumerate(Bloques):
            FilaY = 58 + Indice * 36
            Centro = FilaY + 18
            if Indice:
                linea(C, 18, FilaY, Ancho - 18, FilaY, Pal["borde"])
            C.create_text(18, Centro, anchor="w",
                          text=f"{Bloque['inicio']}–{Bloque['fin']}",
                          fill=Pal["oro"], font=self._FuenteDato)
            Color = Pal["texto"] if Bloque.get("alarma") else Pal["medio"]
            C.create_text(112, Centro, anchor="w",
                          text=Bloque["actividad"], fill=Color,
                          font=self._FuenteCuerpo)
            C.create_text(Ancho - 18, Centro, anchor="e",
                          text=self._Duracion(Bloque["inicio"],
                                              Bloque["fin"]),
                          fill=Pal["bajo"], font=self._FuenteDato)
        return C

    def _Duracion(self, Inicio, Fin):
        try:
            HoraInicio, MinutoInicio = map(int, Inicio.split(":"))
            HoraFin, MinutoFin = map(int, Fin.split(":"))
            Minutos = (HoraFin * 60 + MinutoFin) - (HoraInicio * 60 + MinutoInicio)
        except (TypeError, ValueError):
            return ""
        Horas, Resto = divmod(max(0, Minutos), 60)
        if Horas and Resto:
            return f"{Horas} h {Resto:02d}"
        if Horas:
            return f"{Horas} h"
        return f"{Resto} min"

    def _CrearAcciones(self):
        Pal = self.Pal
        Ancho = self.Ancho - 64 - 28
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
            Ahora = self.Reloj()
            Bloques = ValidarBloques(
                self._Propuesta, self.Fecha, Ahora,
                self.Calendario.EventosDelDia(self.Fecha))
        except ErrorPlanificacion as E:
            self._Guardando = False
            self._Estado.configure(text="")
            self._AgregarAviso("No se pudo guardar: " + str(E), self.Pal["rojo"])
            return
        Eventos = CrearEventosPlan(Bloques, self.Fecha)
        if not self.Calendario.AgregarEventos(Eventos, self.Fecha):
            self._Guardando = False
            self._Estado.configure(text="")
            self._AgregarAviso(
                "No pude guardar el plan en el Calendario. Inténtalo de nuevo.",
                self.Pal["rojo"])
            return
        self._Guardando = False
        self._Aprobado = True
        self._Propuesta = None
        self._QuitarAcciones()
        self._LimpiarOpciones()
        self._AgregarMensajeUsuario("Me gusta")
        Alarmas = [E for E in Eventos if E.get("alarma")]
        if Alarmas:
            Mensaje = ("Listo. Creé " + ("1 alarma" if len(Alarmas) == 1
                                            else f"{len(Alarmas)} alarmas") +
                       " para hoy:")
        else:
            Mensaje = "Listo. Guardé tu plan en tu Calendario."
        self._AgregarMensajeIA(Mensaje)
        if Alarmas:
            Tarjeta = self._TarjetaAlarmas(Alarmas)
            Tarjeta.pack(padx=(64, 28), pady=(0, 12), anchor="w")
            self._VincularRueda(Tarjeta)
        self._ActivarEntrada(False)
        self._PonerMarcador("Plan guardado en tu Calendario.")
        self.Entrada.configure(state="disabled")
        self._Estado.configure(text="")
        self._AlFinal()

    def _TarjetaAlarmas(self, Alarmas):
        Pal = self.Pal
        Ancho = self.Ancho - 64 - 28
        Alto = 62 + len(Alarmas) * 40 + 47 + 8
        C = tk.Canvas(self.Interior, width=Ancho, height=Alto,
                      bg=Pal["fondo"], highlightthickness=0, bd=0)
        rect_redondeado(C, 1, 1, Ancho - 1, Alto - 1, 14,
                        Pal["superficie"], Pal["borde"], 1)
        self._DibujarCheck(C, 30, 29, Pal)
        C.create_text(52, 15, text="Alarmas creadas", anchor="nw",
                      fill=Pal["texto"], font=self._FuenteTitulo)
        Cantidad = ("1 alarma para hoy" if len(Alarmas) == 1
                    else f"{len(Alarmas)} alarmas para hoy")
        C.create_text(52, 38, text=Cantidad, anchor="nw",
                      fill=Pal["bajo"], font=self._FuentePequena)
        linea(C, 18, 62, Ancho - 18, 62, Pal["borde"])
        for Indice, Evento in enumerate(Alarmas):
            FilaY = 62 + Indice * 40
            Centro = FilaY + 20
            self._DibujarCampana(C, 19, Centro - 8, Pal)
            C.create_text(46, Centro, text=Evento.get("hora", ""),
                          anchor="w", fill=Pal["oro"], font=self._FuenteDato)
            C.create_text(133, Centro, text=Evento.get("titulo", ""),
                          anchor="w", fill=Pal["texto"],
                          font=self._FuenteCuerpo)
            if Indice:
                linea(C, 18, FilaY, Ancho - 18, FilaY, Pal["borde"])
        Pie = 62 + len(Alarmas) * 40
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
        try:
            Widget.bind("<MouseWheel>", self._Rueda, add="+")
            Widget.bind("<Button-4>", self._Rueda, add="+")
            Widget.bind("<Button-5>", self._Rueda, add="+")
            for Hijo in Widget.winfo_children():
                self._VincularRueda(Hijo)
        except (AttributeError, tk.TclError):
            pass

    def _Rueda(self, Evento):
        Numero = getattr(Evento, "num", 0)
        if Numero == 4:
            Unidades = -1
        elif Numero == 5:
            Unidades = 1
        else:
            Unidades = -1 if getattr(Evento, "delta", 0) > 0 else 1
        try:
            self.Area.yview_scroll(Unidades, "units")
        except tk.TclError:
            pass
        return "break"

    def _AlFinal(self):
        try:
            self.Interior.update_idletasks()
            self.Area.configure(scrollregion=self.Area.bbox("all"))
            self.Area.yview_moveto(1.0)
        except tk.TclError:
            pass

    def Cerrar(self):
        self._Cerrado = True
        self._Solicitud += 1
        try:
            self.Ventana.destroy()
        except tk.TclError:
            pass
