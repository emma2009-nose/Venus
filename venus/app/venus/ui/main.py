import logging
import sqlite3
import tkinter as tk

from .. import state
from ..config import NombrePredeterminado, RutaTema
from ..database import BaseDatos
from ..reminders import Recordatorios
from ..text import LimpiarNombre
from ia.codigo import control as Controlador
from ia.codigo.control import CerrarServicio
from ..theme import AplicarTema, CambiarTemaEnVivo, ElegirFuenteMono, TemaEnUso
from .acciones import habilitar_dnd
from .chat import VentanaHistorial, VentanaMemoriza
from .config_ias import VentanaConfigIA
from .dialogs import PedirNombreDialogo
from .calendario import VentanaCalendario
from .notas_profesor import VentanaNotasProfesor
from .inicio import Inicio
from .manuals import VentanaManuales
from .notes import VentanaNotas
from .perfiles import VentanaPerfiles
from ia.codigo.precalentar import PrecalentarEnSegundoPlano
from .settings import VentanaAjustes
from .ventanas import AlFrente

GeometriaPrincipal = (1000, 680)
GeometriaMinima = (1000, 680)


class VentanaPrincipal(tk.Tk):
    def __init__(self, BaseDatosObj=None):
        super().__init__()
        ElegirFuenteMono()
        AplicarTema(self)
        # Arrastrar archivos desde el sistema a las ventanas de la app.
        habilitar_dnd(self)

        self.title("Venus")
        Ancho = min(GeometriaPrincipal[0], self.winfo_screenwidth() - 80)
        Alto = min(GeometriaPrincipal[1], self.winfo_screenheight() - 100)
        X = max(0, (self.winfo_screenwidth() - Ancho) // 2)
        Y = max(0, (self.winfo_screenheight() - Alto) // 3)
        self.geometry(f"{Ancho}x{Alto}+{X}+{Y}")
        self.minsize(*GeometriaMinima)

        self.BaseDatos = BaseDatosObj or BaseDatos()
        self._ConfigIA = None
        self._Calendario = None
        self._Cuadernos = None
        self._Perfiles = None
        self._ModuloMemoriza = None
        self._ModuloManuales = None
        self._ModuloNotas = None
        self._ModuloAjustes = None
        self._TareaHora = None
        self._VentanaSeccion = None
        self.withdraw()
        self._PedirNombre()
        self.deiconify()

        self.Recordatorios = Recordatorios(self, self.BaseDatos)
        self._ConstruirUI()
        self.bind_all("<Map>", self._AlMapearVentana, add="+")
        self.protocol("WM_DELETE_WINDOW", self.AlCerrar)
        self.Recordatorios.Iniciar()
        self._ActualizarHora()

    @property
    def ModuloMemoriza(self):
        if self._ModuloMemoriza is None:
            self._ModuloMemoriza = VentanaMemoriza(self, self.BaseDatos)
            self._ModuloMemoriza.AbrirPerfiles = self.AbrirPerfiles
            self._ModuloMemoriza.AbrirAyuda = self.ModuloNotas.MostrarVentanaNotas
        return self._ModuloMemoriza

    @property
    def ModuloManuales(self):
        if self._ModuloManuales is None:
            self._ModuloManuales = VentanaManuales(self, self.BaseDatos)
        return self._ModuloManuales

    @property
    def ModuloNotas(self):
        if self._ModuloNotas is None:
            self._ModuloNotas = VentanaNotas(self, self.BaseDatos)
        return self._ModuloNotas

    @property
    def ModuloAjustes(self):
        if self._ModuloAjustes is None:
            self._ModuloAjustes = VentanaAjustes(
                self, self.BaseDatos, self.ModuloNotas,
                AbrirConfig=self.AbrirConfigIA,
                AbrirPerfiles=self.AbrirPerfiles)
        return self._ModuloAjustes

    def AbrirConsola(self):
        PrecalentarEnSegundoPlano()
        self.ModuloMemoriza.MostrarVentanaMemoriza()
        self.Inicio.ActivarRail("Consola")
        self._SeguirRail(self.ModuloMemoriza.VentanaMemoriza, "Consola")
        AlFrente(self.ModuloMemoriza.VentanaMemoriza,
                 getattr(self.ModuloMemoriza, "CampoEntrada", None))

    def AbrirManuales(self):
        self.ModuloManuales.MostrarVentanaManuales()
        self._CerrarSeccionAnterior(self.ModuloManuales.VentanaManuales)
        self.Inicio.ActivarRail("Manuales")
        self._SeguirRail(self.ModuloManuales.VentanaManuales, "Manuales")
        AlFrente(self.ModuloManuales.VentanaManuales)

    def AbrirAjustes(self):
        self.ModuloAjustes.MostrarVentanaAjustes()
        self._CerrarSeccionAnterior(self.ModuloAjustes.VentanaAjustes)
        self.Inicio.ActivarRail("Ajustes")
        self._SeguirRail(self.ModuloAjustes.VentanaAjustes, "Ajustes")
        AlFrente(self.ModuloAjustes.VentanaAjustes)

    def AbrirMenuIA(self):
        """Menú IA (perfiles / APIs / carpeta) sin pasar por Ajustes."""
        self.ModuloAjustes.MenuIa(self)

    def AbrirHistorial(self):
        """Solo la ventana de historial (sin abrir la consola detrás)."""
        self.Historial = VentanaHistorial(
            self, self.BaseDatos, AlAbrir=self.AbrirConversacion)
        self._CerrarSeccionAnterior(self.Historial.Ventana)
        self.Inicio.ActivarRail("Consola")
        self._SeguirRail(self.Historial.Ventana, "Consola")
        AlFrente(self.Historial.Ventana)

    def AbrirConversacion(self, IdConv):
        """Desde el historial: abre la consola y carga esa conversación."""
        self.ModuloMemoriza.MostrarVentanaMemoriza()
        AlFrente(self.ModuloMemoriza.VentanaMemoriza,
                 getattr(self.ModuloMemoriza, "CampoEntrada", None))
        self.ModuloMemoriza.CargarConversacion(IdConv)

    def AlternarTema(self):
        Nuevo = "blueberry" if TemaEnUso() == "oscuro" else "oscuro"
        try:
            RutaTema.parent.mkdir(parents=True, exist_ok=True)
            RutaTema.write_text(Nuevo, encoding="utf-8")
        except OSError:
            logging.exception("No se pudo guardar el tema")
        CambiarTemaEnVivo(self, Nuevo)

    def AbrirCuadernos(self):
        if (self._Cuadernos is not None
                and self._Cuadernos.Ventana.winfo_exists()):
            self._Cuadernos.Ventana.lift()
            self._CerrarSeccionAnterior(self._Cuadernos.Ventana)
            self.Inicio.ActivarRail("Cuadernos")
            self._SeguirRail(self._Cuadernos.Ventana, "Cuadernos")
            return
        self._Cuadernos = VentanaNotasProfesor(self)
        self._CerrarSeccionAnterior(self._Cuadernos.Ventana)
        self.Inicio.ActivarRail("Cuadernos")
        self._SeguirRail(self._Cuadernos.Ventana, "Cuadernos")
        AlFrente(self._Cuadernos.Ventana)

    def AbrirCalendario(self):
        if self._Calendario is not None and self._Calendario.Ventana.winfo_exists():
            self._Calendario.Ventana.lift()
            self._CerrarSeccionAnterior(self._Calendario.Ventana)
            self.Inicio.ActivarRail("Calendario")
            self._SeguirRail(self._Calendario.Ventana, "Calendario")
            return
        self._Calendario = VentanaCalendario(self)
        self._CerrarSeccionAnterior(self._Calendario.Ventana)
        self.Inicio.ActivarRail("Calendario")
        self._SeguirRail(self._Calendario.Ventana, "Calendario")
        AlFrente(self._Calendario.Ventana)

    def AbrirPerfiles(self):
        if self._Perfiles is not None and self._Perfiles.Ventana.winfo_exists():
            self._Perfiles.Ventana.lift()
            self._CerrarSeccionAnterior(self._Perfiles.Ventana)
            self.Inicio.ActivarRail("Ajustes")
            self._SeguirRail(self._Perfiles.Ventana, "Ajustes")
            return
        self._Perfiles = VentanaPerfiles(
            self, self.BaseDatos,
            AlCambiar=self._ConfigCambiada,
            AbrirConfig=self.AbrirConfigIA)
        self._CerrarSeccionAnterior(self._Perfiles.Ventana)
        self.Inicio.ActivarRail("Ajustes")
        self._SeguirRail(self._Perfiles.Ventana, "Ajustes")
        AlFrente(self._Perfiles.Ventana)

    def AbrirConfigIA(self):
        if self._ConfigIA is not None and self._ConfigIA.VentanaConfig.winfo_exists():
            self._ConfigIA.VentanaConfig.lift()
            self._CerrarSeccionAnterior(self._ConfigIA.VentanaConfig)
            self.Inicio.ActivarRail("Ajustes")
            self._SeguirRail(self._ConfigIA.VentanaConfig, "Ajustes")
            return
        self._ConfigIA = VentanaConfigIA(
            self, self.BaseDatos, AlGuardar=self._ConfigCambiada, Obligatoria=False)
        self._CerrarSeccionAnterior(self._ConfigIA.VentanaConfig)
        self.Inicio.ActivarRail("Ajustes")
        self._SeguirRail(self._ConfigIA.VentanaConfig, "Ajustes")
        AlFrente(self._ConfigIA.VentanaConfig)

    def _AlMapearVentana(self, Evento):
        """Cualquier Toplevel nuevo se trae al frente al mostrarse."""
        W = Evento.widget
        if not isinstance(W, tk.Toplevel) or W is self:
            return
        try:
            W.after(40, lambda V=W: AlFrente(V))
        except tk.TclError:
            pass

    def _SeguirRail(self, Ventana, Nombre):
        """Marca el icono del riel al enfocar/cerrar una ventana."""
        if Ventana is None or getattr(Ventana, "_VenusRail", False):
            return
        try:
            Ventana._VenusRail = True
            Ventana.bind(
                "<FocusIn>",
                lambda E, N=Nombre: self.Inicio.ActivarRail(N), add="+")
            def AlCerrar(E, V=Ventana):
                if E.widget is not V:
                    return
                Consola = getattr(self._ModuloMemoriza, "VentanaMemoriza", None)
                if Consola is not None and Consola.winfo_exists():
                    self.Inicio.ActivarRail("Consola")
                else:
                    self.Inicio.ActivarRail(None)

            Ventana.bind("<Destroy>", AlCerrar, add="+")
        except tk.TclError:
            pass

    def _CerrarSeccionAnterior(self, Nueva):
        """Una sola ventana de sección a la vez.

        No cierra la ventana principal, la consola ni los diálogos modales:
        solo reemplaza la sección anterior (Manuales, Cuadernos, Calendario,
        Ajustes, Perfiles, Configuración o Historial).
        """
        Anterior = self._VentanaSeccion
        self._VentanaSeccion = Nueva
        if Anterior is None or Anterior is Nueva:
            return
        try:
            if Anterior.winfo_exists():
                Anterior.destroy()
        except tk.TclError:
            pass

    def _ConfigCambiada(self):
        PrecalentarEnSegundoPlano(Forzar=True)
        if self._ModuloMemoriza is not None:
            self._ModuloMemoriza.ConfigCambiada()
        self.Inicio.refrescar()

    def _ConstruirUI(self):
        self.Inicio = Inicio(
            self, self.BaseDatos,
            AlConsola=self.AbrirConsola,
            AlManuales=self.AbrirManuales,
            AlAjustes=self.AbrirAjustes,
            AlHistorial=self.AbrirHistorial,
            AlCalendario=self.AbrirCalendario,
            AlCuadernos=self.AbrirCuadernos,
            AlTema=self.AlternarTema,
            AlIA=self.AbrirMenuIA,
        )
        self.Inicio.pack(fill=tk.BOTH, expand=True)
        self.Inicio.focus_set()

    def ReconstruirUI(self):
        for Hijo in list(self.winfo_children()):
            if isinstance(Hijo, tk.Toplevel):
                continue
            try:
                Destruir = getattr(Hijo, "destruir", None)
                if callable(Destruir):
                    Destruir()
                else:
                    Hijo.destroy()
            except tk.TclError:
                pass
        self._ConstruirUI()

    def _PedirNombre(self):
        try:
            Guardado = LimpiarNombre(self.BaseDatos.LeerAjuste("nombre_usuario"))
            YaPreguntado = self.BaseDatos.LeerAjuste("nombre_pedido") is not None
        except sqlite3.Error:
            logging.exception("No se pudo leer el nombre de la base de datos")
            Guardado, YaPreguntado = "", True
        state.NombreUsuario = Guardado or NombrePredeterminado
        if YaPreguntado:
            return
        Nombre = PedirNombreDialogo(self, "Bienvenido", "¿Cómo quieres que te llame?")
        try:
            if Nombre is not None:
                self.BaseDatos.GuardarAjuste("nombre_usuario", Nombre)
            self.BaseDatos.GuardarAjuste("nombre_pedido", "1")
        except sqlite3.Error:
            logging.exception("No se pudo guardar el nombre en la base de datos")
        if Nombre is not None:
            state.NombreUsuario = Nombre or NombrePredeterminado

    def _ActualizarHora(self):
        self._TareaHora = None
        try:
            self.Inicio.actualizar_hora()
        except Exception:
            logging.exception("No se pudo actualizar la hora de Inicio")
        try:
            self._TareaHora = self.after(30000, self._ActualizarHora)
        except tk.TclError:
            pass

    def AlCerrar(self):
        if getattr(Controlador, "CierreBloqueado", False):
            return
        if self._TareaHora is not None:
            try:
                self.after_cancel(self._TareaHora)
            except tk.TclError:
                pass
            self._TareaHora = None
        self.Recordatorios.Detener()
        if self._ModuloMemoriza is not None:
            for Nombre in ("_PararVenus", "_Cancelar"):
                Evento = getattr(self._ModuloMemoriza, Nombre, None)
                if Evento is not None:
                    Evento.set()
        try:
            from ia.codigo.web.motor_web import HiloNavegador
            HiloNavegador.CerrarTodo()
        except Exception:
            logging.exception("No se pudo cerrar el navegador web")
        try:
            from ia.codigo.web.navegador_real import CerrarTodos as CerrarNavegadores
            CerrarNavegadores()
        except Exception:
            logging.exception("No se pudieron cerrar los navegadores espejo")
        try:
            from ia.codigo import procesos
            procesos.CerrarTodos()
        except Exception:
            logging.exception("No se pudieron cerrar los procesos hijos")
        try:
            CerrarServicio()
        except Exception:
            logging.exception("No se pudo cerrar el servicio de captura")
        if self._ModuloMemoriza is not None:
            try:
                self._ModuloMemoriza.GuardarConversacionAutomatica()
            except Exception:
                logging.exception("No se pudo guardar el chat al cerrar la app")
        try:
            self.BaseDatos.Cerrar()
        except Exception:
            logging.exception("Error al cerrar la base de datos")
        self.destroy()
