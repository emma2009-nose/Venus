import json
import logging
import queue
import re
import threading
import tkinter as tk
import unicodedata
import zipfile
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox

from ia.codigo import control as Controlador
from ia.codigo import limites
from ia.codigo.flujo import Modos, ErrorConfiguracion, Orquestador
from ia.codigo.proveedores import (CargarTodas, Completa, EtiquetaPerfilActivo,
                                      TextoFaltantes)
from ia.codigo.prompt_especial import (
    ExisteEspecial, TextoEspecial, TextoRazonamiento2)
from ia.codigo.clasificador import EsTecnico
from .. import instrucciones
from ..calendario_acciones import (AplicarAcciones, ErrorCalendario,
                                   PrevisualizarAcciones, SepararAcciones)
from ..calendario_contexto import (ContextoCalendario as ConstruirContextoCalendario,
                                    ReglasCalendario as ConstruirReglasCalendario)
from ..config import (
    Apagado, BurbujaSistemaFondo, BurbujaUsuarioFondo, BurbujaVenusFondo,
    ColorTexto, ColorUsuario, ColorVenus,
    Fondo, FuenteLectura, FuenteMono, GuardarManualesAuto, MensajeSinInternet, Oscuro,
    Panel, PipelineVenus, Rosa, RutaManuales, TamanoFuente,
)
from ..rag import (Extensiones as ExtensionesManual, ExtraerZipManuales,
                   TextoManuales)
from ..system import HayInternet
from ..text import (
    LimpiarDecorado, SegmentosFormato,
    EtiquetaUsuario, LimpiarEtiquetas, NombreCortoManual, ParsearHistorial,
)
from ..voz import MENSAJE_SIN_VOZ, Voz
from .acciones import (ArrastreSeleccionCanvas, MenuContexto,
                       aceptar_archivos_en_ventana, instalar_arrastre_origen,
                       instalar_destino)
from .barra_adjuntos import BarraAdjuntos
from .barra_cadena import BarraCadena
from .barra_cola import BarraCola
from .tarjeta_adjunto import TarjetaAdjunto
from .consola_cabecera import CabeceraConsola, CompositorConsola, PipelineConsola
from .cola import ColaPeticiones
from .guardian_clics import GuardianClics
from .dialogs import PedirTextoDialogo
from .selector_archivos import ElegirArchivos
from .kit import BotonCanvas, DibujarCheck, Enlace, Lienzo, tokens
from .kit.lienzo import linea, rect_redondeado, texto
from .voz_consola import VEL_DEF, VEL_MAX, VEL_MIN, BarraVoz

MaxLineasEntrada = 6

SaludoInicial = re.compile(
    r"^(hola|holi|buenas|buenos d[ií]as|buenas tardes|buenas noches|hey|"
    r"que tal|qué tal|saludos|hi|hello)\b",
    re.IGNORECASE,
)

# Mantener pulsado un mensaje: lo selecciona y, al soltar, abre el menú.
MsPulsacionLarga = 550
PxPulsacionLarga = 10


def _SoloTerminal(Acciones):
    """True si todas las acciones a confirmar son comandos de terminal."""
    Tipos = {str(A.get("tipo", "")).lower()
             for A in (Acciones or []) if isinstance(A, dict)}
    return Tipos == {"terminal"}


_VISION_WEB_FALLÓ = set()

#: Estilo del formateador -> tag de Tk que lo pinta.
_TAGS_FORMATO = {
    "titulo": "formato_titulo",
    "negrita": "formato_negrita",
    "codigo": "formato_codigo",
    "codigo_linea": "formato_codigo",
    "lista": "formato_lista",
}


def _InsertarFormateado(Widget, Texto, Base):
    """Pinta una respuesta con el formato común a web, API y local."""
    for Fragmento, Estilos in SegmentosFormato(Texto):
        if not Fragmento:
            continue
        Tags = (Base,) + tuple(_TAGS_FORMATO.get(E, E) for E in Estilos)
        Widget.insert(tk.END, Fragmento, Tags)


class VentanaMemoriza:
    #: Pie de la consola. En modo web se recomienda la versión Pro: el modo
    #: web usa la interfaz gratuita del sitio y rinde mejor con una cuenta Pro.
    PIE_NORMAL = "Venus es una IA y puede cometer errores."
    PIE_WEB = ("Cuando puedas, te recomendamos pagar la versión Pro de la IA "
               "que estés usando: así aprovechas mucho mejor este modo.")

    def __init__(self, VentanaPadre, BaseDatos):
        self.VentanaPadre = VentanaPadre
        self.BaseDatos = BaseDatos
        self._HistorialIA = []
        self._ColaProgreso = queue.Queue()
        self._TareaProgreso = None
        self.EtiquetaProgreso = None
        self.AbrirPerfiles = None
        self.AbrirAyuda = None
        self.VentanaMemoriza = None
        self.ProfeIngles = False
        self.NivelIngles = 1
        try:
            Modo = self.BaseDatos.LeerAjuste("modo_ia") or "generacion"
            if Modo == "ingles":
                Modo = "profesor"
                self.ProfeIngles = True
            else:
                self.ProfeIngles = (
                    self.BaseDatos.LeerAjuste("modo_profesor_ingles") == "1")
                self.NivelIngles = max(1, min(3, int(
                    self.BaseDatos.LeerAjuste("nivel_ingles") or 1)))
        except Exception:
            Modo = "generacion"
        if Modo not in Modos:
            Modo = "generacion"
        self.Modo = Modo
        if self.Modo == "venus" and self.ProfeIngles:
            self.ProfeIngles = False
            try:
                self.BaseDatos.GuardarAjuste("modo_profesor_ingles", "0")
            except Exception:
                logging.exception("No se pudo desactivar el inglés en Venus")
        self.CampoEntrada = None
        self._PlaceholderActivo = False
        self._Registro = []
        self._AdjuntosRegistro = []
        self.Transcripcion = None
        self.TerminalActiva = False
        self.NivelIA = "medio"
        self.InternetActiva = True
        self.AutorizacionTerminal = True
        self.MostrarRazonamiento = False
        self.RespaldoActivo = False
        self.RespaldoDisponible = False
        self.IAactiva = 4
        self.IAsExtra = []
        self._MenuIA = None
        self._MenuIAClave = None
        self.GenerarProfesor = False
        self._CapturasIniciales = 0
        self._CapturaAutorizada = False
        self._ManualesAuto = {}
        self._IdConversacion = None
        self._InstruccionesChat = ""
        self.CompartirMemoria = False
        self._ChatWeb = False
        self._ChatWebId = None
        self._VentanaChatsWeb = None
        self._Cola = ColaPeticiones()
        # --- Voz y menú contextual de los mensajes ---
        self.Voz = None
        self.VozActiva = True
        self._AvisoVozVisto = False
        self._TareaGuardarVelocidad = None
        self._RangosMensajes = []
        self._TextoMenu = ""
        self._AnclaDerecha = None
        self._ArrastreDerecha = False
        self._PuntoDerecha = (0, 0)
        self._IdPulsacionLarga = None
        self._PuntoPulsacion = (0, 0)
        self._PulsacionLargaHecha = False

    def MostrarVentanaMemoriza(self):
        if self.VentanaMemoriza is not None and self.VentanaMemoriza.winfo_exists():
            from .ventanas import AlFrente
            AlFrente(self.VentanaMemoriza, getattr(self, "CampoEntrada", None))
            return True

        self._HistorialIA = []
        self._RegistroTerminal = []
        self._ColaProgreso = queue.Queue()
        self.EtiquetaProgreso = None
        self.Compositor = None
        self.CabeceraConsola = None
        self.PipelineConsola = None
        self.BarraCadena = None
        self.BarraCola = None
        self.BarraAdjuntos = None
        self.GuardianClics = None
        self._ZonasProtegidasUI = []
        self._ChatWeb = False
        self._ChatWebId = None
        self._VentanaChatsWeb = None
        self._AdjuntosManuales = []
        self._MensajesEnCurso = 0
        self.Transcripcion = None
        self._Registro = []
        self._AdjuntosRegistro = []
        self._IdConversacion = None
        self._InstruccionesChat = ""
        self.CompartirMemoria = False
        self.CampoEntrada = None
        self._PlaceholderActivo = False
        self._ManualesAuto = {}
        try:
            self.ControlEquipo = self.BaseDatos.LeerAjuste("venus_control") == "1"
        except Exception:
            self.ControlEquipo = False
        try:
            Permiso = self.BaseDatos.LeerAjuste("permiso_terminal")
        except Exception:
            Permiso = None
        self.PermisoTerminal = (
            Permiso if Permiso in ("lectura", "escritura", "completo")
            else "escritura")
        self._MenuCanvas = None
        self._PararVenus = threading.Event()
        self._Cancelar = threading.Event()
        self._Solicitud = 0
        self._CapturaAutorizada = False
        self._UltimoAgente = ""
        self._RegistroTerminal = []
        self._TerminalExplicita = False
        self._RangosMensajes = []
        self._TextoMenu = ""
        self._AnclaDerecha = None
        self._ArrastreDerecha = False
        self._PuntoDerecha = (0, 0)
        self._AvisoVozVisto = False
        self._TareaGuardarVelocidad = None
        self._IdPulsacionLarga = None
        self._PuntoPulsacion = (0, 0)
        self._PulsacionLargaHecha = False

        Aviso = self._AvisoFaltanIAs()
        if Aviso:
            messagebox.showwarning("Venus", Aviso, parent=self.VentanaPadre)
            return False
        self._AsegurarModo()
        try:
            self.TerminalActiva = (
                self.BaseDatos.LeerAjuste("venus_terminal") == "1")
            Nivel = (self.BaseDatos.LeerAjuste("modo_ia_nivel")
                     or "medio").lower()
            self.NivelIA = Nivel if Nivel in ("alto", "medio", "bajo") else "medio"
            self.InternetActiva = (
                self.BaseDatos.LeerAjuste("internet_activa") != "0")
            self.AutorizacionTerminal = (
                self.BaseDatos.LeerAjuste("autorizacion_terminal") != "0")
            self.MostrarRazonamiento = (
                self.BaseDatos.LeerAjuste("mostrar_razonamiento") == "1")
            self.IAsExtra = [X for X in CargarTodas()
                             if X.Id in (5, 6, 7)]
            self.RespaldoDisponible = any(X.Lista() for X in self.IAsExtra)
            Activa = (self.BaseDatos.LeerAjuste("ia_activa") or "").strip()
            if not Activa and self.BaseDatos.LeerAjuste("modelo_respaldo") == "1":
                Activa = "5"
            try:
                self.IAactiva = int(Activa) if Activa else 4
            except ValueError:
                self.IAactiva = 4
            if self.IAactiva not in (4, 5, 6, 7):
                self.IAactiva = 4
            if self.IAactiva != 4:
                Extra = next((X for X in self.IAsExtra
                              if X.Id == self.IAactiva and X.Lista()), None)
                if Extra is None:
                    self.IAactiva = 4
            self.RespaldoActivo = (self.IAactiva != 4)
        except Exception:
            logging.exception("No se pudieron leer las preferencias del chat")
        Controlador.InternetActiva = self.InternetActiva

        self.VentanaMemoriza = tk.Toplevel(self.VentanaPadre)
        self.VentanaMemoriza.title("Consola")
        self.VentanaMemoriza.cerrarGuardando = self._CerrarChat
        self.VentanaMemoriza.geometry("1060x760")
        self.VentanaMemoriza.minsize(900, 600)
        self._RefrescarChatWeb()
        self.CabeceraConsola = CabeceraConsola(
            self.VentanaMemoriza, self.Modo, self.ProfeIngles,
            EtiquetaPerfilActivo(), AlModo=self.AlternarModo,
            AlIngles=self.AlternarIngles, AlMenu=self._AbrirMenuCabecera,
            AlPerfil=self._AbrirPerfilCabecera, AlCerrar=self._CerrarChat,
            Permitidos=self._ModosPermitidos(), Nivel=self.NivelIngles,
            AlIdioma=self.CambiarIdioma,
            AlMemoria=self._PulsarMemoriaCabecera, Web=self._ChatWeb,
        )
        self.CabeceraConsola.pack(side=tk.TOP, fill=tk.X)
        self.PipelineConsola = PipelineConsola(self.VentanaMemoriza)
        self.PipelineConsola.pack(side=tk.TOP, fill=tk.X)

        # --- Voz: lectura de las respuestas en todos los modos ---
        self._IniciarVoz()
        self.BarraVoz = BarraVoz(
            self.VentanaMemoriza, Velocidad=self.Voz.Velocidad,
            Idioma=self.Voz.Idioma, Activa=self.VozActiva,
            AlVelocidad=self._CambiarVelocidadVoz,
            AlIdioma=self._CambiarIdiomaVoz,
            AlInstrucciones=self._EditarInstrucciones,
            AlPlantillas=self._MenuPlantillas,
            Instrucciones=bool((self._InstruccionesChat or "").strip()),
        )
        self.BarraVoz.pack(side=tk.TOP, fill=tk.X, padx=16, pady=(2, 0))

        Pie = tk.Frame(self.VentanaMemoriza, bg=Fondo)
        Pie.pack(side=tk.BOTTOM, fill=tk.X)
        Pie.columnconfigure(1, weight=1)
        self.BotonVoz = tk.Label(
            Pie, bd=0, padx=10, pady=2, cursor="hand2",
            font=(FuenteLectura, max(8, TamanoFuente - 15)),
        )
        self.BotonVoz.grid(row=0, column=0, padx=(20, 8), pady=(0, 4),
                           sticky="w")
        self.BotonVoz.bind("<Button-1>", lambda E: self._AlternarVoz())
        self._PintarBotonVoz()
        self.EtiquetaPie = tk.Label(
            Pie, text=self.PIE_NORMAL,
            fg=Apagado, bg=Fondo, justify=tk.CENTER,
            font=(FuenteLectura, max(8, TamanoFuente - 14)),
        )
        self.EtiquetaPie.grid(row=0, column=1, padx=(0, 110), pady=(0, 4),
                              sticky="ew")
        self._PintarPie()

        self.BotonEnviar = tk.Button(self.VentanaMemoriza, text="Enviar", command=self.Enviar)
        self.Compositor = CompositorConsola(
            self.VentanaMemoriza, AlEnviar=self.Enviar,
            AlAdjuntar=self.AgregarManual, AlDetener=self.DetenerRespuesta,
            AlTerminal=self._AlternarTerminal, Terminal=self.TerminalActiva,
            AlMenuIA=self._AbrirMenuChipIA,
            AlNivelIA=self._ElegirNivelIA, NivelIA=self.NivelIA,
            AlInternet=self._AlternarInternet, Internet=self.InternetActiva,
            AlRazonamiento=self._AlternarRazonamiento,
            RazonamientoActivo=self.MostrarRazonamiento,
            AlRespaldo=self._AbrirMenuIA,
            RespaldoActivo=self.RespaldoActivo,
            RespaldoDisponible=self.RespaldoDisponible,
            EtiquetaIA=f"IA {self._NumeroIA(self.IAactiva)}",
            AlResumir=self._AbrirMenuResumir,
            AlExplicar=self._UsarExplicar,
            AlNotas=self._AbrirNotasProfesor,
            MostrarNotas=(self.Modo in ("normal", "profesor")),
            AlProfe=self._AbrirMenuProfe,
            AlExplicarMenu=self._AbrirMenuExplicar,
            ModoProfesor=(self.Modo == "profesor"),
            AlGeneracion=self._AlternarGeneracion,
            GeneracionActiva=(self.Modo == "profesor"
                              and self.GenerarProfesor))
        self.Compositor.pack(side=tk.BOTTOM, fill=tk.X, padx=24, pady=(4, 6))
        self.BarraCadena = BarraCadena(self.VentanaMemoriza)
        self.BarraCadena.pack(side=tk.BOTTOM, fill=tk.X, padx=24, pady=(0, 2))
        self.BarraCola = BarraCola(
            self.VentanaMemoriza, AlEditar=self._EditarCola,
            AlBorrar=self._BorrarCola, AlSubir=self._SubirCola,
            AlPrimera=self._EnviarPrimeraCola)
        self.BarraCola.pack(side=tk.BOTTOM, fill=tk.X, padx=24)
        self.BarraAdjuntos = BarraAdjuntos(
            self.VentanaMemoriza, AlQuitar=self._QuitarAdjuntoManual)
        self.BarraAdjuntos.pack(side=tk.BOTTOM, fill=tk.X, padx=24)
        self.GuardianClics = GuardianClics(
            self.VentanaMemoriza, lambda: self._ZonasProtegidasUI)
        self.CampoEntrada = self.Compositor.Campo
        self._ColorEntrada = self.CampoEntrada.cget("fg")
        self.PlaceholderTexto = "Escribe un mensaje..."
        self._PlaceholderActivo = False
        self.CampoEntrada.bind("<Return>", self._EnviarConEnter)
        self.CampoEntrada.bind("<Shift-Return>", self._SaltoDeLinea)
        self.CampoEntrada.bind("<KeyRelease>", self._AjustarAlturaEntrada)
        self.CampoEntrada.bind("<KeyPress>", self._OcultarPlaceholderTecla, add="+")
        self.CampoEntrada.bind("<FocusIn>", self._QuitarPlaceholder)
        self.CampoEntrada.bind("<FocusOut>", self._AlSalirEntrada)
        self._PrepararMenuEntrada()
        self._MostrarPlaceholder()

        self.EtiquetaProgreso = tk.Label(
            self.VentanaMemoriza, text=" ", fg=Apagado, bg=Fondo,
            font=(FuenteLectura, max(8, TamanoFuente - 15)),
        )

        MarcoChat = tk.Frame(self.VentanaMemoriza, bg=Fondo)
        self.MarcoChat = MarcoChat
        MarcoChat.pack(side=tk.TOP, fill=tk.BOTH, expand=True, padx=16, pady=(8, 6))
        self.Transcripcion = tk.Text(
            MarcoChat, wrap=tk.WORD, bd=0, highlightthickness=0,
            bg=Fondo, fg=ColorTexto, font=(FuenteLectura, TamanoFuente - 3),
            padx=8, pady=8, cursor="xterm", state=tk.DISABLED,
            exportselection=False,
        )
        BarraChat = tk.Scrollbar(MarcoChat, orient="vertical",
                                 command=self.Transcripcion.yview)
        self.Transcripcion.configure(yscrollcommand=BarraChat.set)
        BarraChat.pack(side=tk.RIGHT, fill=tk.Y)
        self.Transcripcion.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.Transcripcion.tag_configure(
            "user", background=BurbujaUsuarioFondo, foreground=ColorUsuario,
            justify=tk.RIGHT, lmargin1=80, lmargin2=80, rmargin=8,
            spacing1=2, spacing3=2, font=(FuenteLectura, TamanoFuente - 3))
        self.Transcripcion.tag_configure(
            "venus", background=BurbujaVenusFondo, foreground=ColorTexto,
            justify=tk.LEFT, lmargin1=8, lmargin2=8, rmargin=80,
            spacing1=2, spacing3=2, font=(FuenteLectura, TamanoFuente - 3))
        self.Transcripcion.tag_configure(
            "sistema", background=BurbujaSistemaFondo, foreground=Rosa,
            justify=tk.LEFT, lmargin1=8, lmargin2=8, rmargin=80,
            spacing1=2, spacing3=2, font=(FuenteLectura, max(8, TamanoFuente - 5), "italic"))
        self.Transcripcion.tag_configure(
            "user_nombre", foreground=ColorUsuario,
            font=(FuenteLectura, max(8, TamanoFuente - 7), "bold"))
        self.Transcripcion.tag_configure(
            "venus_nombre", foreground=ColorVenus,
            font=(FuenteLectura, max(8, TamanoFuente - 7), "bold"))
        self.Transcripcion.tag_configure(
            "sistema_nombre", foreground=Rosa,
            font=(FuenteLectura, max(8, TamanoFuente - 7), "bold"))
        self.Transcripcion.tag_configure(
            "razonamiento", foreground=Apagado, justify=tk.LEFT,
            lmargin1=24, lmargin2=24, rmargin=90,
            font=(FuenteLectura, max(8, TamanoFuente - 5), "italic"),
            spacing1=2, spacing3=2)
        self.Transcripcion.tag_configure("gap", spacing1=6, spacing3=6)
        self.Transcripcion.tag_configure(
            "formato_negrita",
            font=(FuenteLectura, max(8, TamanoFuente - 3), "bold"))
        self.Transcripcion.tag_configure(
            "formato_titulo",
            font=(FuenteLectura, max(8, TamanoFuente - 2), "bold"),
            spacing1=10, spacing3=4)
        self.Transcripcion.tag_configure(
            "formato_codigo",
            font=(FuenteMono, max(8, TamanoFuente - 5)))
        self.Transcripcion.tag_configure(
            "formato_lista", lmargin1=22, lmargin2=38)
        # Los mensajes tienen fondo propio (tags «user»/«venus»/«sistema»).
        # El tag de selección «sel» se crea antes que ellos y queda por debajo,
        # por lo que la selección no se veía. Se sube y se le da contraste.
        self.Transcripcion.tag_configure(
            "sel", background=tokens.Paleta()["oro"],
            foreground=tokens.Paleta()["oscuro"])
        self.Transcripcion.tag_raise("sel")
        self._PrepararMenuMensaje()

        self._ActualizarZonasProtegidas()
        self._IdConfigurePadre = None
        try:
            self.VentanaMemoriza.bind(
                "<Configure>", self._ActualizarZonasProtegidas, add="+")
            self._IdConfigurePadre = self.VentanaPadre.bind(
                "<Configure>", self._ActualizarZonasProtegidas, add="+")
            self.VentanaMemoriza.after(250, self._ActualizarZonasProtegidas)
        except Exception:
            pass
        self.VentanaMemoriza.protocol("WM_DELETE_WINDOW", self._CerrarChat)
        self.VentanaMemoriza.bind("<Destroy>", self._AlDestruirVentanaChat,
                                  add="+")
        # Una sola vez: si se enlazara dentro de _AbrirMenuCabecera, cada
        # apertura del menú acumularía un binding más en la ventana.
        self.VentanaMemoriza.bind("<Button-1>", self._ClicFueraMenu, add="+")
        self.VentanaMemoriza.bind("<Button-1>", self._ClicFueraMenuIA, add="+")
        # Que se pueda escribir nada más abrir, sin tener que pulsar el campo.
        try:
            # En el padre: si la consola se cierra antes del retraso, el aviso
            # sigue siendo válido y no deja un after suelto en una ventana
            # destruida.
            self.VentanaPadre.after(60, self._EnfocarEntrada)
        except tk.TclError:
            pass
        # Arrastrar archivos (PDF, Office, texto, .mm, .zip...) a la consola los agrega como manual.
        aceptar_archivos_en_ventana(self.VentanaMemoriza,
                                    self._SoltarArchivosChat)
        return True

    def _EnfocarEntrada(self):
        try:
            if self.VentanaMemoriza is not None and self.VentanaMemoriza.winfo_exists():
                self.VentanaMemoriza.lift()
                self.CampoEntrada.focus_force()
        except tk.TclError:
            pass

    def ConfigCambiada(self):
        """La configuración de APIs/modelos/modo cambió: se relee al enviar."""
        self._RefrescarChatWeb()
        try:
            self.IAsExtra = [X for X in CargarTodas()
                             if X.Id in (5, 6, 7)]
            self.RespaldoDisponible = any(X.Lista() for X in self.IAsExtra)
            if self.IAactiva != 4:
                Extra = next((X for X in self.IAsExtra
                              if X.Id == self.IAactiva and X.Lista()), None)
                if Extra is None:
                    self.IAactiva = 4
                    self.RespaldoActivo = False
                    self.BaseDatos.GuardarAjuste("ia_activa", "4")
            self._ActualizarEtiquetaIA()
        except Exception:
            pass
        self._AsegurarModo()
        self._PintarBotonPerfil()
        self._PintarBotonModo()

    def _AbrirPerfiles(self):
        if callable(self.AbrirPerfiles):
            self.AbrirPerfiles()

    def _PintarBotonPerfil(self):
        Cabecera = getattr(self, "CabeceraConsola", None)
        try:
            if Cabecera is not None and Cabecera.winfo_exists():
                Cabecera.Actualizar(
                    self.Modo, self.ProfeIngles, EtiquetaPerfilActivo(),
                    self._ModosPermitidos(), self.NivelIngles,
                    Memoria=self.CompartirMemoria, Web=self._ChatWeb)
        except tk.TclError:
            pass

    def _AbrirMenuCabecera(self, Widget=None):
        if self._MenuCanvas is not None and self._MenuCanvas.winfo_exists():
            self._CerrarMenuCabecera()
            return
        Pal = tokens.Paleta()
        C = tk.Canvas(self.VentanaMemoriza, bg=Pal["superficie"],
                      highlightthickness=1, highlightbackground=Pal["borde"],
                      bd=0)
        self._MenuCanvas = C
        Ancho = 260
        Filas = []
        if self.Modo not in ("normal", "profesor"):
            Filas.append(("control", "No volver a pedir permiso", True,
                          self.ControlEquipo, self._AlternarControl))
        if self.Modo == "venus":
            Filas.append(("accion", "Capturar pantalla(s)",
                          True, False, self._CapturarSerie))
        Filas.append(("sep",))
        Filas.append(("accion", "Historial", True, False,
                      self.MostrarHistorialConversaciones))
        Filas.append(("accion", "Ayuda y notas", True, False,
                      self._AbrirAyuda))
        Alto = 12 + sum(9 if F[0] == "sep" else 30 for F in Filas) + 12
        # Debajo de la cabecera y de la línea de agentes (no encima).
        Y = 112
        try:
            AlturaCabecera = self.CabeceraConsola.winfo_height()
            AlturaPipeline = self.PipelineConsola.winfo_height()
            if AlturaCabecera > 1 and AlturaPipeline > 1:
                Y = AlturaCabecera + AlturaPipeline + 4
        except (tk.TclError, AttributeError):
            pass
        C.place(x=max(8, self.VentanaMemoriza.winfo_width() - Ancho - 18),
                y=Y, width=Ancho, height=Alto)
        C.tk.call("raise", C._w)
        rect_redondeado(C, 0, 0, Ancho, Alto, 9, Pal["superficie"],
                        Pal["borde"], 1)
        Y = 12
        for Indice, Fila in enumerate(Filas):
            if Fila[0] == "sep":
                linea(C, 14, Y + 4, Ancho - 14, Y + 4, Pal["borde"])
                Y += 9
                continue
            _Tipo, Etiqueta, Habilitado, Marcado, Comando = Fila
            Color = (Pal["texto"] if Habilitado else Pal["desactivado"])
            if Marcado:
                Color = Pal["oro"]
            Tag = f"cmenu:{Indice}"
            C.create_rectangle(4, Y, Ancho - 4, Y + 28, fill=Pal["superficie"],
                               outline="", tags=(Tag,))
            C.create_text(16, Y + 14, anchor="w", text=Etiqueta, fill=Color,
                          font=tokens.Fuente("pequeno"), tags=(Tag,))
            if Marcado:
                C.create_text(Ancho - 18, Y + 14, anchor="e", text="✓",
                              fill=Pal["oro"], font=tokens.Fuente("pequeno"),
                              tags=(Tag,))
            if Habilitado and callable(Comando):
                C.tag_bind(Tag, "<Button-1>",
                           lambda E, Co=Comando: self._EjecutarMenu(Co))
                C.tag_bind(Tag, "<Enter>",
                           lambda E, T=Tag: self._HoverMenu(T, True))
                C.tag_bind(Tag, "<Leave>",
                           lambda E, T=Tag: self._HoverMenu(T, False))
            Y += 30
        C.bind("<Escape>", lambda E: self._CerrarMenuCabecera())
        C.focus_set()

    def _EjecutarMenu(self, Comando):
        self._CerrarMenuCabecera()
        Comando()
        return "break"

    def _HoverMenu(self, Tag, Activo):
        if self._MenuCanvas is None:
            return
        Pal = tokens.Paleta()
        for Item in self._MenuCanvas.find_withtag(Tag):
            if self._MenuCanvas.type(Item) == "rectangle":
                self._MenuCanvas.itemconfigure(
                    Item, fill=Pal["borde"] if Activo else Pal["superficie"])
        self._MenuCanvas.configure(cursor="hand2" if Activo else "")

    def _ClicFueraMenu(self, Evento=None):
        if self._MenuCanvas is None:
            return
        Widget = getattr(Evento, "widget", None)
        if Widget is self._MenuCanvas:
            return
        Cabecera = getattr(self, "CabeceraConsola", None)
        if Widget is Cabecera:
            return
        if Cabecera is not None and Widget is getattr(Cabecera, "BotonMenu", None):
            return
        self._CerrarMenuCabecera()

    def _CerrarMenuCabecera(self):
        if self._MenuCanvas is not None:
            try:
                self._MenuCanvas.destroy()
            except tk.TclError:
                pass
            self._MenuCanvas = None

    def _AbrirAyuda(self):
        if callable(self.AbrirAyuda):
            self.AbrirAyuda()

    def _AbrirPerfilCabecera(self):
        self._AbrirPerfiles()


    def _TextoModo(self):
        """Modo de la IA para el texto gris del campo (Inglés aplica en Normal y Profesor)."""
        Nombres = {"normal": "Normal", "generacion": "Generación",
                   "profesor": "Profesor", "venus": "Venus"}
        Texto = "Modo " + Nombres.get(self.Modo, self.Modo)
        if self.Modo in ("normal", "profesor") and self.ProfeIngles:
            Texto += f" · Inglés N{self.NivelIngles}"
        return Texto

    def _AvisoFaltanIAs(self):
        """El chat solo exige P. C y R1 habilitan los otros modos."""
        Necesarias = (4,)
        if Completa(Necesarias):
            return ""
        return ("Falta Venus (P) para poder chatear: " +
                TextoFaltantes(Necesarias) +
                ".\n\nAbre Ajustes → IAs y modelos → Editar APIs y modelos "
                "y configura Venus.")

    @staticmethod
    def _PareceTareaDeTerminal(Pregunta):
        Texto = (Pregunta or "").lower()
        Claves = (
            "terminal", "comando", "ejecut", "corre ", "script", "git ",
            "pip ", "apt ", "instal", "desinstala", "archivo", "carpeta",
            "mkdir", "ls ", "cat ", "python ", "descarga", "compila",
            "crea un proyecto", "nuevo proyecto", "un proyecto en",
            "borra ", "elimina ", "mueve ", "copia ", "renombra",
            "encuentra", "donde esta", "dónde está", "donde se guard",
            "dónde se guard", "comprueba", "verifica", "actualiza",
            "directorio", "puerto", "lanza ", ".py", ".sh", "/home/", "~/",
            # Preguntas sobre el equipo que solo se contestan mirando el
            # disco: antes P respondía "no tengo acceso" en vez de ejecutar.
            "escritorio", "descargas", "documentos", "lista ", "lista los",
            "lista las", "muestra los", "muestra las", "muéstrame",
            "muestrame", "que hay", "qué hay", "hay en ", "contenido de",
            "instalado", "instalada", "proceso", "disco", "permisos",
        )
        return any(C in Texto for C in Claves)

    # Mensajes cortos que continúan una tarea de terminal ya empezada.
    _CONTINUAR = ("hazlo", "dale", "adelante", "continúa", "continua",
                  "sigue", "pruébalo", "pruebalo", "inténtalo", "intentalo",
                  "otra vez", "de nuevo", "vuelve a", "ok hazlo", "sí hazlo",
                  "si hazlo", "ejecútalo", "ejecutalo")
    # Preguntas sobre lo que la terminal hizo (o no hizo).
    _SEGUIMIENTO = ("mintiendo", "mentira", "mientes", "me engañ", "hiciste",
                    "ejecutaste", "lo ejecutaste", "qué pasó", "que paso",
                    "funcionó", "funciono", "salió", "salio", "salida",
                    "resultado", "falló", "fallo", "de verdad", "en serio")

    def _ContinuaTareaTerminal(self, Pregunta):
        Texto = (Pregunta or "").lower().strip()
        return (bool(self._RegistroTerminal) and len(Texto.split()) <= 6
                and any(C in Texto for C in self._CONTINUAR))

    def _ActividadTerminalReciente(self):
        """True si el último turno del asistente vino de una ejecución."""
        for Mensaje in reversed((self._HistorialIA or [])[-8:]):
            if Mensaje.get("role") != "assistant":
                continue
            Texto = str(Mensaje.get("content") or "")
            return any(Marca in Texto for Marca in (
                "[VENUS EJECUTÓ]", "[NO EJECUTADO", "[ERROR AL EJECUTAR]",
                "[BLOQUEADO", "COMANDO:", "Acción terminal"))
        return False

    def _ContinuaAgenteVenus(self, Pregunta):
        """«continua» en Modo Venus debe reanudar el bucle del agente.

        Reutiliza AgenteVenus, que ya devuelve la salida del comando a la IA
        web. Es un seguimiento de tarea, no una pregunta para el Orquestador.
        """
        if self.Modo != "venus" or not self.TerminalActiva:
            return False
        Texto = (Pregunta or "").lower().strip()
        if not Texto or len(Texto.split()) > 6:
            return False
        if not any(C in Texto for C in self._CONTINUAR):
            return False
        return bool(getattr(self, "_UltimoAgente", "")) \
            or self._ActividadTerminalReciente()

    def _PareceSeguimientoTerminal(self, Pregunta):
        Texto = (Pregunta or "").lower()
        return (bool(self._RegistroTerminal)
                and any(C in Texto for C in self._SEGUIMIENTO))

    def _ContextoTerminal(self):
        """Resumen de la charla y de los comandos recientes para el agente."""
        Partes = []
        for Mensaje in (self._HistorialIA or [])[-6:]:
            Quien = "Usuario" if Mensaje.get("role") == "user" else "Venus"
            Texto = " ".join(str(Mensaje.get("content", "")).split())
            if Texto:
                Partes.append(f"{Quien}: {Texto[:400]}")
        if self._RegistroTerminal:
            Partes.append("Comandos que ya se ejecutaron:\n"
                          + "\n".join(self._RegistroTerminal[-8:]))
        return "\n".join(Partes)

    @staticmethod
    def _PareceTareaVisual(Pregunta):
        Texto = (Pregunta or "").lower()
        Claves = ("pantalla", "mouse", "ratón", "raton", "clic", "click",
                  "abre ", "abrir ", "ventana", "captura", "foto", "mueve ",
                  "arrastra ")
        return any(C in Texto for C in Claves)

    @staticmethod
    def _PareceTareaDeEquipo(Pregunta):
        Texto = (Pregunta or "").lower()
        Directos = (
            "abre ", "abrir ", "cierra ", "cerrar ", "haz clic", "hacer clic",
            "click", "clic", "mueve ", "mover ", "arrastra ", "scroll",
            "teclea", "escribe en ", "escribe dentro", "usa la terminal",
            "ejecuta", "comando", "instala", "desinstala", "descarga",
            "navega", "entra a ", "ve a ", "abre el navegador", "pantalla",
            "mouse", "ratón", "raton", "teclado", "captura", "toma el control",
            "controla", "automatiza", "lanza ", "presiona", "selecciona en ",
            "busca en internet", "busca en la web", "abre la app",
            "crea ", "crear ", "nuevo proyecto", "proyecto", "programa",
            "hola mundo", "visual studio", "vscode", "vs code",
        )
        return any(Frase in Texto for Frase in Directos)

    @staticmethod
    def _ModosPermitidos():
        # Todos los modos solo necesitan Venus (P); Amy y Lost se usan cuando
        # están configuradas y, si faltan, el propio flujo lo avisa.
        SoloP = Completa((4,))
        return {
            "normal": SoloP,
            "generacion": SoloP,
            "profesor": SoloP,
            "venus": SoloP,
        }

    @staticmethod
    def _PEnWeb():
        """True si P está en web SIN navegador real (sin sesión para capturas).

        Con un navegador real (``auto`` o el nombre de uno) la sesión del
        usuario está disponible y las capturas sí se pueden subir, así que el
        modo Venus ya no se bloquea.
        """
        try:
            P = next((X for X in CargarTodas() if X.Rol == "P"), None)
            if P is None or getattr(P, "Tipo", "") != "web":
                return False
            Navegador = (getattr(P, "NavegadorWeb", "") or "").strip().lower()
            return Navegador in ("", "propio", "venus")
        except Exception:
            logging.exception("No se pudo leer el tipo de P")
            return False

    @staticmethod
    def _VisionDisponible():
        """True si el proveedor de P puede recibir imágenes.

        API/local siempre puede. Web solo si el adaptador del sitio tiene
        forma de subir archivos (subir/pasos_subir).
        """
        try:
            P = next((X for X in CargarTodas() if X.Rol == "P"), None)
            if P is None or getattr(P, "Tipo", "") != "web":
                return True
            if getattr(P, "Id", None) in _VISION_WEB_FALLÓ:
                return False
            from ia.codigo.web.motor_web import CargarAdaptador, SitioDeUrl
            Url = (getattr(P, "SitioWeb", "")
                   or getattr(P, "BaseUrl", "") or "").strip()
            Adaptador = CargarAdaptador(SitioDeUrl(Url)) or {}
            return bool(Adaptador.get("subir")
                        or Adaptador.get("pasos_subir"))
        except Exception:
            logging.exception("No se pudo comprobar la visión de P")
            return False

    @staticmethod
    def _PWeb():
        """True si P está configurada como IA web (interfaz del sitio)."""
        try:
            P = next((X for X in CargarTodas() if X.Rol == "P"), None)
            return (P is not None
                    and str(getattr(P, "Tipo", "")).strip().lower() == "web")
        except Exception:
            logging.exception("No se pudo leer el tipo de P")
            return False

    def _PintarPie(self):
        """Pie de la consola: recomendación Pro solo cuando P es web."""
        Etiqueta = getattr(self, "EtiquetaPie", None)
        if Etiqueta is None:
            return
        try:
            Etiqueta.config(
                text=self.PIE_WEB if self._PWeb() else self.PIE_NORMAL)
        except tk.TclError:
            pass

    def _AlternarControl(self):
        self.ControlEquipo = not self.ControlEquipo
        try:
            self.BaseDatos.GuardarAjuste(
                "venus_control", "1" if self.ControlEquipo else "0")
        except Exception:
            logging.exception("No se pudo guardar el permiso de control")

    def _PedirControl(self):
        """Botón Control: pide ahora el permiso de pantalla (acción puntual)."""
        if self.Modo != "venus":
            self.AgregarTexto(
                "Sistema", "El control de pantalla solo se usa en modo Venus.")
            return
        self._Progreso("Venus · pidiendo permiso para ver la pantalla…")
        try:
            Padre = f"x11:0x{self.VentanaMemoriza.winfo_id():x}"
        except Exception:
            Padre = ""
        try:
            # Sesión nueva del portal: si un intento anterior falló, el
            # servicio puede estar en mal estado y no volver a preguntar.
            Controlador.CerrarServicio()
        except Exception:
            logging.exception("No se pudo cerrar la captura anterior")
        try:
            Controlador.AutorizarCaptura(Padre)
        except Exception as Error:
            logging.warning("No se autorizó la captura de pantalla: %s", Error)
            self._DetenerProgreso()
            if getattr(self, "Compositor", None) is not None:
                self.Compositor.control(False)
            self.AgregarTexto(
                "Sistema",
                "No se autorizó la captura de pantalla. Vuelve a pulsar "
                "Control y elige «Compartir» o «Permitir» en el aviso del "
                "sistema.")
            return
        self._DetenerProgreso()
        self._CapturaAutorizada = True
        if getattr(self, "Compositor", None) is not None:
            self.Compositor.control(True)
        self.AgregarTexto("Sistema", "Control de pantalla autorizado.")

    @staticmethod
    def _PideTerminalExplicita(Pregunta):
        Texto = (Pregunta or "").lower()
        Menciona = any(P in Texto for P in (
            "terminal", "terminar", "comando", "comandos", "shell"))
        Verbo = any(V in Texto for V in (
            "usa ", "usar ", "utiliza", "ejecuta", "hazlo", "haz ",
            "corre ", "lanza "))
        return Menciona and Verbo

    def _ActivarTerminal(self):
        if self.TerminalActiva:
            return
        self.TerminalActiva = True
        try:
            self.BaseDatos.GuardarAjuste("venus_terminal", "1")
        except Exception:
            logging.exception("No se pudo guardar el permiso de terminal")
        if getattr(self, "Compositor", None) is not None:
            self.Compositor.terminal(True)
        self.AgregarTexto("Sistema", "Terminal activada para esta tarea.")

    def _AlternarTerminal(self):
        self.TerminalActiva = not self.TerminalActiva
        try:
            self.BaseDatos.GuardarAjuste(
                "venus_terminal", "1" if self.TerminalActiva else "0")
        except Exception:
            logging.exception("No se pudo guardar el permiso de terminal")
        if getattr(self, "Compositor", None) is not None:
            self.Compositor.terminal(self.TerminalActiva)

    def _AlternarMemoria(self):
        """Botón «memoria»: compartir (o no) la memoria de otros chats.

        Apagado (por defecto) Venus solo ve el historial de este chat. Al
        activarlo recibe además los cuadernos que la app anota en cada chat.
        """
        self.CompartirMemoria = not self.CompartirMemoria
        self._PersistirMemoria()
        self._PintarBotonModo()
        if self.CompartirMemoria:
            self.AgregarTexto(
                "Sistema",
                "Memoria compartida activada: Venus tendrá en cuenta los "
                "cuadernos de otros chats.")
        else:
            self.AgregarTexto(
                "Sistema",
                "Memoria compartida desactivada: Venus solo usará este chat.")

    def _PersistirMemoria(self):
        if self.BaseDatos is None or self._IdConversacion is None:
            return
        try:
            self.BaseDatos.GuardarAjuste(
                f"memoria_chat:{self._IdConversacion}",
                "1" if self.CompartirMemoria else "0")
        except Exception:
            logging.exception("No se guardó la memoria del chat")

    def _RefrescarChatWeb(self):
        """Relee el P efectivo y anota si la consola es de chat web."""
        try:
            P = next((X for X in CargarTodas(ParaUso=True)
                      if X.Rol == "P"), None)
        except Exception:
            logging.exception("No se pudo comprobar el tipo de P")
            P = None
        self._ChatWeb = bool(
            P is not None
            and str(getattr(P, "Tipo", "")).strip().lower() == "web")
        self._ChatWebId = (
            (getattr(P, "IdConfig", None) or P.Id) if self._ChatWeb else None)

    def _PulsarMemoriaCabecera(self):
        """Chip «memoria» o, en chat web, «historial»: abre Chats web."""
        if getattr(self, "_ChatWeb", False):
            self._AbrirChatsWebChat()
        else:
            self._AlternarMemoria()

    def _AbrirChatsWebChat(self):
        if not getattr(self, "_ChatWeb", False):
            return
        IdIA = getattr(self, "_ChatWebId", None)
        if not IdIA:
            return
        Actual = getattr(self, "_VentanaChatsWeb", None)
        if Actual is not None:
            try:
                if Actual.Ventana.winfo_exists():
                    Actual.Ventana.lift()
                    return
            except (AttributeError, tk.TclError):
                pass
        from .chats_web import VentanaChatsWeb
        self._VentanaChatsWeb = VentanaChatsWeb(
            self.VentanaMemoriza, IdIA, AlCambiar=self.ConfigCambiada)

    def _ElegirPermiso(self, Nivel):
        """Permisos de la terminal en Normal y Profesor."""
        if Nivel not in ("lectura", "escritura", "completo"):
            Nivel = "escritura"
        self.PermisoTerminal = Nivel
        try:
            self.BaseDatos.GuardarAjuste("permiso_terminal", Nivel)
        except Exception:
            logging.exception("No se pudo guardar el permiso de terminal")

    def _ElegirNivelIA(self, Nivel):
        if Nivel not in ("alto", "medio", "bajo"):
            Nivel = "medio"
        self.NivelIA = Nivel
        try:
            self.BaseDatos.GuardarAjuste("modo_ia_nivel", Nivel)
        except Exception:
            logging.exception("No se pudo guardar el nivel de IA")
        if getattr(self, "Compositor", None) is not None:
            self.Compositor.nivel_ia(Nivel)

    def _CapturarSerie(self):
        Texto = PedirTextoDialogo(
            self.VentanaMemoriza, "Capturas",
            "¿Cuántas capturas quieres que tome? (1–4):", Inicial="3")
        if Texto is None:
            return
        try:
            Cantidad = max(1, min(4, int(Texto.strip())))
        except ValueError:
            messagebox.showinfo("Capturas", "Escribe un número del 1 al 4.",
                                parent=self.VentanaMemoriza)
            return
        self._CapturasIniciales = Cantidad
        self._QuitarPlaceholder()
        self.CampoEntrada.delete("1.0", tk.END)
        self.CampoEntrada.insert(
            "1.0",
            f"Toma {Cantidad} capturas de pantalla seguidas y luego trabaja "
            "con todas ellas para responder.")
        self.Enviar()

    @staticmethod
    def _NumeroIA(Id):
        return 1 if Id == 4 else Id - 3

    def _EtiquetaIA(self):
        return f"IA {self._NumeroIA(self.IAactiva)}"

    def _ConfigurarRespaldo(self):
        self._ConfigurarExtra(5)

    def _ConfigurarExtra(self, Id):
        from .config_ias import VentanaConfigIA
        VentanaConfigIA(
            self.VentanaMemoriza, self.BaseDatos,
            AlGuardar=self.ConfigCambiada, Obligatoria=False, SoloId=Id)

    def _ElegirIA(self, Id):
        if Id not in (4, 5, 6, 7):
            return
        if Id != 4:
            Extra = next((X for X in CargarTodas()
                          if X.Id == Id and X.Lista()), None)
            if Extra is None:
                self._ConfigurarExtra(Id)
                return
        self.IAactiva = Id
        self.RespaldoActivo = (Id != 4)
        try:
            self.BaseDatos.GuardarAjuste("ia_activa", str(Id))
            self.BaseDatos.GuardarAjuste(
                "modelo_respaldo", "0" if Id == 4 else "1")
        except Exception:
            logging.exception("No se pudo guardar la IA activa")
        self._ActualizarEtiquetaIA()
        self._RefrescarChatWeb()
        self._PintarBotonModo()

    def _ActualizarEtiquetaIA(self):
        if getattr(self, "Compositor", None) is not None:
            self.Compositor.etiqueta_ia(
                self._EtiquetaIA(), self.RespaldoActivo,
                self.RespaldoDisponible)

    def _AbrirMenuIA(self):
        if self._MenuIA is not None and self._MenuIA.winfo_exists():
            self._CerrarMenuIA()
            return
        Proveedores = {P.Id: P for P in CargarTodas()}
        Filas = []
        for Id in (4, 5, 6, 7):
            P = Proveedores.get(Id)
            Numero = self._NumeroIA(Id)
            if Id == 4:
                Nombre = (P.Alias or P.Nombre) if P is not None else "Venus"
                Filas.append((f"IA 1 · {Nombre}", self.IAactiva == 4,
                              lambda: self._ElegirIA(4)))
            elif P is not None and P.Lista():
                Nombre = P.Alias or P.Nombre
                Filas.append((f"IA {Numero} · {Nombre}", self.IAactiva == Id,
                              lambda I=Id: self._ElegirIA(I)))
            else:
                Filas.append((f"IA {Numero} · configurar…", self.IAactiva == Id,
                              lambda I=Id: self._ConfigurarExtra(I)))
        Filas.append(None)
        for Id in (5, 6, 7):
            Filas.append((f"Configurar y renombrar IA {self._NumeroIA(Id)}…",
                          False, lambda I=Id: self._ConfigurarExtra(I)))
        Ancho = 330
        try:
            X = self.Compositor.winfo_x() + self.Compositor.posicion(
                "respaldo", 660)
            Y = (self.Compositor.winfo_y() + 64
                 - self._AltoMenuIA(Filas) - 2)
        except tk.TclError:
            X, Y = 100, 400
        self._MostrarMenuIA(Filas, Ancho, X, Y)

    def _AbrirMenuChipIA(self, XRaiz=None, YRaiz=None):
        """Menú del chip IA: terminal (interruptor) y Control (puntual)."""
        if self._MenuIA is not None and self._MenuIA.winfo_exists():
            self._CerrarMenuIA()
            return
        Filas = [
            ("terminal · " + ("activada" if self.TerminalActiva else "apagada"),
             self.TerminalActiva, self._AlternarTerminal),
        ]
        # Control (pantalla) solo en Venus y Generación; el nivel de permisos
        # de la terminal está en todos los modos.
        if self.Modo not in ("normal", "profesor"):
            Filas.append(("Control · pedir permiso de pantalla",
                          self._CapturaAutorizada, self._PedirControl))
        Filas.append(None)
        for Clave, Etiqueta in (
                ("lectura", "Sólo lectura"),
                ("escritura", "Escritura en el espacio de trabajo"),
                ("completo", "Acceso completo")):
            Filas.append((Etiqueta, self.PermisoTerminal == Clave,
                          lambda C=Clave: self._ElegirPermiso(C)))
        Ancho = 330
        Alto = self._AltoMenuIA(Filas)
        try:
            if XRaiz is None:
                X = self.Compositor.winfo_x() + 410
                Y = self.Compositor.winfo_y() + 78 - Alto - 6
            else:
                X = XRaiz - self.VentanaMemoriza.winfo_rootx()
                Y = YRaiz - self.VentanaMemoriza.winfo_rooty() - Alto - 6
        except tk.TclError:
            X, Y = 100, 400
        self._MostrarMenuIA(Filas, Ancho, X, Y)

    @staticmethod
    def _AltoMenuIA(Filas):
        return 12 + sum(9 if F is None else 32 for F in Filas) + 12

    def _AbrirMenuBoton(self, Clave, Filas, Ancho):
        """Menú desplegable de un botón de la barra, justo encima de él.
        Pulsar otra vez el mismo botón lo cierra; pulsar otro lo cambia."""
        if (self._MenuIA is not None and self._MenuIA.winfo_exists()
                and self._MenuIAClave == Clave):
            self._CerrarMenuIA()
            return
        Alto = self._AltoMenuIA(Filas)
        try:
            X = self.Compositor.winfo_x() + self.Compositor.posicion(Clave)
            Y = self.Compositor.winfo_y() + 78 - Alto - 6
        except tk.TclError:
            X, Y = 100, 400
        self._MostrarMenuIA(Filas, Ancho, X, Y)
        self._MenuIAClave = Clave

    def _AbrirMenuExplicar(self):
        """«explicar ▾» (todos los modos): analogía o explicación detallada."""
        self._AbrirMenuBoton("explicar", [
            ("analogía", False, self._UsarExplicar1),
            ("detallado", False, self._UsarExplicar2),
        ], 170)

    def _AbrirMenuProfe(self):
        """«profe ▾» (solo Profesor)."""
        self._AbrirMenuBoton("profe", [
            ("crear clase", False,
             lambda: self._UsarPromptProfesor(
                 "crear_clase", "Quiero crear una clase", SinMensaje=True)),
            ("iniciar clase", False,
             lambda: self._UsarPromptProfesor(
                 "iniciar_clase", "Quiero iniciar una clase", SinMensaje=True)),
        ], 190)

    def _MostrarMenuIA(self, Filas, Ancho, X, Y):
        """Menú canvas compartido por el chip IA y el selector de IA."""
        self._CerrarMenuIA()
        Pal = tokens.Paleta()
        C = tk.Canvas(
            self.VentanaMemoriza, bg=Pal["superficie"],
            highlightthickness=1, highlightbackground=Pal["borde"], bd=0)
        self._MenuIA = C
        Alto = self._AltoMenuIA(Filas)
        try:
            X = max(8, min(X, self.VentanaMemoriza.winfo_width() - Ancho - 8))
            Y = max(8, min(Y, self.VentanaMemoriza.winfo_height() - Alto - 8))
        except tk.TclError:
            X, Y = 100, 400
        C.place(x=X, y=Y, width=Ancho, height=Alto)
        C.tk.call("raise", C._w)
        rect_redondeado(C, 0, 0, Ancho, Alto, 9, Pal["superficie"],
                        Pal["borde"], 1)
        YFila = 12
        for Indice, Fila in enumerate(Filas):
            if Fila is None:
                linea(C, 14, YFila + 4, Ancho - 14, YFila + 4, Pal["borde"])
                YFila += 9
                continue
            Etiqueta, Marcado, Comando = Fila
            Tag = f"iamenu:{Indice}"
            C.create_rectangle(4, YFila, Ancho - 4, YFila + 28,
                               fill=Pal["superficie"], outline="", tags=(Tag,))
            C.create_text(16, YFila + 14, anchor="w", text=Etiqueta,
                          fill=Pal["oro"] if Marcado else Pal["texto"],
                          font=tokens.Fuente("pequeno"), tags=(Tag,))
            if Marcado:
                C.create_text(Ancho - 18, YFila + 14, anchor="e", text="✓",
                              fill=Pal["oro"], font=tokens.Fuente("pequeno"),
                              tags=(Tag,))
            C.tag_bind(Tag, "<Button-1>",
                       lambda E, Co=Comando: self._EjecutarMenuIA(Co))
            C.tag_bind(Tag, "<Enter>",
                       lambda E, T=Tag: self._HoverMenuIA(T, True))
            C.tag_bind(Tag, "<Leave>",
                       lambda E, T=Tag: self._HoverMenuIA(T, False))
            YFila += 32
        C.bind("<Escape>", lambda E: self._CerrarMenuIA())
        C.focus_set()

    def _EjecutarMenuIA(self, Comando):
        self._CerrarMenuIA()
        Comando()
        return "break"

    def _HoverMenuIA(self, Tag, Activo):
        if self._MenuIA is None:
            return
        Pal = tokens.Paleta()
        for Item in self._MenuIA.find_withtag(Tag):
            if self._MenuIA.type(Item) == "rectangle":
                self._MenuIA.itemconfigure(
                    Item, fill=Pal["borde"] if Activo else Pal["superficie"])
        self._MenuIA.configure(cursor="hand2" if Activo else "")

    def _ClicFueraMenuIA(self, Evento=None):
        if self._MenuIA is None:
            return
        Widget = getattr(Evento, "widget", None)
        if Widget is self._MenuIA or Widget is self.Compositor:
            return
        self._CerrarMenuIA()

    def _CerrarMenuIA(self):
        if self._MenuIA is not None:
            try:
                self._MenuIA.destroy()
            except tk.TclError:
                pass
            self._MenuIA = None
        self._MenuIAClave = None

    def _AlternarRazonamiento(self):
        self.MostrarRazonamiento = not self.MostrarRazonamiento
        try:
            self.BaseDatos.GuardarAjuste(
                "mostrar_razonamiento", "1" if self.MostrarRazonamiento else "0")
        except Exception:
            logging.exception("No se pudo guardar el razonamiento")
        if getattr(self, "Compositor", None) is not None:
            self.Compositor.razonamiento(self.MostrarRazonamiento)

    def _ExplicarRazonamiento(self, Pregunta, Respuesta):
        from ia.codigo.ai import NodoIA
        Proveedor = next((P for P in CargarTodas(ParaUso=True)
                          if P.Rol == "P" and P.Lista()), None)
        if Proveedor is None:
            return ""
        Peticion = (
            "Eres Venus. Explica en español, en 4 a 6 frases claras, el "
            "razonamiento que usaste para llegar a la respuesta. No repitas "
            "la respuesta final. Ordena qué analizaste, qué decidiste y por "
            "qué. Texto plano, sin Markdown.\n\n"
            "[PREGUNTA]\n" + (Pregunta or "")[:3000] +
            "\n\n[RESPUESTA]\n" + (Respuesta or "")[:6000])
        try:
            return LimpiarDecorado(
                NodoIA(Proveedor).Completar(
                    [{"role": "user", "content": Peticion}],
                    MaxTokens=600))
        except Exception:
            logging.exception("No se pudo generar el razonamiento de Venus")
            return ""

    def _UltimoMensajeIA(self):
        for Mensaje in reversed(self._HistorialIA or []):
            if (Mensaje.get("role") == "assistant"
                    and str(Mensaje.get("content", "")).strip()):
                return str(Mensaje["content"]).strip()
        for Quien, Texto in reversed(self._Registro or []):
            if Quien == "Venus" and (Texto or "").strip():
                return Texto.strip()
        return ""

    def _VarianteBoton(self):
        """Variante del prompt de botón según el nivel del P efectivo."""
        try:
            P = next((X for X in CargarTodas(ParaUso=True)
                      if X.Rol == "P"), None)
            if P is None:
                return None
            return limites.varianteDe(limites.nivelDeProveedor(P))
        except Exception:
            logging.exception("No se pudo calcular la variante del prompt")
            return None

    def _UsarBotonPrompt(self, Nombre, Visible=None, Extra="", Texto=None,
                         SinMensaje=False):
        Ultimo = (str(Texto).strip() if Texto else "") or self._UltimoMensajeIA()
        if not Ultimo and not SinMensaje:
            messagebox.showinfo(
                "Venus", "Todavía no hay un mensaje de la IA para procesar.",
                parent=self.VentanaMemoriza)
            return
        Visible = Visible or Nombre
        TextoIA = (TextoEspecial(Nombre, Ultimo, Variante=self._VarianteBoton())
                   + (Extra or "")
                   + f"\n\n[MENSAJE DEL USUARIO]\n{Visible}")
        self.Enviar(Visible, TextoIA=TextoIA, Visible=Visible, SoloP=True)

    def _AbrirMenuResumir(self):
        """«resumir ▾»: lo importante o el resumen detallado."""
        self._AbrirMenuBoton("resumir", [
            ("importante", False, self._UsarResumir),
            ("detallado", False, self._UsarResumir2),
        ], 190)

    def _UsarResumir(self, Texto=None):
        self._UsarBotonPrompt("resumir", Visible="importante", Texto=Texto)

    def _UsarResumir2(self, Texto=None):
        self._UsarBotonPrompt("resumir2", Visible="detallado",
                              Texto=Texto)

    def _UsarExplicar(self, Texto=None, Visible="explicar"):
        Ultimo = (str(Texto).strip() if Texto else "") or self._UltimoMensajeIA()
        if not Ultimo:
            messagebox.showinfo(
                "Venus", "Todavía no hay un mensaje de la IA para procesar.",
                parent=self.VentanaMemoriza)
            return
        Funcion = "explicar" if EsTecnico(Ultimo) else "random"
        Extra = ""
        if Funcion == "explicar":
            Guia = TextoRazonamiento2()
            if Guia:
                Extra = ("\n\n[GUÍA DE RAZONAMIENTO2 — INYECCIÓN]\n"
                         + Guia
                         + "\n\n[COMPARACIÓN OBLIGATORIA]\n"
                         "Antes de responder, compara internamente tu explicación "
                         "y tu razonamiento con esta guía; corrige lo que no cumpla. "
                         "No muestres la comparación.")
        self._UsarBotonPrompt(Funcion, Visible=Visible, Extra=Extra,
                              Texto=Ultimo)

    def _UsarExplicar1(self):
        """Explicación con analogía (prompt «explicar»)."""
        self._UsarExplicar(Visible="analogía")

    def _UsarExplicar2(self):
        self._UsarPromptProfesor("explicar2", "detallado")

    def _UsarPromptProfesor(self, Nombre, Visible, SinMensaje=False):
        """Opciones de los menús de Profesor: como resumir/explicar, escriben
        `Visible` en el chat y a la IA le llega el prompt del botón aplicado
        al último mensaje de la IA (o sin mensaje, si `SinMensaje`)."""
        if not ExisteEspecial(Nombre):
            messagebox.showwarning(
                "Venus", f"Falta el prompt «{Nombre}» en ia/prompts/.",
                parent=self.VentanaMemoriza)
            return
        self._UsarBotonPrompt(Nombre, Visible=Visible,
                              SinMensaje=SinMensaje)

    def _AlternarGeneracion(self):
        """Botón «generar» (solo Profesor): interruptor que no cambia de modo;
        con él marcado los mensajes pasan por el pipeline de generación."""
        self.GenerarProfesor = not self.GenerarProfesor
        self._PintarBotonModo()

    def _AbrirNotasProfesor(self):
        from .notas_profesor import VentanaNotasProfesor
        VentanaNotasProfesor(self.VentanaMemoriza)

    def _AlternarAutorizacion(self):
        self.AutorizacionTerminal = not self.AutorizacionTerminal
        try:
            self.BaseDatos.GuardarAjuste(
                "autorizacion_terminal",
                "1" if self.AutorizacionTerminal else "0")
        except Exception:
            logging.exception("No se pudo guardar la autorización de terminal")

    def _AlternarInternet(self):
        self.InternetActiva = not self.InternetActiva
        Controlador.InternetActiva = self.InternetActiva
        try:
            self.BaseDatos.GuardarAjuste(
                "internet_activa", "1" if self.InternetActiva else "0")
        except Exception:
            logging.exception("No se pudo guardar el estado de internet")
        if getattr(self, "Compositor", None) is not None:
            self.Compositor.internet(self.InternetActiva)


    def _Confirmar(self, Resumen, Acciones):
        if self._PararVenus.is_set():
            return False
        # REGLA DE VENUS: con Acceso completo nunca se pide confirmación; con
        # Escritura solo se pide si el comando sale del espacio de trabajo.
        # La última palabra es de la política común, aunque un llamador
        # antiguo intente mostrar el diálogo.
        Terminales = [A for A in (Acciones or []) if isinstance(A, dict)]
        if _SoloTerminal(Terminales):
            if self.PermisoTerminal == "lectura":
                if not all(Controlador.EsComandoLectura(
                        A.get("comando", "")) for A in Terminales):
                    return False
                return True
            if all(not Controlador.RequiereConfirmacionTerminal(
                    A.get("comando", ""), self.PermisoTerminal)
                    for A in Terminales):
                return True
        Peligroso = any(A.get("peligroso") for A in Terminales)
        Detalle = "\n".join(
            f"· {A.get('tipo')}: {A.get('comando') or A.get('texto') or A.get('tecla') or ''}"
            for A in Acciones if isinstance(A, dict))
        Respuesta = {}
        Listo = threading.Event()

        def Preguntar():
            try:
                if Peligroso:
                    Respuesta["ok"] = messagebox.askyesno(
                        "Venus · comando dañino",
                        f"⚠ {Resumen}\n\n{Detalle}\n\n¿Autorizas ejecutarlo?",
                        icon="warning", default="no",
                        parent=self.VentanaMemoriza)
                else:
                    Respuesta["ok"] = messagebox.askyesno(
                        "Venus · control", f"{Resumen}\n\n{Detalle}",
                        parent=self.VentanaMemoriza)
            except Exception:
                Respuesta["ok"] = False
            finally:
                Listo.set()

        try:
            self.VentanaPadre.after(0, Preguntar)
        except (RuntimeError, tk.TclError):
            return False
        Listo.wait()
        return bool(Respuesta.get("ok"))


    def _AsegurarModo(self):
        if self.Modo == "venus" and self._PEnWeb():
            self.Modo = "normal"
            self.ProfeIngles = False
            try:
                self.BaseDatos.GuardarAjuste("modo_ia", self.Modo)
                self.BaseDatos.GuardarAjuste("modo_profesor_ingles", "0")
            except Exception:
                logging.exception("No se pudo guardar el modo de trabajo")
        Permitidos = self._ModosPermitidos()
        if not Permitidos.get(self.Modo, False) and Permitidos.get("normal"):
            self.Modo = "normal"
            self.ProfeIngles = False
            try:
                self.BaseDatos.GuardarAjuste("modo_ia", self.Modo)
                self.BaseDatos.GuardarAjuste("modo_profesor_ingles", "0")
            except Exception:
                logging.exception("No se pudo guardar el modo de trabajo")
        if self.Modo == "venus" and self.ProfeIngles:
            self.ProfeIngles = False
            try:
                self.BaseDatos.GuardarAjuste("modo_profesor_ingles", "0")
            except Exception:
                logging.exception("No se pudo desactivar el inglés en Venus")
        self._PintarBotonModo()

    def _PintarBotonModo(self):
        """Refleja el modo e Inglés en el compositor y en la cabecera."""
        Compositor = getattr(self, "Compositor", None)
        try:
            if Compositor is not None and Compositor.winfo_exists():
                Compositor.profesor(self.Modo == "profesor")
                Compositor.notas_visible(
                    self.Modo in ("normal", "profesor"))
                Compositor.generacion(
                    self.Modo == "profesor" and self.GenerarProfesor)
        except tk.TclError:
            pass
        Cabecera = getattr(self, "CabeceraConsola", None)
        try:
            if Cabecera is not None and Cabecera.winfo_exists():
                Cabecera.Actualizar(
                    self.Modo, self.ProfeIngles, EtiquetaPerfilActivo(),
                    self._ModosPermitidos(), self.NivelIngles,
                    Memoria=self.CompartirMemoria, Web=self._ChatWeb)
        except tk.TclError:
            pass
        self._PintarPie()
        Campo = getattr(self, "CampoEntrada", None)
        if getattr(self, "_PlaceholderActivo", False) and Campo is not None:
            try:
                if Campo.winfo_exists():
                    self._MostrarPlaceholder()
            except tk.TclError:
                pass

    def _MostrarPlaceholder(self):
        if self.CampoEntrada is None:
            return
        try:
            if not self.CampoEntrada.winfo_exists():
                return
        except tk.TclError:
            return
        self.CampoEntrada.delete("1.0", tk.END)
        self.CampoEntrada.config(fg=self._ColorEntrada)
        self.CampoEntrada.configure(height=1)
        if getattr(self, "Compositor", None) is not None:
            self.Compositor.MostrarPlaceholder(self._TextoModo())
        self._PlaceholderActivo = True

    def _QuitarPlaceholder(self, Evento=None):
        if self._PlaceholderActivo:
            self.CampoEntrada.config(fg=self._ColorEntrada)
            if getattr(self, "Compositor", None) is not None:
                self.Compositor.OcultarPlaceholder()
            self._PlaceholderActivo = False

    def _AlSalirEntrada(self, Evento=None):
        if not self.CampoEntrada.get("1.0", "end-1c").strip():
            self._MostrarPlaceholder()
        else:
            self._PlaceholderActivo = False
            if getattr(self, "Compositor", None) is not None:
                self.Compositor.OcultarPlaceholder()

    def _OcultarPlaceholderTecla(self, Evento=None):
        if self._PlaceholderActivo:
            self._PlaceholderActivo = False
            if getattr(self, "Compositor", None) is not None:
                self.Compositor.OcultarPlaceholder()

    def _SincronizarPlaceholder(self):
        if self.CampoEntrada is None:
            return
        try:
            Texto = self.CampoEntrada.get("1.0", "end-1c").strip()
        except tk.TclError:
            return
        if Texto:
            if self._PlaceholderActivo:
                self._PlaceholderActivo = False
                if getattr(self, "Compositor", None) is not None:
                    self.Compositor.OcultarPlaceholder()
        elif not self._PlaceholderActivo:
            self._MostrarPlaceholder()


    def AlternarModo(self, Nuevo=None):
        if Nuevo not in Modos:
            Nuevo = "profesor" if self.Modo == "generacion" else "generacion"
        if Nuevo == "venus" and self._PEnWeb():
            messagebox.showwarning(
                "Modo Venus no disponible",
                "El modo Venus no se puede usar con P en modo Web y el "
                "navegador propio de Venus (las capturas no se pueden "
                "enviar sin iniciar sesión).\n\n"
                "Elige un navegador real en «APIs y modelos» → «Navegador», "
                "o cambia P a API o IA local.",
                parent=self.VentanaMemoriza)
            self._PintarBotonModo()
            return
        if not self._ModosPermitidos().get(Nuevo, False):
            return
        self.Modo = Nuevo
        if self.Modo == "venus" and self.ProfeIngles:
            self.ProfeIngles = False
            try:
                self.BaseDatos.GuardarAjuste("modo_profesor_ingles", "0")
            except Exception:
                logging.exception("No se pudo desactivar el inglés en Venus")
        try:
            self.BaseDatos.GuardarAjuste("modo_ia", self.Modo)
        except Exception:
            logging.exception("No se pudo guardar el modo de trabajo")
        self._PintarBotonModo()

    def AlternarIngles(self, Valor=None):
        self.CambiarIdioma(
            not self.ProfeIngles if Valor is None else bool(Valor),
            self.NivelIngles)

    def CambiarIdioma(self, Ingles, Nivel=None):
        self.ProfeIngles = bool(Ingles)
        if Nivel is not None:
            try:
                self.NivelIngles = max(1, min(3, int(Nivel)))
            except (TypeError, ValueError):
                self.NivelIngles = 1
        try:
            self.BaseDatos.GuardarAjuste(
                "modo_profesor_ingles", "1" if self.ProfeIngles else "0")
            self.BaseDatos.GuardarAjuste(
                "nivel_ingles", str(self.NivelIngles))
        except Exception:
            logging.exception("No se pudo guardar la opción de inglés")
        self._PintarBotonModo()


    def _SaltoDeLinea(self, Evento=None):
        """Shift+Enter: nueva linea dentro del mensaje, sin enviarlo."""
        self.CampoEntrada.insert(tk.INSERT, "\n")
        self._AjustarAlturaEntrada()
        return "break"

    def _EnviarConEnter(self, Evento=None):
        """Enter: envía; si Venus está ocupada, el mensaje va a la cola."""
        self.Enviar()
        return "break"

    def _AjustarAlturaEntrada(self, Evento=None):
        """Hace crecer el campo de escritura segun las lineas visibles."""
        try:
            self.CampoEntrada.update_idletasks()
            if self.CampoEntrada.winfo_width() <= 1:
                return
            Cuenta = self.CampoEntrada.count("1.0", "end-1c", "displaylines")
            if Cuenta is None:
                Lineas = 1
            else:
                Lineas = (Cuenta[0] if isinstance(Cuenta, tuple) else int(Cuenta)) + 1
        except (tk.TclError, TypeError, ValueError):
            Lineas = 1
        Lineas = max(1, min(MaxLineasEntrada, Lineas))
        if int(self.CampoEntrada.cget("height")) != Lineas:
            self.CampoEntrada.configure(height=Lineas)
        if getattr(self, "Compositor", None) is not None:
            self.Compositor.ajustar_alto(Lineas)
        self._SincronizarPlaceholder()

    def _LimpiarChat(self):
        if self.Transcripcion is not None:
            self.Transcripcion.configure(state=tk.NORMAL)
            self.Transcripcion.delete("1.0", tk.END)
            self.Transcripcion.configure(state=tk.DISABLED)
        self._Registro.clear()
        self._AdjuntosRegistro.clear()
        self._RangosMensajes.clear()
        self._TextoMenu = ""
        self._CancelarPulsacionLarga()
        self._InstruccionesChat = ""
        self._Cola.Vaciar()
        self._MensajesEnCurso = 0
        self._LimpiarAdjuntos()
        self._ActualizarCola()
        self._ActualizarBotonInstrucciones()


    def _DesplazarAlFinal(self):
        if self.Transcripcion is None:
            return
        self.Transcripcion.see(tk.END)


    def AgregarTexto(self, Quien, Texto, Razonamiento="", Adjuntos=None):
        if self.Transcripcion is None:
            return
        TextoCrudo = None
        if Quien != "User":
            TextoCrudo = LimpiarEtiquetas(Texto)
            Texto = LimpiarDecorado(TextoCrudo)
        if not (Texto or "").strip():
            return
        Repetir = bool(self._Registro) and self._Registro[-1][0] == Quien
        self._Registro.append((Quien, Texto))
        self._AdjuntosRegistro.append(list(Adjuntos or []))
        if Quien == "User":
            Base, Nombre = "user", EtiquetaUsuario()
        elif Quien == "Venus":
            Base, Nombre = "venus", "Venus"
        else:
            Base, Nombre = "sistema", "Sistema"
        self.Transcripcion.configure(state=tk.NORMAL)
        try:
            Inicio = self.Transcripcion.index("end-1c")
        except tk.TclError:
            Inicio = "1.0"
        if not Repetir:
            self.Transcripcion.insert(tk.END, Nombre + "\n", (Base, f"{Base}_nombre"))
        if Razonamiento:
            Razonamiento = LimpiarDecorado(Razonamiento)
            self.Transcripcion.insert(
                tk.END, "Pensando…\n", (Base, "razonamiento"))
            self.Transcripcion.insert(
                tk.END, Razonamiento[:3000].rstrip() + "\n", (Base, "razonamiento"))
        for Dato in (Adjuntos or []):
            if isinstance(Dato, dict):
                Ruta = Path(Dato.get("r") or Dato.get("ruta")
                            or Dato.get("n") or "")
                Nombre = Dato.get("n") or Ruta.name or "archivo"
                Tipo = Dato.get("t") or Ruta.suffix
                Tamano = Dato.get("s") or 0
            else:
                Ruta = Path(Dato)
                Nombre = Ruta.name
                Tipo = Ruta.suffix
                try:
                    Tamano = Ruta.stat().st_size
                except OSError:
                    Tamano = 0
            Tarjeta = TarjetaAdjunto(
                self.Transcripcion, Nombre=Nombre, Ruta=Ruta,
                Tipo=Tipo, Tamano=Tamano)
            self.Transcripcion.window_create(tk.END, window=Tarjeta)
            self.Transcripcion.insert(tk.END, "\n")
        try:
            InicioTexto = self.Transcripcion.index("end-1c")
        except tk.TclError:
            InicioTexto = Inicio
        if Quien == "Venus" and TextoCrudo is not None:
            _InsertarFormateado(self.Transcripcion, TextoCrudo, Base)
            self.Transcripcion.insert(tk.END, "\n\n", (Base, "gap"))
        else:
            self.Transcripcion.insert(tk.END, Texto.rstrip() + "\n\n",
                                      (Base, "gap"))
        try:
            Fin = self.Transcripcion.index("end-1c")
        except tk.TclError:
            Fin = Inicio
        self.Transcripcion.configure(state=tk.DISABLED)
        if Fin != Inicio:
            self._RangosMensajes.append({
                "quien": Quien,
                "texto": Texto,
                "inicio": Inicio,
                "inicio_texto": InicioTexto,
                "fin": Fin,
            })
        self._DesplazarAlFinal()


    def _CopiarAlPortapapeles(self, Texto):
        if not Texto:
            return
        Ventana = self.VentanaMemoriza
        if Ventana is None:
            return
        try:
            Ventana.clipboard_clear()
            Ventana.clipboard_append(Texto)
            Ventana.update_idletasks()
        except tk.TclError:
            logging.exception("No se pudo copiar al portapapeles")


    def _MenuParaTexto(self, Widget):
        """Opciones del menú contextual del campo de escritura."""
        return [
            ("Pegar", lambda: Widget.event_generate("<<Paste>>")),
            ("Cortar", lambda: Widget.event_generate("<<Cut>>")),
            ("Copiar", lambda: Widget.event_generate("<<Copy>>")),
            None,
            ("Seleccionar todo",
             lambda: Widget.event_generate("<<SelectAll>>")),
        ]

    def _MostrarMenuTexto(self, Evento, Items):
        MenuContexto(self.VentanaMemoriza, Items,
                     Evento.x_root, Evento.y_root)
        return "break"

    def _PrepararMenuEntrada(self):
        Items = self._MenuParaTexto(self.CampoEntrada)
        for Secuencia in ("<ButtonRelease-3>", "<ButtonRelease-2>"):
            self.CampoEntrada.bind(
                Secuencia, lambda E, I=Items: self._MostrarMenuTexto(E, I))
        instalar_destino(self.CampoEntrada)


    # ------------------------------------------------------------------
    # Voz (lectura de las respuestas en todos los modos)
    # ------------------------------------------------------------------
    def _IniciarVoz(self):
        self.Voz = Voz()
        try:
            self.VozActiva = (self.BaseDatos.LeerAjuste("voz_activa") or "1") != "0"
            Velocidad = int(self.BaseDatos.LeerAjuste("voz_velocidad")
                            or VEL_DEF)
        except Exception:
            self.VozActiva = True
            Velocidad = VEL_DEF
        Idioma = (self.BaseDatos.LeerAjuste("voz_idioma") or "es").lower()
        self.Voz.Velocidad = max(VEL_MIN, min(VEL_MAX, Velocidad))
        self.Voz.Idioma = "en" if Idioma.startswith("en") else "es"
        self.Voz.configurar(self.Voz.Velocidad, self.Voz.Idioma)
        self._AvisoVozVisto = False

    def _GuardarAjusteVoz(self, Clave, Valor):
        try:
            if self.BaseDatos is not None:
                self.BaseDatos.GuardarAjuste(Clave, str(Valor))
        except Exception:
            logging.exception("No se pudo guardar el ajuste de voz %s", Clave)

    def _PintarBotonVoz(self):
        Boton = getattr(self, "BotonVoz", None)
        if Boton is None:
            return
        Pal = tokens.Paleta()
        try:
            if self.VozActiva:
                Boton.configure(text="● voz activada", bg=Pal["oro"],
                                fg=Pal["oscuro"])
            else:
                Boton.configure(text="○ voz apagada",
                                bg=Pal["superficie"], fg=Pal["bajo"])
        except tk.TclError:
            pass

    # ------------------------------------------------------------------
    # Instrucciones del chat (una por conversación)
    # ------------------------------------------------------------------
    def _EditarInstrucciones(self):
        """Abre el editor de instrucciones de ESTE chat."""
        Ventana = tk.Toplevel(self.VentanaMemoriza)
        Ventana.title("Instrucciones de este chat")
        Ventana.configure(bg=Fondo)
        Ventana.transient(self.VentanaMemoriza)
        Marco = tk.Frame(Ventana, bg=Fondo)
        Marco.pack(fill=tk.BOTH, expand=True, padx=14, pady=12)
        tk.Label(
            Marco,
            text="Instrucciones para la IA en este chat (solo este chat):",
            bg=Fondo, fg=ColorTexto, font=(FuenteLectura, 10),
        ).pack(anchor="w")

        # Fila de plantillas: elegir una guardada, guardar la actual o borrar.
        FilaPlantillas = tk.Frame(Marco, bg=Fondo)
        FilaPlantillas.pack(fill=tk.X, pady=(8, 0))
        tk.Label(
            FilaPlantillas, text="Plantillas:", bg=Fondo, fg=ColorTexto,
            font=(FuenteLectura, 10),
        ).pack(side=tk.LEFT)
        Selector = tk.Button(
            FilaPlantillas, text="usar una guardada…", anchor="w",
            bg=Panel, fg=ColorTexto, activebackground=Panel,
            activeforeground=ColorTexto, relief="flat", bd=0,
            font=(FuenteLectura, 10), padx=10, pady=2, cursor="hand2",
            command=lambda: AbrirPlantillas(),
        )
        Selector.pack(side=tk.LEFT, padx=(8, 4))

        Caja = tk.Text(
            Marco, width=62, height=10, wrap="word", undo=True,
            bg=Panel, fg=ColorTexto, insertbackground=ColorTexto,
            relief="flat", font=(FuenteMono, 9),
        )
        Caja.pack(fill=tk.BOTH, expand=True, pady=(6, 10))
        Caja.insert("1.0", self._InstruccionesChat)

        def SeleccionarTodo():
            Caja.tag_add("sel", "1.0", "end-1c")
            Caja.mark_set("insert", "1.0")
            Caja.focus_set()

        def CargarTxt():
            from tkinter import filedialog
            Ruta = filedialog.askopenfilename(
                parent=Ventana, title="Cargar instrucciones .txt",
                filetypes=[("Texto", "*.txt"), ("Todos", "*.*")])
            if not Ruta:
                return
            try:
                with open(Ruta, "r", encoding="utf-8") as F:
                    Contenido = F.read()
            except OSError as E:
                messagebox.showerror(
                    "Instrucciones", f"No se pudo leer el archivo:\n{E}",
                    parent=Ventana)
                return
            Caja.delete("1.0", tk.END)
            Caja.insert("1.0", Contenido)
            Caja.focus_set()

        def GuardarTxt():
            from tkinter import filedialog
            Ruta = filedialog.asksaveasfilename(
                parent=Ventana, title="Guardar instrucciones .txt",
                defaultextension=".txt",
                filetypes=[("Texto", "*.txt"), ("Todos", "*.*")])
            if not Ruta:
                return
            try:
                with open(Ruta, "w", encoding="utf-8") as F:
                    F.write(Caja.get("1.0", "end-1c"))
            except OSError as E:
                messagebox.showerror(
                    "Instrucciones", f"No se pudo guardar:\n{E}",
                    parent=Ventana)
                return

        # --- Plantillas: guardar el texto actual y reutilizarlo después ---
        def UsarPlantilla(Nombre):
            Texto = instrucciones.Leer(Nombre)
            if not Texto:
                return
            Caja.delete("1.0", tk.END)
            Caja.insert("1.0", Texto)
            Caja.focus_set()
            instrucciones.MarcarUso(Nombre)
            Selector.configure(text=Nombre)

        def GuardarComo(Parent=None):
            Padre = Parent or Ventana
            Actual = Caja.get("1.0", "end-1c").strip()
            if not Actual:
                messagebox.showinfo(
                    "Instrucciones",
                    "El cuadro está vacío: no hay nada que guardar como "
                    "plantilla.", parent=Padre)
                return
            Nombre = PedirTextoDialogo(
                Padre, "Guardar plantilla",
                "Nombre para reutilizarla en otros chats:",
                Inicial=instrucciones.CrearDesdeTexto(Actual),
                LargoMaximo=instrucciones.LargoMaximoNombre)
            if not Nombre:
                return
            Nombre = instrucciones.LimpiarNombre(Nombre)
            if not Nombre:
                return
            if instrucciones.Existe(Nombre) and not messagebox.askyesno(
                    "Instrucciones",
                    f"Ya existe «{Nombre}». ¿Sobrescribirla?", parent=Padre):
                return
            try:
                instrucciones.Guardar(Nombre, Actual)
            except (ValueError, OSError) as E:
                messagebox.showerror(
                    "Instrucciones", f"No se pudo guardar la plantilla:\n{E}",
                    parent=Padre)
                return
            Selector.configure(text=Nombre)

        def BorrarPlantilla(Nombre, Parent=None):
            Padre = Parent or Ventana
            if not messagebox.askyesno(
                    "Instrucciones", f"¿Borrar la plantilla «{Nombre}»?",
                    parent=Padre):
                return False
            instrucciones.Eliminar(Nombre)
            Selector.configure(text="usar una guardada…")
            return True

        def AbrirPlantillas():
            """Plantillas en una ventana con el mismo estilo del Historial."""
            VentanaPlantillas = tk.Toplevel(Ventana)
            VentanaPlantillas.title("Plantillas de instrucciones")
            VentanaPlantillas.configure(bg=Fondo)
            try:
                VentanaPlantillas.transient(Ventana)
            except tk.TclError:
                pass
            Ancho, Alto = 620, 600
            VentanaPlantillas.geometry(f"{Ancho}x{Alto}")
            VentanaPlantillas.minsize(Ancho, Alto)
            C = Lienzo(VentanaPlantillas, width=Ancho, height=Alto)
            C.pack(fill=tk.BOTH, expand=True)
            Pal = tokens.Paleta()
            Nombres = []
            Seleccion = set()
            TodoActivo = {"valor": False}

            def ReGrabar():
                try:
                    if VentanaPlantillas.winfo_exists():
                        VentanaPlantillas.grab_set()
                except tk.TclError:
                    pass

            def Cerrar():
                try:
                    VentanaPlantillas.grab_release()
                except tk.TclError:
                    pass
                VentanaPlantillas.destroy()
                try:
                    if Ventana.winfo_exists():
                        Ventana.grab_set()
                except tk.TclError:
                    pass

            def Usar(Nombre):
                UsarPlantilla(Nombre)
                Cerrar()
                Caja.focus_set()

            def _PintarTodo():
                C.delete("tpl:todo:chk")
                DibujarCheck(C, 27, 103, TodoActivo["valor"],
                              "tpl:todo:chk", Pal)

            def AlternarTodo(_Evento=None):
                TodoActivo["valor"] = not TodoActivo["valor"]
                if TodoActivo["valor"]:
                    Seleccion.update(Nombres)
                else:
                    Seleccion.clear()
                Recargar()
                return "break"

            def UsarSeleccionada():
                if len(Seleccion) != 1:
                    messagebox.showinfo(
                        "Plantillas",
                        "Marca una sola plantilla para usarla.",
                        parent=VentanaPlantillas)
                    ReGrabar()
                    return
                Usar(next(iter(Seleccion)))

            def Guardar():
                GuardarComo(VentanaPlantillas)
                Recargar()
                ReGrabar()

            def Borrar():
                if not Seleccion:
                    messagebox.showinfo(
                        "Plantillas", "Marca una plantilla para borrarla.",
                        parent=VentanaPlantillas)
                    ReGrabar()
                    return
                NombresSel = sorted(Seleccion)
                if len(NombresSel) == 1:
                    Hecho = BorrarPlantilla(NombresSel[0],
                                            VentanaPlantillas)
                else:
                    if not messagebox.askyesno(
                            "Plantillas",
                            f"¿Borrar {len(NombresSel)} plantillas?",
                            parent=VentanaPlantillas):
                        ReGrabar()
                        return
                    Hecho = False
                    for Nombre in NombresSel:
                        if instrucciones.Eliminar(Nombre):
                            Hecho = True
                    if Hecho:
                        Selector.configure(text="usar una guardada…")
                if Hecho:
                    Seleccion.clear()
                    Recargar()
                ReGrabar()

            def Marcar(Nombre, Activo):
                if Activo:
                    Seleccion.add(Nombre)
                else:
                    Seleccion.discard(Nombre)

            def ClicFila(Nombre, EsCheck):
                if EsCheck:
                    if Nombre in Seleccion:
                        Seleccion.discard(Nombre)
                    else:
                        Seleccion.add(Nombre)
                    Recargar()
                    return "break"
                Usar(Nombre)
                return "break"

            def MenuFila(Nombre, X, Y):
                def UsarEsta():
                    Usar(Nombre)

                def BorrarEsta():
                    Seleccion.clear()
                    Seleccion.add(Nombre)
                    Recargar()
                    Borrar()

                MenuContexto(VentanaPlantillas, [
                    ("Usar", UsarEsta),
                    None,
                    ("Borrar…", BorrarEsta),
                ], X, Y)
                return "break"

            texto(C, 28, 24, "Plantillas", "tituloGrande", Pal["texto"])
            texto(C, 28, 60,
                  "Instrucciones guardadas para reutilizar en tus chats.",
                  "pequeno", Pal["medio"])
            Enlace(C, "Cerrar", 560, 30, Cerrar, Rol="pequeno",
                   Color=Pal["medio"], ColorHover=Pal["oro"],
                   ColorLinea=Pal["oro"], LineaSiempre=False)
            linea(C, 28, 92, 592, 92, Pal["borde"])
            C.create_rectangle(24, 100, 44, 120, fill=Pal["superficie"],
                               outline="", tags=("tpl:todo",))
            DibujarCheck(C, 27, 103, False, "tpl:todo:chk", Pal)
            C.create_text(50, 110, anchor="w", text="Seleccionar todo",
                          fill=Pal["medio"], font=tokens.Fuente("pequeno"),
                          tags=("tpl:todo",))
            Conteo = C.create_text(
                592, 110, anchor="e", text="", fill=Pal["bajo"],
                font=tokens.Fuente("dato"))
            C.tag_bind("tpl:todo", "<Button-1>", AlternarTodo)
            C.tag_bind("tpl:todo:chk", "<Button-1>", AlternarTodo)
            C.tag_bind("tpl:todo", "<Enter>",
                       lambda E: C.configure(cursor="hand2"))
            C.tag_bind("tpl:todo", "<Leave>",
                       lambda E: C.configure(cursor=""))

            MarcoLista = tk.Frame(VentanaPlantillas, bg=Pal["fondo"])
            C.create_window(28, 130, window=MarcoLista, anchor="nw",
                            width=564, height=380)
            Lista = tk.Canvas(MarcoLista, bg=Pal["fondo"],
                              highlightthickness=0, bd=0, cursor="hand2")
            Barra = tk.Scrollbar(MarcoLista, orient="vertical",
                                 command=Lista.yview)
            Lista.configure(yscrollcommand=Barra.set)
            Barra.pack(side=tk.RIGHT, fill=tk.Y)
            Lista.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
            AnchoFila = 540

            def _Rueda(Evento):
                if getattr(Evento, "num", None) == 4:
                    Lista.yview_scroll(-3, "units")
                elif getattr(Evento, "num", None) == 5:
                    Lista.yview_scroll(3, "units")
                elif getattr(Evento, "delta", 0):
                    Lista.yview_scroll(-3 if Evento.delta > 0 else 3, "units")
                return "break"

            Lista.bind("<Button-4>", _Rueda)
            Lista.bind("<Button-5>", _Rueda)
            Lista.bind("<MouseWheel>", _Rueda)

            def Recargar():
                Lista.delete("all")
                Nombres[:] = instrucciones.Listar()
                Seleccion.intersection_update(Nombres)
                TodoActivo["valor"] = bool(Nombres) and all(
                    Nombre in Seleccion for Nombre in Nombres)
                _PintarTodo()
                if not Nombres:
                    C.itemconfigure(Conteo, text="")
                    Lista.create_text(
                        AnchoFila // 2, 170,
                        text="Usa «Guardar como…» para crear la primera.",
                        fill=Pal["bajo"], font=tokens.Fuente("pequeno"))
                    Lista.configure(scrollregion=(0, 0, AnchoFila, 380))
                    return
                C.itemconfigure(
                    Conteo,
                    text=f"{len(Nombres)} guardada"
                         f"{'s' if len(Nombres) != 1 else ''}")
                Y = 8
                for Indice, Nombre in enumerate(Nombres):
                    Activo = Nombre in Seleccion
                    Tag = f"tpl:{Indice}"
                    Lista.create_rectangle(
                        0, Y, AnchoFila, Y + 42,
                        fill=Pal["superficie"],
                        outline=Pal["oro"] if Activo else Pal["borde"],
                        width=1, tags=(Tag,))
                    DibujarCheck(Lista, 14, Y + 13, Activo,
                                  f"{Tag}:chk", Pal)
                    NombreCorto = tokens.Recortar(
                        Lista, Nombre, 440, "cuerpoFuerte")
                    Lista.create_text(
                        38, Y + 21, anchor="w", text=NombreCorto,
                        fill=Pal["texto"],
                        font=tokens.Fuente("cuerpoFuerte"), tags=(Tag,))
                    Lista.create_text(
                        AnchoFila - 14, Y + 21, anchor="e", text="Usar",
                        fill=Pal["oro"], font=tokens.Fuente("dato"),
                        tags=(Tag,))
                    Y += 48
                Lista.configure(scrollregion=(0, 0, AnchoFila, Y + 8))

            ArrastreSeleccionCanvas(
                Lista,
                Filas=lambda: [(Nombre, 8 + Indice * 48, 42)
                               for Indice, Nombre in enumerate(Nombres)],
                Valor=lambda Nombre: Nombre in Seleccion,
                AlMarcar=Marcar,
                AlRefrescar=Recargar,
                AlClick=ClicFila,
                CheckboxX=34,
                AlMenuDer=MenuFila,
            )

            BotonCanvas(C, "Usar", 28, 532, 110, 38,
                        UsarSeleccionada, Variante="primario")
            BotonCanvas(C, "Guardar como…", 150, 532, 170, 38,
                        Guardar, Variante="secundario")
            BotonCanvas(C, "Borrar", 332, 532, 110, 38,
                        Borrar, Variante="secundario")
            BotonCanvas(C, "Cerrar", 454, 532, 110, 38,
                        Cerrar, Variante="secundario")

            VentanaPlantillas.bind("<Escape>", lambda E: Cerrar())
            VentanaPlantillas.protocol("WM_DELETE_WINDOW", Cerrar)
            Recargar()
            VentanaPlantillas.update_idletasks()
            X = Ventana.winfo_rootx() + max(
                0, (Ventana.winfo_width() - Ancho) // 2)
            Y = Ventana.winfo_rooty() + max(
                0, (Ventana.winfo_height() - Alto) // 2)
            VentanaPlantillas.geometry(f"{Ancho}x{Alto}+{X}+{Y}")
            try:
                VentanaPlantillas.update()
                VentanaPlantillas.grab_set()
            except tk.TclError:
                pass
            C.focus_set()

        tk.Button(FilaPlantillas, text="Guardar como…",
                  command=GuardarComo).pack(side=tk.RIGHT)

        Menu = tk.Menu(Ventana, tearoff=0)
        Menu.add_command(label="Deshacer",
                         command=lambda: Caja.event_generate("<<Undo>>"))
        Menu.add_command(label="Rehacer",
                         command=lambda: Caja.event_generate("<<Redo>>"))
        Menu.add_separator()
        Menu.add_command(label="Cortar",
                         command=lambda: Caja.event_generate("<<Cut>>"))
        Menu.add_command(label="Copiar",
                         command=lambda: Caja.event_generate("<<Copy>>"))
        Menu.add_command(label="Pegar",
                         command=lambda: Caja.event_generate("<<Paste>>"))
        Menu.add_separator()
        Menu.add_command(label="Seleccionar todo", command=SeleccionarTodo)
        Menu.add_command(label="Borrar",
                         command=lambda: Caja.delete("1.0", tk.END))
        Menu.add_separator()
        Menu.add_command(label="Cargar .txt…", command=CargarTxt)
        Menu.add_command(label="Guardar .txt…", command=GuardarTxt)

        def MostrarMenu(Evento):
            try:
                Menu.tk_popup(Evento.x_root, Evento.y_root)
            finally:
                Menu.grab_release()
            return "break"

        Caja.bind("<Button-3>", MostrarMenu)
        Caja.bind("<Control-a>", lambda E: (SeleccionarTodo(), "break")[1])
        Caja.bind("<Control-z>",
                  lambda E: (Caja.event_generate("<<Undo>>"), "break")[1])
        Caja.bind("<Control-Z>",
                  lambda E: (Caja.event_generate("<<Redo>>"), "break")[1])

        Fila = tk.Frame(Marco, bg=Fondo)
        Fila.pack(fill=tk.X)

        def Guardar():
            self._InstruccionesChat = Caja.get("1.0", "end-1c").strip()
            self._PersistirInstrucciones()
            self._ActualizarBotonInstrucciones()
            Ventana.destroy()

        tk.Button(Fila, text="Guardar", command=Guardar).pack(
            side=tk.RIGHT, padx=(8, 0))
        tk.Button(Fila, text="Cancelar", command=Ventana.destroy).pack(
            side=tk.RIGHT)
        Ventana.bind("<Escape>", lambda E: Ventana.destroy())
        Ventana.update_idletasks()
        Ancho, Alto = 600, 420
        X = self.VentanaMemoriza.winfo_rootx() + max(
            0, (self.VentanaMemoriza.winfo_width() - Ancho) // 2)
        Y = self.VentanaMemoriza.winfo_rooty() + max(
            0, (self.VentanaMemoriza.winfo_height() - Alto) // 2)
        Ventana.geometry(f"{Ancho}x{Alto}+{X}+{Y}")
        try:
            Ventana.update()
            Ventana.grab_set()
        except tk.TclError:
            pass
        Caja.focus_set()

    def _PersistirInstrucciones(self):
        if self.BaseDatos is None:
            return
        if self._IdConversacion is None:
            # Si el chat aún no tiene fila, se crea ahora (si hay contenido)
            # para no perder las instrucciones al cerrar.
            self.GuardarConversacionAutomatica()
        if self._IdConversacion is None:
            return
        try:
            self.BaseDatos.GuardarAjuste(
                f"instrucciones_chat:{self._IdConversacion}",
                self._InstruccionesChat or "")
        except Exception:
            logging.exception("No se guardaron las instrucciones del chat")
        self._PersistirMemoria()

    def _ActualizarBotonInstrucciones(self):
        Barra = getattr(self, "BarraVoz", None)
        if Barra is None:
            return
        try:
            Barra.marcar_instrucciones(
                bool((self._InstruccionesChat or "").strip()))
        except tk.TclError:
            pass

    # ------------------------------------------------------------------
    # Plantillas de instrucciones (usar rápido desde la barra)
    # ------------------------------------------------------------------
    def _MenuPlantillas(self, Evento=None):
        """Desplegable junto a «instrucciones» con las plantillas guardadas."""
        Nombres = instrucciones.Listar()
        Menu = tk.Menu(self.VentanaMemoriza, tearoff=0)
        if Nombres:
            for Nombre in Nombres:
                Menu.add_command(
                    label=Nombre,
                    command=lambda N=Nombre: self._AplicarPlantilla(N))
            Menu.add_separator()
        else:
            Menu.add_command(label="(no hay plantillas guardadas)",
                             state="disabled")
            Menu.add_separator()
        Menu.add_command(label="Guardar las instrucciones de este chat…",
                         command=self._GuardarInstruccionesComoPlantilla)
        Menu.add_command(label="Editar instrucciones…",
                         command=self._EditarInstrucciones)
        try:
            if Evento is not None:
                Menu.tk_popup(Evento.x_root, Evento.y_root)
            else:
                Menu.tk_popup(
                    self.VentanaMemoriza.winfo_pointerx(),
                    self.VentanaMemoriza.winfo_pointery())
        finally:
            Menu.grab_release()
        return "break"

    def _AplicarPlantilla(self, Nombre):
        """Pone la plantilla en ESTE chat, sin abrir ningún diálogo."""
        Texto = instrucciones.Leer(Nombre)
        if not Texto.strip():
            return "break"
        self._InstruccionesChat = Texto
        self._PersistirInstrucciones()
        self._ActualizarBotonInstrucciones()
        instrucciones.MarcarUso(Nombre)
        self.AgregarTexto("Sistema", f"Instrucciones aplicadas: {Nombre}")
        return "break"

    def _GuardarInstruccionesComoPlantilla(self):
        """Guarda las instrucciones actuales del chat como plantilla."""
        Actual = (self._InstruccionesChat or "").strip()
        if not Actual:
            messagebox.showinfo(
                "Instrucciones",
                "Este chat no tiene instrucciones. Escríbelas primero en "
                "«instrucciones».", parent=self.VentanaMemoriza)
            return
        Nombre = PedirTextoDialogo(
            self.VentanaMemoriza, "Guardar plantilla",
            "Nombre para reutilizarla en otros chats:",
            Inicial=instrucciones.CrearDesdeTexto(Actual),
            LargoMaximo=instrucciones.LargoMaximoNombre)
        if not Nombre:
            return
        Nombre = instrucciones.LimpiarNombre(Nombre)
        if not Nombre:
            return
        if instrucciones.Existe(Nombre) and not messagebox.askyesno(
                "Instrucciones",
                f"Ya existe «{Nombre}». ¿Sobrescribirla?",
                parent=self.VentanaMemoriza):
            return
        try:
            instrucciones.Guardar(Nombre, Actual)
        except (ValueError, OSError) as E:
            messagebox.showerror(
                "Instrucciones", f"No se pudo guardar la plantilla:\n{E}",
                parent=self.VentanaMemoriza)
            return
        self.AgregarTexto("Sistema", f"Plantilla guardada: {Nombre}")

    def _AlternarVoz(self):
        self.VozActiva = not self.VozActiva
        self._GuardarAjusteVoz("voz_activa", "1" if self.VozActiva else "0")
        self._PintarBotonVoz()
        Barra = getattr(self, "BarraVoz", None)
        if Barra is not None:
            Barra.actualizar(Activa=self.VozActiva)
        if not self.VozActiva and self.Voz is not None:
            self.Voz.callar()
        if (self.VozActiva and self.Voz is not None
                and self.Voz.Disponible is False):
            self._AvisarSinVoz()

    def _CambiarVelocidadVoz(self, Valor):
        Valor = max(VEL_MIN, min(VEL_MAX, int(Valor)))
        if self.Voz is not None:
            self.Voz.configurar(Valor, None)
        Barra = getattr(self, "BarraVoz", None)
        if Barra is not None and Barra.Velocidad != Valor:
            Barra.actualizar(Velocidad=Valor)
        if self._TareaGuardarVelocidad is not None:
            try:
                self.VentanaMemoriza.after_cancel(self._TareaGuardarVelocidad)
            except tk.TclError:
                pass
        self._TareaGuardarVelocidad = self.VentanaMemoriza.after(
            500, lambda V=Valor: self._GuardarVelocidadVoz(V))

    def _GuardarVelocidadVoz(self, Valor):
        self._TareaGuardarVelocidad = None
        if self.Voz is not None:
            self.Voz.Velocidad = Valor
        self._GuardarAjusteVoz("voz_velocidad", Valor)

    def _CambiarIdiomaVoz(self, Idioma):
        Idioma = "en" if str(Idioma).lower().startswith("en") else "es"
        if self.Voz is not None:
            self.Voz.configurar(None, Idioma)
        Barra = getattr(self, "BarraVoz", None)
        if Barra is not None and Barra.Idioma != Idioma:
            Barra.actualizar(Idioma=Idioma)
        self._GuardarAjusteVoz("voz_idioma", Idioma)

    def _AvisarSinVoz(self):
        if self._AvisoVozVisto or self.VentanaMemoriza is None:
            return
        self._AvisoVozVisto = True
        self.AgregarTexto("Sistema", MENSAJE_SIN_VOZ)

    def _LeerTexto(self, Texto, Interrumpir=False):
        Texto = (Texto or "").strip()
        if not Texto or self.Voz is None:
            return
        if self.Voz.Disponible is False:
            self._AvisarSinVoz()
            return
        if Interrumpir:
            self.Voz.callar()
        self.Voz.decir(Texto)

    def _LeerRespuesta(self, Texto):
        if not self.VozActiva:
            return
        self._LeerTexto(Texto)

    def _AlDestruirVentanaChat(self, Evento=None):
        """Si cierran la app con la consola abierta, silencia la voz."""
        if Evento is not None and getattr(
                Evento, "widget", None) is not self.VentanaMemoriza:
            return
        Voz = self.Voz
        self.Voz = None
        if Voz is not None:
            Voz.cerrar()


    # ------------------------------------------------------------------
    # Selección de mensajes y menú contextual
    # ------------------------------------------------------------------
    def _PrepararMenuMensaje(self):
        # Clic derecho: al arrastrar selecciona; si no se mueve, abre el menú.
        self.Transcripcion.bind("<Button-3>", self._IniciarDerMensaje, add="+")
        self.Transcripcion.bind("<B3-Motion>", self._MoverDerMensaje, add="+")
        self.Transcripcion.bind("<ButtonRelease-3>",
                                self._SoltarDerMensaje, add="+")
        self.Transcripcion.bind("<ButtonRelease-2>",
                                self._MostrarMenuMensaje, add="+")
        self.Transcripcion.bind("<Control-ButtonRelease-1>",
                                self._MostrarMenuMensaje, add="+")
        # Mantener pulsado (clic largo) = seleccionar y abrir el menú.
        self.Transcripcion.bind("<Button-1>", self._IniciarPulsacionLarga,
                                add="+")
        self.Transcripcion.bind("<B1-Motion>", self._MoverPulsacionLarga,
                                add="+")
        self.Transcripcion.bind("<ButtonRelease-1>", self._ClicMensaje, add="+")
        self.Transcripcion.bind("<Control-c>", self._CopiarSeleccionEvento)
        self.Transcripcion.bind("<Control-a>", self._SeleccionarTodoChat)
        # Permitir arrastrar un mensaje seleccionado hacia otros campos.
        instalar_arrastre_origen(self.Transcripcion)

    def _SeleccionarTodoChat(self, _Evento=None):
        """Ctrl+A en la consola: selecciona toda la conversación."""
        try:
            self.Transcripcion.tag_remove("sel", "1.0", "end")
            self.Transcripcion.tag_add("sel", "1.0", "end-1c")
        except tk.TclError:
            pass
        return "break"

    def _MensajeEnIndice(self, Indice):
        for Rango in reversed(self._RangosMensajes):
            try:
                if (self.Transcripcion.compare(Indice, ">=", Rango["inicio"])
                        and self.Transcripcion.compare(
                            Indice, "<", Rango["fin"])):
                    return Rango
            except tk.TclError:
                continue
        return None

    def _MensajeEnPunto(self, X, Y):
        try:
            Indice = self.Transcripcion.index(f"@{int(X)},{int(Y)}")
        except tk.TclError:
            return None
        return self._MensajeEnIndice(Indice)

    def _MensajeBajoCursor(self, Evento):
        return self._MensajeEnPunto(Evento.x, Evento.y)

    # -- Pulsación larga: mantén pulsado un mensaje y se abre su menú ------
    def _CancelarPulsacionLarga(self):
        Id = getattr(self, "_IdPulsacionLarga", None)
        self._IdPulsacionLarga = None
        if Id is None or self.Transcripcion is None:
            return
        try:
            self.Transcripcion.after_cancel(Id)
        except tk.TclError:
            pass

    def _IniciarPulsacionLarga(self, Evento):
        self._CancelarPulsacionLarga()
        self._PulsacionLargaHecha = False
        self._PuntoPulsacion = (Evento.x, Evento.y)
        try:
            self._IdPulsacionLarga = self.Transcripcion.after(
                MsPulsacionLarga, self._PulsacionLarga)
        except tk.TclError:
            self._IdPulsacionLarga = None

    def _MoverPulsacionLarga(self, Evento):
        X0, Y0 = self._PuntoPulsacion
        Movido = (abs(Evento.x - X0) > PxPulsacionLarga
                  or abs(Evento.y - Y0) > PxPulsacionLarga)
        if self._IdPulsacionLarga is None:
            if not self._PulsacionLargaHecha:
                return None
            if Movido:
                # Ya estaba seleccionado: si arrastra de verdad, gana la
                # selección normal de texto y no se abre el menú.
                self._PulsacionLargaHecha = False
                return None
            # Pequeños temblores del dedo/ratón: conservar el mensaje entero.
            return "break"
        if Movido:
            self._CancelarPulsacionLarga()
        return None

    def _PulsacionLarga(self):
        self._IdPulsacionLarga = None
        if self.Transcripcion is None:
            return
        try:
            if not self.Transcripcion.winfo_exists():
                return
        except tk.TclError:
            return
        Rango = self._MensajeEnPunto(*self._PuntoPulsacion)
        if Rango is None:
            return
        self._SeleccionarRango(Rango)
        self._TextoMenu = str(Rango.get("texto") or "").strip()
        self._PulsacionLargaHecha = bool(self._TextoMenu)

    def _AbrirMenuTexto(self, Texto, X, Y):
        self._TextoMenu = (Texto or "").strip()
        if not self._TextoMenu:
            return
        MenuContexto(self.VentanaMemoriza, [
            ("Copiar", self._MenuCopiar),
            ("Leer", self._MenuLeer),
            ("Explicar", self._MenuExplicar),
            ("Resumir", self._MenuResumir),
            None,
            ("Copiar chat", self._MenuCopiarChat),
        ], X, Y)

    # -- Clic derecho + arrastre sobre los mensajes ----------------------
    def _IniciarDerMensaje(self, Evento):
        self._ArrastreDerecha = False
        self._PuntoDerecha = (Evento.x, Evento.y)
        try:
            self._AnclaDerecha = self.Transcripcion.index(
                f"@{Evento.x},{Evento.y}")
        except tk.TclError:
            self._AnclaDerecha = None
        return None

    def _MoverDerMensaje(self, Evento):
        if self._AnclaDerecha is None:
            return None
        X0, Y0 = self._PuntoDerecha
        if (abs(Evento.x - X0) > 4 or abs(Evento.y - Y0) > 4):
            self._ArrastreDerecha = True
        if not self._ArrastreDerecha:
            return None
        try:
            Actual = self.Transcripcion.index(f"@{Evento.x},{Evento.y}")
            self.Transcripcion.tag_remove("sel", "1.0", "end")
            self.Transcripcion.tag_add("sel", self._AnclaDerecha, Actual)
        except tk.TclError:
            pass
        return "break"

    def _SoltarDerMensaje(self, Evento):
        if self._ArrastreDerecha:
            self._ArrastreDerecha = False
            self._AnclaDerecha = None
            return "break"
        self._AnclaDerecha = None
        return self._MostrarMenuMensaje(Evento)

    def _HaySeleccion(self):
        try:
            return bool(self.Transcripcion.tag_ranges("sel"))
        except tk.TclError:
            return False

    def _SeleccionarRango(self, Rango):
        try:
            self.Transcripcion.tag_remove("sel", "1.0", "end")
            self.Transcripcion.tag_add(
                "sel", Rango.get("inicio_texto", Rango["inicio"]),
                Rango["fin"])
        except tk.TclError:
            pass

    def _TextoSeleccionado(self):
        try:
            if self.Transcripcion.tag_ranges("sel"):
                return self.Transcripcion.get(
                    "sel.first", "sel.last").strip()
        except tk.TclError:
            pass
        return ""

    def _ClicMensaje(self, Evento):
        """Clic: selecciona el mensaje. Pulsación larga: además abre el menú."""
        self._CancelarPulsacionLarga()
        Larga = self._PulsacionLargaHecha
        self._PulsacionLargaHecha = False
        if Larga:
            self._AbrirMenuTexto(self._TextoMenu, Evento.x_root,
                                 Evento.y_root)
            return None
        if self._HaySeleccion():
            return None
        Rango = self._MensajeBajoCursor(Evento)
        if Rango is not None:
            self._SeleccionarRango(Rango)
        return None

    def _CopiarSeleccionEvento(self, _Evento=None):
        Texto = self._TextoSeleccionado()
        if Texto:
            self._CopiarAlPortapapeles(Texto)
        return "break"

    def _MostrarMenuMensaje(self, Evento):
        Rango = self._MensajeBajoCursor(Evento)
        Texto = self._TextoSeleccionado()
        if not Texto:
            if Rango is None:
                return "break"
            self._SeleccionarRango(Rango)
            Texto = str(Rango.get("texto") or "").strip()
        self._AbrirMenuTexto(Texto, Evento.x_root, Evento.y_root)
        return "break"

    def _MenuCopiar(self):
        Texto = (self._TextoMenu or "").strip()
        if Texto:
            self._CopiarAlPortapapeles(Texto)

    def _MenuLeer(self):
        Texto = (self._TextoMenu or "").strip()
        if Texto:
            self._LeerTexto(Texto, Interrumpir=True)

    def _MenuExplicar(self):
        Texto = (self._TextoMenu or "").strip()
        if Texto:
            self._UsarExplicar(Texto=Texto)

    def _MenuResumir(self):
        Texto = (self._TextoMenu or "").strip()
        if Texto:
            self._UsarResumir(Texto=Texto)

    def _MenuCopiarChat(self):
        self.CopiarChat()


    def CopiarChat(self):
        Texto = self._TextoHistorial().rstrip()
        if not Texto:
            messagebox.showinfo("Venus", "No hay ningún mensaje para copiar.",
                                parent=self.VentanaMemoriza)
            return
        self._CopiarAlPortapapeles(Texto)
        self.AgregarTexto("Sistema", "Chat copiado al portapapeles.")

    @staticmethod
    def _DatoAdjunto(Dato):
        if isinstance(Dato, dict):
            return dict(Dato)
        Ruta = Path(Dato)
        try:
            Rel = Ruta.relative_to(RutaManuales).as_posix()
        except ValueError:
            Rel = str(Ruta)
        try:
            Tamano = Ruta.stat().st_size
        except OSError:
            Tamano = 0
        return {"n": Ruta.name, "t": Ruta.suffix, "s": Tamano, "r": Rel}

    def _TextoHistorial(self, ConAdjuntos=False):
        Partes = []
        for Indice, (Quien, Texto) in enumerate(self._Registro):
            Partes.append(f"{Quien}: {Texto}")
            if ConAdjuntos and Indice < len(self._AdjuntosRegistro):
                for Dato in self._AdjuntosRegistro[Indice]:
                    Datos = self._DatoAdjunto(Dato)
                    if not Datos.get("n"):
                        continue
                    Partes.append("[[VENUS_ADJUNTO:"
                                  + json.dumps(Datos, ensure_ascii=False)
                                  + "]]")
        return "\n\n".join(Partes) + ("\n\n" if Partes else "")

    def _InsertarHistorialGuardado(self, Contenido):
        Turnos = ParsearHistorial(Contenido)
        if not Turnos:
            if Contenido.strip():
                self.AgregarTexto("Sistema", Contenido.strip())
            return
        for Turno in Turnos:
            Quien = "User" if Turno["role"] == "user" else "Venus"
            Adjuntos = self._ResolverAdjuntos(Turno.get("adjuntos"))
            self.AgregarTexto(Quien, Turno["content"], Adjuntos=Adjuntos)

    def _ResolverAdjuntos(self, Datos):
        Resultado = []
        for Dato in Datos or []:
            if not isinstance(Dato, dict):
                continue
            Rel = str(Dato.get("r") or Dato.get("n") or "")
            Ruta = Path(Rel)
            if not Ruta.is_absolute():
                Ruta = Path(RutaManuales) / Ruta
            Resultado.append({
                "n": Dato.get("n") or Ruta.name,
                "t": Dato.get("t") or Ruta.suffix,
                "s": Dato.get("s") or 0,
                "r": str(Ruta),
            })
        return Resultado

    @staticmethod
    def _SepararRespuestaCalendario(Respuesta, ConCalendario, EsAviso, Modo):
        """Procesa el bloque de acciones solo en respuestas de calendario."""
        if not (ConCalendario and not EsAviso
                and Modo in ("normal", "profesor")
                and isinstance(Respuesta, str) and Respuesta.strip()):
            return Respuesta, [], ""
        Limpio, Acciones, Error = SepararAcciones(Respuesta)
        if not Limpio.strip():
            if Acciones:
                Limpio = "Preparé estos cambios para tu calendario:"
            elif Error:
                Limpio = "No pude interpretar la propuesta de cambio."
            else:
                Limpio = "No hay cambios para aplicar."
        return Limpio, Acciones, Error

    def _ContextoCalendario(self):
        try:
            return ConstruirContextoCalendario()
        except Exception:
            logging.exception("No se pudo preparar el contexto del calendario")
            return (
                "[CALENDARIO — CONTEXTO AUTOMÁTICO]\n"
                "No se pudo leer el calendario.\n"
                "No inventes eventos. Si te preguntan por su calendario, "
                "informa que no pudiste consultarlo.\n"
                "[/CALENDARIO]"
            )

    def _PreguntaConCalendario(self, PreguntaIA, Modo, Especial,
                               UsarTerminal):
        """Añade el calendario solo al prompt que va a la IA.

        Se llama después de clasificar la tarea: el bloque no influye en si
        la pregunta va al terminal, al agente o al chat normal. No se muestra
        en la burbuja ni se guarda en el historial visible.
        """
        if Especial or UsarTerminal or Modo not in ("normal", "profesor"):
            return PreguntaIA
        Contexto = self._ContextoCalendario()
        if not Contexto:
            return PreguntaIA
        return PreguntaIA.rstrip() + "\n\n" + Contexto

    def _ReglasCalendario(self, Modo, Especial, UsarTerminal):
        """Reglas confiables de calendario; solo en los modos que lo reciben."""
        if (Especial or UsarTerminal or Modo not in ("normal", "profesor")):
            return ""
        try:
            return ConstruirReglasCalendario()
        except Exception:
            logging.exception("No se pudieron preparar las reglas del calendario")
            return ""

    def Enviar(self, Texto=None, TextoIA=None, Visible=None, SoloP=False,
               Adjuntos=None):
        EsBoton = Texto is not None
        if not EsBoton and self._PlaceholderActivo:
            return
        Pregunta = (str(Texto).strip() if EsBoton
                    else self.CampoEntrada.get("1.0", "end-1c").strip())
        if not Pregunta:
            return
        AdjuntosEnvio = [Path(A) for A in (
            Adjuntos if Adjuntos is not None else self._AdjuntosManuales)]
        if self.Voz is not None:
            # Si estaba leyendo la respuesta anterior, deja de hablar.
            self.Voz.callar()
        Aviso = self._AvisoFaltanIAs()
        if Aviso:
            messagebox.showwarning("Venus", Aviso, parent=self.VentanaMemoriza)
            return
        SinChat = self._PWebSinChat()
        if SinChat is not None:
            if not self._PedirNombreChat(SinChat):
                return
        if str(self.BotonEnviar["state"]) == "disabled":
            self._EncolarPeticion(Pregunta, TextoIA, Visible,
                                  Limpiar=not EsBoton, SoloP=SoloP,
                                  Adjuntos=AdjuntosEnvio)
            return
        # Si es un seguimiento de lo que hizo el agente, P recibe el resumen
        # de esa ejecución; si no, no tendría ni idea de qué responder.
        ContinuarAgente = self._ContinuaAgenteVenus(Pregunta)
        if (TextoIA is None and self.Modo == "venus" and self._UltimoAgente
                and not self._PareceTareaDeEquipo(Pregunta)
                and not self._PareceTareaDeTerminal(Pregunta)
                and not ContinuarAgente):
            TextoIA = ("[ÚLTIMA EJECUCIÓN DEL AGENTE]\n"
                       + self._UltimoAgente
                       + "\n\n[PREGUNTA DEL USUARIO]\n" + Pregunta)
            Visible = Pregunta
        if (TextoIA is None and self.Modo in ("normal", "profesor")
                and self._PareceSeguimientoTerminal(Pregunta)
                and not self._PareceTareaDeTerminal(Pregunta)):
            TextoIA = ("[ACTIVIDAD RECIENTE DE LA TERMINAL]\n"
                       + "\n".join(self._RegistroTerminal[-8:])
                       + "\n\n[PREGUNTA DEL USUARIO]\n" + Pregunta
                       + "\n\nResponde con base en esos comandos y su "
                       "salida; no afirmes nada que no esté ahí.")
            Visible = Pregunta
        PreguntaUsuario = Visible or Pregunta
        PreguntaIA = TextoIA or Pregunta
        if AdjuntosEnvio:
            try:
                ContextoManual = TextoManuales(AdjuntosEnvio)
                if ContextoManual:
                    PreguntaIA += ("\n\n[MANUALES ADJUNTOS]\n"
                                   + ContextoManual)
            except Exception:
                logging.exception("No se pudo leer el manual adjunto")
        Especial = TextoIA is not None
        EsTerminal = (not Especial and (
            self._PareceTareaDeTerminal(PreguntaIA)
            or (bool((self._InstruccionesChat or "").strip())
                and self.TerminalActiva
                and self.Modo in ("normal", "profesor"))
            or (self.Modo in ("normal", "profesor")
                and self._ContinuaTareaTerminal(PreguntaIA))))
        EsVisual = (not Especial and self._PareceTareaVisual(PreguntaIA))
        UsarTerminal = (not Especial and self.TerminalActiva and EsTerminal
                        and self.Modo in ("normal", "profesor"))
        # En Venus no decide el clasificador: el agente recibe visión y
        # terminal y la IA elige. Las tareas de acción pasan al agente.
        UsarAgente = (not Especial and self.Modo == "venus"
                      and not UsarTerminal
                      and (EsTerminal or EsVisual
                           or self._PareceTareaDeEquipo(PreguntaIA)
                           or ContinuarAgente))
        # Permiso de pantalla perezoso: el agente pide visión solo si la IA
        # responde {"accion":"pedir_vision"} o intenta usar el ratón.
        if not EsBoton:
            self.CampoEntrada.delete("1.0", tk.END)
            self._AjustarAlturaEntrada()
            if self.VentanaMemoriza.focus_get() is not self.CampoEntrada:
                self._MostrarPlaceholder()
        self.AgregarTexto("User", PreguntaUsuario, Adjuntos=AdjuntosEnvio)
        if AdjuntosEnvio:
            self._LimpiarAdjuntos()
        self._MensajesEnCurso = 1
        self._ActualizarCadena()
        try:
            self.GuardarConversacionAutomatica()
        except Exception:
            logging.exception("No se pudo guardar la conversación al enviar")
        self._Solicitud += 1
        Solicitud = self._Solicitud
        # Evento propio de esta tarea: al redirigir, la tarea vieja conserva
        # su evento cancelado y la nueva no se ve afectada.
        self._Cancelar = threading.Event()
        Cancelar = self._Cancelar
        self.BotonEnviar.config(state="disabled")
        self.Compositor.habilitar(False)
        self.Compositor.generando(True)
        self.EtiquetaProgreso.config(text="Preparando a las IAs…")
        self._IniciarProgreso()

        Modo = "normal" if SoloP else self.Modo
        PreguntaConCalendario = self._PreguntaConCalendario(
            PreguntaIA, Modo, Especial, UsarTerminal)
        ConCalendario = PreguntaConCalendario != PreguntaIA
        ReglasCalendario = (
            self._ReglasCalendario(Modo, Especial, UsarTerminal)
            if ConCalendario else "")
        GenerarProf = (Modo == "profesor" and self.GenerarProfesor)
        CapturasIniciales = self._CapturasIniciales
        self._CapturasIniciales = 0
        self._PararVenus.clear()
        Ingles = (self.ProfeIngles
                  if Modo in ("normal", "profesor") else False)
        NivelIngles = self.NivelIngles
        Historial = list(self._HistorialIA)
        try:
            PadreId = f"x11:0x{self.VentanaMemoriza.winfo_id():x}"
        except Exception:
            PadreId = ""
        self.VentanaMemoriza.title("Venus · trabajando…")

        def Tarea():
            EsAviso = False
            Respuesta = ""
            Razonamiento = ""
            AccionesCalendario = []
            ErrorAcciones = ""
            Autorizado = True
            if Cancelar.is_set() or Solicitud != self._Solicitud:
                return
            if Autorizado and not HayInternet():
                Respuesta, EsAviso = MensajeSinInternet, True
            elif Autorizado:
                try:
                    if UsarTerminal:
                        from ia.codigo.agente_terminal import AgenteTerminal
                        AgenteT = AgenteTerminal(
                            AlProgreso=self._Progreso,
                            Confirmar=self._Confirmar,
                            Parar=Cancelar.is_set,
                            Ingles=False, NivelIngles=NivelIngles,
                            SoloPeligrosos=Modo in ("normal", "profesor"),
                            Permisos=self.PermisoTerminal,
                            Instrucciones=self._InstruccionesChat,
                        )
                        Respuesta = AgenteT.Ejecutar(
                            PreguntaIA, Contexto=self._ContextoTerminal())
                        if Cancelar.is_set() or Solicitud != self._Solicitud:
                            return
                        self._RegistroTerminal.extend(AgenteT.Registro)
                        del self._RegistroTerminal[:-20]
                        self._UltimoAgente = (
                            f"Objetivo: {PreguntaIA}\nTerminal: "
                            + (Respuesta or "")[:400])
                        self._HistorialIA.append({"role": "user", "content": PreguntaUsuario})
                        self._HistorialIA.append(
                            {"role": "assistant", "content": Respuesta})
                    elif Modo == "venus" and UsarAgente:
                        from ia.codigo.agente_venus import AgenteVenus
                        Agente = AgenteVenus(
                            AlProgreso=self._Progreso,
                            Confirmar=self._Confirmar,
                            Parar=Cancelar.is_set,
                            Padre=PadreId,
                            Terminal=self.TerminalActiva,
                            Internet=self.InternetActiva,
                            CapturasIniciales=CapturasIniciales,
                            Ingles=Ingles, NivelIngles=NivelIngles,
                            HistorialChat=list(self._HistorialIA[-8:]),
                            Acceso=self.PermisoTerminal,
                            Adjuntos=list(AdjuntosEnvio),
                        )
                        self._ActivarProteccion()
                        try:
                            Respuesta = Agente.Ejecutar(PreguntaIA)
                        finally:
                            self._DesactivarProteccion()
                        if Cancelar.is_set() or Solicitud != self._Solicitud:
                            return
                        if getattr(Agente, "_VisionFalló", False):
                            _VISION_WEB_FALLÓ.add(
                                getattr(getattr(Agente, "P", None), "Id", None))
                        self._UltimoAgente = (Agente.Resumen or
                                              self._UltimoAgente)
                        self._HistorialIA.append({"role": "user", "content": PreguntaUsuario})
                        self._HistorialIA.append(
                            {"role": "assistant", "content": Respuesta})
                    else:
                        ModoOrq = (("venus" if PipelineVenus else "normal")
                                   if Modo == "venus" else Modo)
                        if GenerarProf:
                            ModoOrq = "generacion"
                        OrquestadorObj = Orquestador(
                            ModoOrq, Historial=Historial,
                            AlProgreso=self._Progreso, Ingles=Ingles,
                            NivelIngles=NivelIngles,
                            PromptIngles=(Modo in ("normal", "profesor")),
                            Instrucciones=self._InstruccionesChat,
                            Sesion=self._IdConversacion,
                            Instantaneo=SoloP,
                            Terminal=self.TerminalActiva,
                            Autorizacion=self.AutorizacionTerminal,
                            Internet=self.InternetActiva,
                            Control=self.ControlEquipo,
                            Acceso=self.PermisoTerminal,
                            CompartirCuadernos=self.CompartirMemoria,
                            Adjuntos=list(AdjuntosEnvio),
                            ReglasSistema=ReglasCalendario,
                            Confirmar=self._Confirmar)
                        Respuesta = OrquestadorObj.Preguntar(
                            PreguntaConCalendario)
                        if Cancelar.is_set() or Solicitud != self._Solicitud:
                            return
                        self._HistorialIA = OrquestadorObj.Historial
                        if Especial and self._HistorialIA:
                            for Mensaje in reversed(self._HistorialIA):
                                if Mensaje.get("role") == "user":
                                    Mensaje["content"] = PreguntaUsuario
                                    break
                        elif PreguntaConCalendario != PreguntaIA:
                            # La IA ya respondió con el calendario; el
                            # historial guarda el mensaje limpio. La próxima
                            # consulta recibe un calendario fresco.
                            for Mensaje in reversed(self._HistorialIA):
                                if Mensaje.get("role") == "user":
                                    Mensaje["content"] = PreguntaIA
                                    break
                except ErrorConfiguracion as E:
                    Respuesta, EsAviso = str(E), True
                except Exception as E:
                    logging.exception("Falló el flujo multiagente")
                    Respuesta, EsAviso = f"Error inesperado: {E}", True
            if Cancelar.is_set() or Solicitud != self._Solicitud:
                return
            if (ConCalendario and not EsAviso
                    and Modo in ("normal", "profesor")
                    and isinstance(Respuesta, str) and Respuesta.strip()):
                Respuesta, AccionesCalendario, ErrorAcciones = (
                    self._SepararRespuestaCalendario(
                        Respuesta, True, False, Modo))
                for Mensaje in reversed(self._HistorialIA or []):
                    if Mensaje.get("role") == "assistant":
                        Mensaje["content"] = Respuesta
                        break
            if (self.MostrarRazonamiento and not EsAviso
                    and (Respuesta or "").strip()):
                self._Progreso("Venus · preparando el razonamiento…")
                Razonamiento = self._ExplicarRazonamiento(PreguntaIA, Respuesta)
            try:
                self.VentanaPadre.after(
                    0, lambda: self.MostrarRespuesta(
                        Respuesta, Razonamiento, EsAviso, Solicitud,
                        AccionesCalendario=AccionesCalendario,
                        ErrorAcciones=ErrorAcciones))
            except (RuntimeError, tk.TclError):
                logging.info("La app se cerró antes de recibir la respuesta")

        threading.Thread(target=Tarea, daemon=True).start()

    def _Progreso(self, Mensaje):
        """Se llama desde el hilo de trabajo: solo encola, no toca Tk."""
        if self._Cancelar.is_set():
            return
        self._ColaProgreso.put(Mensaje)

    def _IniciarProgreso(self):
        self._DetenerProgreso()
        self._TareaProgreso = self.VentanaMemoriza.after(120, self._ProcesarProgreso)

    def _DetenerProgreso(self):
        if self._TareaProgreso is not None:
            try:
                self.VentanaMemoriza.after_cancel(self._TareaProgreso)
            except tk.TclError:
                pass
            self._TareaProgreso = None

    def _ProcesarProgreso(self):
        self._TareaProgreso = None
        if self.VentanaMemoriza is None or not self.VentanaMemoriza.winfo_exists():
            return
        Ultimo = None
        while True:
            try:
                Ultimo = self._ColaProgreso.get_nowait()
            except queue.Empty:
                break
        if Ultimo:
            EsReparto = Ultimo.startswith("Reparto:")
            if self.EtiquetaProgreso is not None and not EsReparto:
                self.EtiquetaProgreso.config(text=Ultimo)
            if getattr(self, "PipelineConsola", None) is not None:
                if EsReparto:
                    self.PipelineConsola.marcar_reparto(Ultimo)
                else:
                    self.PipelineConsola.activar(Ultimo)
            if not EsReparto:
                self.VentanaMemoriza.title(f"Consola · {Ultimo}")
        self._TareaProgreso = self.VentanaMemoriza.after(150, self._ProcesarProgreso)

    def MostrarRespuesta(self, Respuesta, Razonamiento="", EsAviso=False,
                         Solicitud=None, AccionesCalendario=None,
                         ErrorAcciones=""):
        if self.VentanaMemoriza is None or not self.VentanaMemoriza.winfo_exists():
            return
        if Solicitud is not None and Solicitud != self._Solicitud:
            return
        if self._Cancelar.is_set():
            return
        self._DetenerProgreso()
        self.Compositor.generando(False)
        if self.EtiquetaProgreso is not None and self.EtiquetaProgreso.winfo_exists():
            self.EtiquetaProgreso.config(text=" ")
        self.VentanaMemoriza.title("Consola")
        if getattr(self, "PipelineConsola", None) is not None:
            self.PipelineConsola.completar()
        if EsAviso:
            self.AgregarTexto("Sistema", Respuesta)
        else:
            self.AgregarTexto("Venus", Respuesta, Razonamiento)
            self._GuardarManualAuto(Respuesta)
            if AccionesCalendario or ErrorAcciones:
                self._ConfirmarAccionesCalendario(
                    AccionesCalendario or [], ErrorAcciones)
            self._LeerRespuesta(Respuesta)
        self.BotonEnviar.config(state="normal")
        self.Compositor.habilitar(True)
        self._MensajesEnCurso = 0
        self._ActualizarCadena()
        if len(self._Cola):
            try:
                self.VentanaMemoriza.after(80, self._ProcesarCola)
            except tk.TclError:
                pass
        try:
            self.GuardarConversacionAutomatica()
        except Exception:
            logging.exception("No se pudo autoguardar la conversación")

    def _ConfirmarAccionesCalendario(self, Acciones, ErrorAcciones=""):
        if ErrorAcciones:
            self.AgregarTexto("Sistema", ErrorAcciones)
            return
        try:
            Vista = PrevisualizarAcciones(Acciones)
        except ErrorCalendario as E:
            self.AgregarTexto(
                "Sistema", "No pude preparar el cambio en el calendario: " + str(E))
            return
        except Exception:
            logging.exception("No se pudo preparar una acción de calendario")
            self.AgregarTexto(
                "Sistema", "No pude leer el calendario para preparar el cambio.")
            return
        Mensaje = ("¿Aplicar estos cambios en tu calendario?\n\n"
                   + Vista.get("resumen", ""))
        Avisos = Vista.get("avisos") or []
        if Avisos:
            Mensaje += "\n\nAvisos:\n" + "\n".join("- " + A for A in Avisos)
        try:
            Aceptar = messagebox.askyesno(
                "Calendario", Mensaje, parent=self.VentanaMemoriza)
        except tk.TclError:
            return
        if not Aceptar:
            self.AgregarTexto("Sistema", "No se aplicaron los cambios.")
            return
        try:
            Resultado = AplicarAcciones(Acciones)
        except ErrorCalendario as E:
            self.AgregarTexto(
                "Sistema", "No se aplicaron los cambios: " + str(E))
            return
        except Exception:
            logging.exception("No se pudieron aplicar acciones de calendario")
            self.AgregarTexto(
                "Sistema", "No se aplicaron los cambios por un error inesperado.")
            return
        self._RefrescarCalendario()
        self.AgregarTexto(
            "Sistema", "Listo. Apliqué estos cambios:\n"
            + Resultado.get("resumen", ""))

    def _RefrescarCalendario(self):
        Calendario = getattr(self.VentanaPadre, "_Calendario", None)
        if Calendario is None:
            return
        try:
            if Calendario.Ventana.winfo_exists():
                Calendario.Recargar()
        except (AttributeError, tk.TclError):
            logging.exception("No se pudo refrescar la ventana del calendario")

    def _EncolarPeticion(self, Texto, TextoIA=None, Visible=None, Limpiar=False,
                         SoloP=False, Adjuntos=None):
        self._Cola.Agregar(Texto, TextoIA, Visible, SoloP=SoloP,
                           Adjuntos=Adjuntos)
        if Adjuntos:
            self._LimpiarAdjuntos()
        if Limpiar:
            self.CampoEntrada.delete("1.0", tk.END)
            self._PlaceholderActivo = False
            self._AjustarAlturaEntrada()
            self._MostrarPlaceholder()
        self._ActualizarCola()

    def _ActualizarCola(self):
        N = len(self._Cola)
        if self.EtiquetaProgreso is not None and self.EtiquetaProgreso.winfo_exists():
            self.EtiquetaProgreso.config(text=(f"En cola: {N}" if N else " "))
        if getattr(self, "BarraCola", None) is not None:
            try:
                self.BarraCola.Actualizar(self._Cola.Elementos())
            except tk.TclError:
                pass
        self._ActualizarCadena()

    def _ActualizarCadena(self):
        Barra = getattr(self, "BarraCadena", None)
        if Barra is None:
            return
        try:
            Mensajes = (len(getattr(self, "_HistorialIA", []) or [])
                        + int(getattr(self, "_MensajesEnCurso", 0)))
            Barra.Actualizar(Mensajes, (Mensajes + 1) // 2,
                             len(getattr(self, "_Cola", [])))
        except tk.TclError:
            pass

    def _EditarCola(self, Indice):
        Items = self._Cola.Elementos()
        if not (0 <= Indice < len(Items)):
            return
        Texto = PedirTextoDialogo(
            self.VentanaMemoriza, "Editar mensaje en cola",
            "Mensaje pendiente:", Inicial=Items[Indice].get("texto", ""),
            LargoMaximo=500)
        if Texto is not None and Texto.strip():
            if self._Cola.Actualizar(Indice, Texto):
                self._ActualizarCola()

    def _BorrarCola(self, Indice):
        if self._Cola.Eliminar(Indice):
            self._ActualizarCola()

    def _SubirCola(self, Indice):
        if self._Cola.Subir(Indice):
            self._ActualizarCola()

    def _EnviarPrimeraCola(self, Indice=0):
        """Envía ya la primera petición pendiente y conserva el resto."""
        Items = self._Cola.Elementos()
        if not Items:
            return
        Item = self._Cola.Sacar()
        if str(self.BotonEnviar["state"]) == "disabled":
            # Redirigir: cancela la tarea actual sin borrar el resto de la cola.
            self._Solicitud += 1
            self._Cancelar.set()
            self._PararVenus.set()
            self._DetenerProgreso()
            try:
                while True:
                    self._ColaProgreso.get_nowait()
            except queue.Empty:
                pass
            self.BotonEnviar.config(state="normal")
            self.Compositor.generando(False)
            self.Compositor.habilitar(True)
        self._MensajesEnCurso = 0
        self._ActualizarCola()
        self.Enviar(Texto=Item.get("texto"),
                    TextoIA=Item.get("texto_ia"),
                    Visible=Item.get("visible"),
                    SoloP=bool(Item.get("solo_p")),
                    Adjuntos=Item.get("adjuntos"))

    def _ProcesarCola(self):
        if not len(self._Cola):
            return
        if str(self.BotonEnviar["state"]) == "disabled":
            return
        Item = self._Cola.Sacar()
        if not Item:
            return
        self._ActualizarCola()
        self.Enviar(Texto=Item.get("texto"),
                    TextoIA=Item.get("texto_ia"),
                    Visible=Item.get("visible"),
                    SoloP=bool(Item.get("solo_p")),
                    Adjuntos=Item.get("adjuntos"))

    def DetenerRespuesta(self):
        if str(self.BotonEnviar["state"]) != "disabled":
            return
        self._Solicitud += 1
        self._Cancelar.set()
        self._PararVenus.set()
        self._Cola.Vaciar()
        self._DetenerProgreso()
        try:
            while True:
                self._ColaProgreso.get_nowait()
        except queue.Empty:
            pass
        self.Compositor.generando(False)
        self.Compositor.habilitar(True)
        self.BotonEnviar.config(state="normal")
        if self.EtiquetaProgreso is not None and self.EtiquetaProgreso.winfo_exists():
            self.EtiquetaProgreso.config(text="Respuesta detenida")
        self._MensajesEnCurso = 0
        self._ActualizarCola()
        self.VentanaMemoriza.title("Consola · detenido")
        if getattr(self, "PipelineConsola", None) is not None:
            self.PipelineConsola.completar()

    def _PedirNombreChat(self, Proveedor):
        """Diálogo para nombrar/elegir chat web y guardarlo en la IA."""
        from ia.codigo.proveedores import GuardarConfig
        from ia.codigo.web.motor_web import SitioDeUrl
        from .chats_web import DialogoNombreChat
        Url = (getattr(Proveedor, "SitioWeb", "")
               or getattr(Proveedor, "BaseUrl", ""))
        Sitio = SitioDeUrl(Url) or "web"
        Nombre = DialogoNombreChat(self.VentanaMemoriza, Sitio).Mostrar()
        if not Nombre:
            return False
        try:
            IdGuardar = getattr(Proveedor, "IdConfig", Proveedor.Id)
            GuardarConfig(IdGuardar, ChatWeb=Nombre)
        except Exception as E:
            messagebox.showerror("Chats web", f"No se pudo guardar:\n{E}",
                                 parent=self.VentanaMemoriza)
            return False
        return True

    @staticmethod
    def _PWebSinChat():
        """P web sin chat nombrado: hay que elegir/crear uno antes de enviar."""
        try:
            from ia.codigo.proveedores import CargarTodas
            from ia.codigo import roles
            return roles.PWebSinChat(CargarTodas(ParaUso=True))
        except Exception:
            logging.exception("No se pudo comprobar el chat web")
            return None

    def _ContextoUsuario(self):
        Partes = []
        for Quien, Texto in reversed(self._Registro):
            if Quien == "User":
                Partes.append(Texto)
                if len(Partes) >= 6:
                    break
        return "\n".join(reversed(Partes)).lower()

    @staticmethod
    def _PareceManual(Texto, Contexto):
        if len(Texto) < 1200:
            return False
        if not any(Palabra in Contexto for Palabra in ("manual", "guía", "guia", "libro")):
            return False
        Primera = next((Linea.strip() for Linea in Texto.splitlines() if Linea.strip()),
                       "").strip("#*_ ").upper()
        if not any(Palabra in Primera for Palabra in ("MANUAL", "GUÍA", "GUIA", "LIBRO")):
            return False
        Mayusculas = Texto.upper()
        Señales = (
            "FICHA DE FUENTE", "FICHA DE SINTAXIS", "DESGLOSE",
            "CAPA 1", "CAPA 2", "FIN DE LA PARTE", "FIN DEL MANUAL",
            "PARTE 1", "PARTE 2",
        )
        return sum(1 for Señal in Señales if Señal in Mayusculas) >= 2

    @staticmethod
    def _TituloYParte(Texto):
        Primera = next(
            (Linea.strip() for Linea in Texto.splitlines()
             if Linea.strip() and Linea.strip() not in ("```", "```text")),
            "Manual generado",
        ).strip("#*_ ")
        Coincidencia = re.search(r"\bPARTE\s+(\d+)\b", Primera, re.IGNORECASE)
        if Coincidencia:
            Base = Primera[:Coincidencia.start()].strip(" -—–:")
            return Base or "Manual generado", int(Coincidencia.group(1))
        return Primera, None

    @staticmethod
    def _NombreArchivoManual(Titulo):
        Normal = unicodedata.normalize("NFKD", Titulo)
        Normal = "".join(C for C in Normal if not unicodedata.combining(C))
        Normal = re.sub(r"[^A-Za-z0-9 _-]+", " ", Normal)
        Normal = re.sub(r"\s+", " ", Normal).strip(" ._-")
        Normal = Normal[:80].strip(" ._-")
        return Normal or "Manual generado"

    def _RutaManualUnica(self, Base):
        RutaManuales.mkdir(parents=True, exist_ok=True)
        Candidato = RutaManuales / f"{Base}.txt"
        Numero = 2
        while Candidato.exists():
            Candidato = RutaManuales / f"{Base} ({Numero}).txt"
            Numero += 1
        return Candidato


    def _GuardarManualAuto(self, Texto, Forzar=False):
        """Guarda la respuesta como .txt y la marca como generada por IA."""
        if not Forzar and not GuardarManualesAuto:
            return
        if not Forzar and not self._PareceManual(Texto, self._ContextoUsuario()):
            return
        Base, Parte = self._TituloYParte(Texto)
        Base = self._NombreArchivoManual(NombreCortoManual(Base))
        Clave = Base.lower()
        Ruta = self._ManualesAuto.get(Clave) if Parte and Parte > 1 else None
        Nuevo = True
        try:
            if Ruta is not None and Ruta.exists():
                with open(Ruta, "a", encoding="utf-8") as Archivo:
                    Archivo.write("\n\n" + Texto.rstrip() + "\n")
                Nuevo = False
            else:
                Ruta = self._RutaManualUnica(Base)
                Ruta.write_text(Texto.rstrip() + "\n", encoding="utf-8")
                self._ManualesAuto[Clave] = Ruta
        except OSError as E:
            logging.exception("No se pudo guardar el manual automático")
            self.AgregarTexto("Sistema", f"No se pudo guardar el manual en Manuales: {E}")
            return
        if self.BaseDatos is not None:
            try:
                Rel = Ruta.relative_to(RutaManuales).as_posix()
                self.BaseDatos.GuardarAjuste(f"manual_generado:{Rel}", "1")
            except Exception:
                logging.exception("No se pudo marcar el manual como generado")
        Modulo = getattr(self.VentanaPadre, "ModuloManuales", None)
        if Modulo is not None and getattr(Modulo, "VentanaManuales", None):
            try:
                Modulo._RefrescarLista()
            except Exception:
                logging.exception("No se pudo refrescar la lista de manuales")
        Accion = "guardado" if Nuevo else "actualizado"
        self.AgregarTexto("Sistema", f"Manual {Accion} en Manuales: {Ruta.name}")

    def _ActualizarZonasProtegidas(self, _Evento=None):
        Zonas = []
        Compositor = getattr(self, "Compositor", None)
        if Compositor is not None:
            for Tag, Nombre, Motivo in (
                    ("comp:enviar", "Enviar",
                     "El agente no puede enviar mensajes por su cuenta."),
                    ("comp:detener", "Detener",
                     "El agente no puede detener su propia tarea.")):
                try:
                    Caja = Compositor.bbox(Tag)
                except tk.TclError:
                    Caja = None
                if not Caja:
                    continue
                X = Compositor.winfo_rootx() + Caja[0]
                Y = Compositor.winfo_rooty() + Caja[1]
                Ancho = Caja[2] - Caja[0]
                Alto = Caja[3] - Caja[1]
                Zonas.append({
                    "nombre": Nombre,
                    "motivo": Motivo,
                    "rect": (X, Y, Ancho, Alto),
                })
        self._ZonasProtegidasUI = Zonas
        Controlador.ZonasProtegidasInfo = Zonas
        Controlador.ZonasProtegidas = [Z["rect"] for Z in Zonas]

    def _ActivarProteccion(self):
        if getattr(self, "GuardianClics", None) is not None:
            Controlador.AntesDeClic = self.GuardianClics.preparar
            Controlador.DespuesDeClic = self.GuardianClics.quitar

    def _DesactivarProteccion(self):
        Controlador.AntesDeClic = None
        Controlador.DespuesDeClic = None
        Controlador.CierreBloqueado = False
        if getattr(self, "GuardianClics", None) is not None:
            self.GuardianClics.quitar()

    def _CerrarChat(self):
        """Cierra la ventana del chat guardando antes la conversacion."""
        if getattr(Controlador, "CierreBloqueado", False):
            return
        if getattr(self, "_PararVenus", None) is not None:
            self._PararVenus.set()
        if getattr(self, "_Cancelar", None) is not None:
            self._Cancelar.set()
            self._Solicitud += 1
        Controlador.InternetActiva = True
        Controlador.ZonasProtegidas = []
        Controlador.ZonasProtegidasInfo = []
        if getattr(self, "GuardianClics", None) is not None:
            self.GuardianClics.cerrar()
        self._CancelarPulsacionLarga()
        self._CerrarMenuCabecera()
        self._DetenerProgreso()
        if self._TareaGuardarVelocidad is not None:
            try:
                self.VentanaMemoriza.after_cancel(self._TareaGuardarVelocidad)
            except tk.TclError:
                pass
            self._TareaGuardarVelocidad = None
        Menu = MenuContexto._Activo
        if Menu is not None:
            try:
                Menu.Cerrar()
            except Exception:
                pass
        Voz = self.Voz
        self.Voz = None
        if Voz is not None:
            Voz.cerrar()
        self.GuardarConversacionAutomatica()
        # Quitar el binding del <Configure> del padre; si no, al reabrir la
        # consola se irían acumulando callbacks sobre la ventana principal.
        IdConfigure = getattr(self, "_IdConfigurePadre", None)
        self._IdConfigurePadre = None
        if IdConfigure:
            try:
                self.VentanaPadre.unbind("<Configure>", IdConfigure)
            except tk.TclError:
                pass
        if self.VentanaMemoriza is not None and self.VentanaMemoriza.winfo_exists():
            self.VentanaMemoriza.destroy()
        Inicio = getattr(self.VentanaPadre, "Inicio", None)
        if Inicio is not None:
            try:
                Inicio.refrescar()
            except Exception:
                logging.exception("No se pudo refrescar Inicio al cerrar el chat")

    def _TituloConversacion(self):
        """Nombre descriptivo para el historial, sacado de la conversacion.

        Se usa el primer mensaje del usuario (saltando el saludo si hay otro
        mensaje despues), limpio y cortado por palabra. Si no hay nada util,
        se cae al nombre con fecha.
        """
        Candidatos = []
        for Quien, Texto in self._Registro:
            if Quien != "User":
                continue
            Limpio = re.sub(r"[#*`_>]+", " ", Texto or "")
            Limpio = " ".join(Limpio.split()).strip(' -–—:;,.¿?¡!"\'')
            if Limpio:
                Candidatos.append(Limpio)
        if not Candidatos:
            return f"Conversación {datetime.now().strftime('%d/%m %H:%M')}"
        Elegido = Candidatos[0]
        if len(Candidatos) > 1 and len(Elegido) <= 30 and SaludoInicial.match(Elegido):
            Elegido = Candidatos[1]
        if len(Elegido) > 64:
            Corte = Elegido[:64].rsplit(" ", 1)[0].rstrip(" -–—:;,.")
            Elegido = (Corte or Elegido[:64]) + "…"
        return Elegido[0].upper() + Elegido[1:]

    def _TituloLibre(self, Titulo):
        """Evita titulos repetidos: 'Netcat', 'Netcat (2)', ..."""
        try:
            Existentes = {Fila[1] for Fila in self.BaseDatos.ListarConversaciones()}
        except Exception:
            return Titulo
        if Titulo not in Existentes:
            return Titulo
        Numero = 2
        while f"{Titulo} ({Numero})" in Existentes:
            Numero += 1
        return f"{Titulo} ({Numero})"

    def GuardarConversacionAutomatica(self):
        """Guarda el chat al cerrar la ventana o la app, sin preguntar nada.

        La primera vez crea la conversacion con un titulo sacado de lo que
        hablasteis; despues actualiza esa misma fila para no llenar el
        historial de copias cada vez que se cierra.
        """
        if self.BaseDatos is None:
            return
        Contenido = self._TextoHistorial(ConAdjuntos=True)
        if not Contenido.strip():
            return
        try:
            if self._IdConversacion is None:
                Titulo = self._TituloLibre(self._TituloConversacion())
                self._IdConversacion = self.BaseDatos.GuardarConversacion(Titulo, Contenido)
            else:
                self.BaseDatos.ActualizarConversacion(self._IdConversacion, Contenido)
            self._PersistirInstrucciones()
        except Exception:
            logging.exception("No se pudo guardar la conversación automáticamente")

    def CargarConversacion(self, IdConv):
        """Trae una conversación guardada a la consola (la abre si no está)."""
        if self.BotonEnviar is not None and \
                str(self.BotonEnviar["state"]) == "disabled":
            messagebox.showinfo(
                "Historial", "Espera a que Venus termine de responder.",
                parent=self.VentanaMemoriza)
            return
        Contenido = self.BaseDatos.ObtenerConversacion(IdConv)
        if Contenido is None:
            messagebox.showerror("Historial", "No se encontró esa conversación.",
                                 parent=self.VentanaMemoriza)
            return
        self.GuardarConversacionAutomatica()
        self._LimpiarChat()
        self._InsertarHistorialGuardado(Contenido)
        self._IdConversacion = IdConv
        try:
            self._InstruccionesChat = (
                self.BaseDatos.LeerAjuste(
                    f"instrucciones_chat:{IdConv}") or "")
        except Exception:
            self._InstruccionesChat = ""
        try:
            self.CompartirMemoria = (
                self.BaseDatos.LeerAjuste(
                    f"memoria_chat:{IdConv}") == "1")
        except Exception:
            self.CompartirMemoria = False
        self._ActualizarBotonInstrucciones()
        self._PintarBotonModo()
        self._DesplazarAlFinal()
        Aviso = None
        try:
            Turnos = ParsearHistorial(Contenido)
            self._HistorialIA = [
                {"role": T.get("role"), "content": T.get("content", "")}
                for T in (Turnos or [])]
            self._ActualizarCadena()
        except Exception:
            logging.exception(
                "No se pudo restaurar el contexto de la conversación %s",
                IdConv)
            Aviso = ("Conversación abierta, pero Venus no pudo recordar "
                     "su contexto anterior.")
        if Aviso:
            self.AgregarTexto("Sistema", Aviso)

    def MostrarHistorialConversaciones(self):
        VentanaHistorial(self.VentanaMemoriza, self.BaseDatos,
                         AlAbrir=self.CargarConversacion,
                         IdActual=self._IdConversacion)

    def _SoltarArchivosChat(self, Rutas):
        """Agrega como manuales los archivos arrastrados o elegidos con el +.

        Acepta PDF, texto/datos, Office/LibreOffice, EPUB, .mm y .zip (del zip
        se extraen solo los archivos compatibles).
        """
        if str(self.BotonEnviar["state"]) == "disabled":
            messagebox.showinfo(
                "Agregar manual", "Espera a que Venus termine de responder.",
                parent=self.VentanaMemoriza)
            return
        Agregados = []
        Tarjetas = []
        Rechazados = []
        DestinoBase = Path(RutaManuales)
        for Ruta in Rutas:
            Origen = Path(Ruta)
            Sufijo = Origen.suffix.lower()
            if (not Origen.is_file()
                    or (Sufijo != ".zip" and Sufijo not in ExtensionesManual)):
                Rechazados.append(Origen.name)
                continue
            try:
                DestinoBase.mkdir(parents=True, exist_ok=True)
                if Sufijo == ".zip":
                    Carpeta = DestinoBase / Origen.stem
                    if Carpeta.exists() and not messagebox.askyesno(
                            "Carpeta existente",
                            f"Ya existe la carpeta '{Origen.stem}' en manuales.\n"
                            "¿Quieres sobrescribir los archivos que coincidan?",
                            parent=self.VentanaMemoriza):
                        continue
                    Nuevos, _Omitidos = ExtraerZipManuales(Origen, Carpeta)
                    if Nuevos:
                        Agregados.append(f"{Origen.name} ({len(Nuevos)} archivos)")
                        Tarjetas.append((Origen.name, Origen, ".zip",
                                         Origen.stat().st_size))
                    else:
                        Rechazados.append(Origen.name)
                    continue
                Destino = DestinoBase / Origen.name
                if Destino.exists() and not messagebox.askyesno(
                        "Archivo existente",
                        f"Ya existe '{Origen.name}' en la carpeta de manuales.\n"
                        "¿Quieres reemplazarlo?",
                        parent=self.VentanaMemoriza):
                    continue
                Destino.write_bytes(Origen.read_bytes())
                Agregados.append(Origen.name)
                Tarjetas.append((Origen.name, Destino, Sufijo,
                                 Destino.stat().st_size))
            except zipfile.BadZipFile:
                messagebox.showerror(
                    "Error", f"'{Origen.name}' no es un .zip válido.",
                    parent=self.VentanaMemoriza)
            except Exception as E:
                logging.exception("No se pudo agregar el manual %s", Origen)
                messagebox.showerror(
                    "Error", f"No se pudo agregar el manual:\n\n{E}",
                    parent=self.VentanaMemoriza)
        if Agregados:
            for Nombre, Ruta, Tipo, Tamano in Tarjetas:
                Ruta = Path(Ruta)
                if Ruta not in self._AdjuntosManuales:
                    self._AdjuntosManuales.append(Ruta)
                if getattr(self, "BarraAdjuntos", None) is not None:
                    self.BarraAdjuntos.Agregar(Nombre, Ruta, Tipo, Tamano)
        elif Rechazados:
            self.AgregarTexto(
                "Sistema",
                "Formato no compatible. Se aceptan PDF, TXT, MD, CSV, JSON, HTML, "
                "DOCX, XLSX, PPTX, ODT, EPUB, MM y ZIP (el zip debe traer al "
                "menos uno de esos tipos).")
        Modulo = getattr(self.VentanaPadre, "ModuloManuales", None)
        if Modulo is not None and getattr(Modulo, "VentanaManuales", None):
            try:
                Modulo._RefrescarLista()
            except Exception:
                logging.exception(
                    "No se pudo refrescar la lista de manuales")

    def _LimpiarAdjuntos(self):
        self._AdjuntosManuales.clear()
        if getattr(self, "BarraAdjuntos", None) is not None:
            self.BarraAdjuntos.Limpiar()

    def _QuitarAdjuntoManual(self, Indice):
        try:
            self._AdjuntosManuales.pop(int(Indice))
        except (IndexError, TypeError, ValueError):
            pass
        if getattr(self, "BarraAdjuntos", None) is not None:
            self.BarraAdjuntos.Quitar(Indice)

    def AgregarManual(self):
        Rutas = ElegirArchivos(
            self.VentanaMemoriza, "Agregar manual",
            [
                ("Todos los compatibles",
                 "*.pdf *.txt *.md *.csv *.json *.html *.htm *.docx *.xlsx "
                 "*.pptx *.odt *.epub *.mm *.zip"),
                ("PDF", "*.pdf"),
                ("Texto y datos", "*.txt *.md *.csv *.json *.html *.htm"),
                ("Office y LibreOffice", "*.docx *.xlsx *.pptx *.odt"),
                ("Libros y mapas mentales", "*.epub *.mm"),
                ("ZIP", "*.zip"),
            ],
        )
        if not Rutas:
            return
        if isinstance(Rutas, str):
            Rutas = self.VentanaMemoriza.tk.splitlist(Rutas)
        if str(self.BotonEnviar["state"]) == "disabled":
            messagebox.showinfo("Agregar manual", "Espera a que Venus termine de responder.",
                                parent=self.VentanaMemoriza)
            return
        Nombres = ", ".join(Path(R).name for R in Rutas[:3])
        if len(Rutas) > 3:
            Nombres += f" y {len(Rutas) - 3} más"
        if not messagebox.askyesno(
            "Agregar manual",
            f"'{Nombres}' se guardará como MANUAL: Venus buscará en "
            "sus fragmentos cuando sean relevantes.\n\n¿Continuar?",
            parent=self.VentanaMemoriza,
        ):
            return
        self._SoltarArchivosChat(Rutas)




class VentanaHistorial:
    """Historial de conversaciones en su propia ventana.

    No necesita la consola abierta: lista, renombra y borra con la base de
    datos. «Abrir» delega en AlAbrir(IdConv), que es quien decide si abre la
    consola con esa conversación.
    """

    def __init__(self, Padre, BaseDatos, AlAbrir=None, IdActual=None,
                 Titulo="Historial",
                 Subtitulo="Conversaciones guardadas en este equipo.",
                 TituloRenombrar="Renombrar chat",
                 TextoRenombrar="Nuevo nombre del chat:",
                 TextoVacio="Todavía no hay conversaciones guardadas."):
        self.Padre = Padre
        self.BaseDatos = BaseDatos
        self.AlAbrir = AlAbrir
        self.IdActual = IdActual
        self.Titulo = Titulo
        self.Subtitulo = Subtitulo
        self.TituloRenombrar = TituloRenombrar
        self.TextoRenombrar = TextoRenombrar
        self.TextoVacio = TextoVacio
        self.Ventana = None
        self._Mostrar()

    def _Mostrar(self):
        if self.Padre is None or not self.Padre.winfo_exists():
            # Sin Venus configurada no hay consola abierta: no se puede abrir
            # el historial (antes salía una ventana sin chat detrás).
            return
        self.Ventana = Ventana = tk.Toplevel(self.Padre)
        Ventana.title(self.Titulo)
        Ventana.geometry("820x620")
        Ventana.minsize(820, 620)
        Ventana.configure(bg=Fondo)
        try:
            Ventana.transient(self.Padre)
        except tk.TclError:
            pass
        C = Lienzo(Ventana, width=820, height=620)
        C.pack(fill=tk.BOTH, expand=True)
        Pal = tokens.Paleta()
        texto(C, 28, 24, self.Titulo, "tituloGrande", Pal["texto"])
        texto(C, 28, 60, self.Subtitulo,
              "pequeno", Pal["medio"])
        Enlace(C, "Cerrar", 760, 30, Ventana.destroy, Rol="pequeno",
               Color=Pal["medio"], ColorHover=Pal["oro"],
               ColorLinea=Pal["oro"], LineaSiempre=False)
        linea(C, 28, 92, 792, 92, Pal["borde"])

        Seleccion = {}
        TodoActivo = {"valor": False}
        Estado = {"convs": []}

        # Seleccionar todo
        C.create_rectangle(24, 100, 44, 120, fill=Pal["superficie"],
                           outline="", tags=("hist:todo",))
        DibujarCheck(C, 27, 103, False, "hist:todo:chk", Pal)
        C.create_text(50, 110, anchor="w", text="Seleccionar todo",
                      fill=Pal["medio"], font=tokens.Fuente("pequeno"),
                      tags=("hist:todo",))

        MarcoLista = tk.Frame(Ventana, bg=Fondo)
        C.create_window(28, 132, window=MarcoLista, anchor="nw",
                        width=764, height=410)
        Lista = tk.Canvas(MarcoLista, bg=Fondo, highlightthickness=0, bd=0)
        Barra = tk.Scrollbar(MarcoLista, orient="vertical", command=Lista.yview)
        Lista.configure(yscrollcommand=Barra.set)
        Barra.pack(side=tk.RIGHT, fill=tk.Y)
        Lista.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        def _Rueda(Evento):
            if getattr(Evento, "num", None) == 4:
                Lista.yview_scroll(-3, "units")
            elif getattr(Evento, "num", None) == 5:
                Lista.yview_scroll(3, "units")
            elif getattr(Evento, "delta", 0):
                Lista.yview_scroll(-3 if Evento.delta > 0 else 3, "units")
            return "break"

        Lista.bind("<Button-4>", _Rueda)
        Lista.bind("<Button-5>", _Rueda)
        Lista.bind("<MouseWheel>", _Rueda)

        def Cargar(IdConv):
            if not callable(self.AlAbrir):
                messagebox.showinfo(
                    "Historial", "Abre la Consola para ver la conversación.",
                    parent=Ventana)
                return
            Ventana.destroy()
            self.AlAbrir(IdConv)

        def Marcados():
            return [Id for Id, Activo in Seleccion.items() if Activo]

        def AbrirMarcada():
            Ids = Marcados()
            if len(Ids) != 1:
                messagebox.showinfo(
                    "Historial", "Marca una sola conversación para abrirla.",
                    parent=Ventana)
                return
            Cargar(Ids[0])

        def Renombrar():
            Ids = Marcados()
            if len(Ids) != 1:
                messagebox.showinfo(
                    "Historial", "Marca una sola conversación para renombrarla.",
                    parent=Ventana)
                return
            Titulo = next((T for I, T, _C in self.BaseDatos.ListarConversaciones()
                           if I == Ids[0]), "")
            Nuevo = PedirTextoDialogo(
                Ventana, self.TituloRenombrar, self.TextoRenombrar,
                Inicial=Titulo)
            if Nuevo is None:
                return
            Nuevo = Nuevo.strip()
            if not Nuevo:
                return
            self.BaseDatos.RenombrarConversacion(Ids[0], Nuevo)
            Recargar()

        def Borrar():
            Ids = Marcados()
            if not Ids:
                messagebox.showinfo(
                    "Historial", "No has marcado ninguna conversación.",
                    parent=Ventana)
                return
            if not messagebox.askyesno(
                "Borrar conversaciones",
                f"¿Borrar {len(Ids)} conversación(es)?\n\n"
                "Esta acción no se puede deshacer.", parent=Ventana):
                return
            for IdConv in Ids:
                self.BaseDatos.EliminarConversacion(IdConv)
                if IdConv == self.IdActual:
                    self.IdActual = None
            Recargar()

        def AlternarTodo(_Evento=None):
            TodoActivo["valor"] = not TodoActivo["valor"]
            for Id in Seleccion:
                Seleccion[Id] = TodoActivo["valor"]
            C.delete("hist:todo:chk")
            DibujarCheck(C, 27, 103, TodoActivo["valor"], "hist:todo:chk", Pal)
            Recargar()
            return "break"

        C.tag_bind("hist:todo", "<Button-1>", AlternarTodo)
        C.tag_bind("hist:todo:chk", "<Button-1>", AlternarTodo)
        C.tag_bind("hist:todo", "<Enter>",
                   lambda E: C.configure(cursor="hand2"))
        C.tag_bind("hist:todo", "<Leave>", lambda E: C.configure(cursor=""))

        def Recargar():
            Lista.delete("all")
            Previas = dict(Seleccion)
            Seleccion.clear()
            Conversaciones = self.BaseDatos.ListarConversaciones()
            Estado["convs"] = Conversaciones
            if not Conversaciones:
                Lista.create_text(
                    380, 180, text=self.TextoVacio,
                    fill=Pal["bajo"], font=tokens.Fuente("cuerpo"),
                    tags=("vacio",))
                Lista.configure(scrollregion=(0, 0, 760, 410))
                return
            Y = 8
            for IdConv, Titulo, Creado in Conversaciones:
                Activo = Previas.get(IdConv, bool(TodoActivo["valor"]))
                Seleccion[IdConv] = Activo
                Tag = f"hist:{IdConv}"
                Lista.create_rectangle(
                    0, Y, 756, Y + 42, fill=Pal["superficie"],
                    outline=Pal["borde"], width=1, tags=(Tag,))
                Chk = f"hist:{IdConv}:chk"
                DibujarCheck(Lista, 14, Y + 13, Activo, Chk, Pal)
                Lista.create_text(
                    38, Y + 21, anchor="w", text=str(Titulo)[:80],
                    fill=Pal["texto"], font=tokens.Fuente("cuerpoFuerte"),
                    tags=(Tag,))
                Lista.create_text(
                    740, Y + 21, anchor="e", text=str(Creado),
                    fill=Pal["bajo"], font=tokens.Fuente("dato"),
                    tags=(Tag,))
                Lista.tag_bind(Tag, "<Enter>",
                               lambda E: Lista.configure(cursor="hand2"))
                Lista.tag_bind(Tag, "<Leave>",
                               lambda E: Lista.configure(cursor=""))
                Y += 48
            Lista.configure(scrollregion=(0, 0, 760, Y + 8))

        def AlternarUno(IdConv):
            Seleccion[IdConv] = not Seleccion.get(IdConv, False)
            TodoActivo["valor"] = False
            Recargar()

        def ClicFila(IdConv, EsCheck):
            if EsCheck:
                AlternarUno(IdConv)
                return "break"
            Cargar(IdConv)
            return "break"

        def MenuFila(IdConv, X, Y):
            """Menú contextual de una conversación (clic derecho sin arrastrar)."""
            Marcado = bool(Seleccion.get(IdConv, False))

            def SoloEsta():
                for Id in Seleccion:
                    Seleccion[Id] = (Id == IdConv)
                Recargar()

            def RenombrarEsta():
                SoloEsta()
                Renombrar()

            def BorrarEsta():
                SoloEsta()
                Borrar()

            MenuContexto(Ventana, [
                ("Abrir", lambda: Cargar(IdConv)),
                ("Desmarcar" if Marcado else "Marcar",
                 lambda: AlternarUno(IdConv)),
                None,
                ("Renombrar…", RenombrarEsta),
                ("Borrar…", BorrarEsta),
            ], X, Y)
            return "break"

        ArrastreSeleccionCanvas(
            Lista,
            Filas=lambda: [(IdConv, 8 + Indice * 48, 42)
                           for Indice, (IdConv, _Tit, _Cr) in enumerate(
                               Estado["convs"])],
            Valor=lambda IdConv: bool(Seleccion.get(IdConv, False)),
            AlMarcar=lambda IdConv, Valor: Seleccion.__setitem__(
                IdConv, Valor),
            AlRefrescar=Recargar,
            AlClick=ClicFila,
            CheckboxX=34,
            AlMenuDer=MenuFila,
        )

        Recargar()

        BotonCanvas(C, "Abrir", 28, 560, 120, 38,
                    AbrirMarcada, Variante="primario")
        BotonCanvas(C, "Renombrar", 160, 560, 130, 38,
                    Renombrar, Variante="secundario")
        BotonCanvas(C, "Borrar", 302, 560, 120, 38,
                    Borrar, Variante="secundario")
        BotonCanvas(C, "Cerrar", 434, 560, 120, 38,
                    Ventana.destroy, Variante="secundario")
