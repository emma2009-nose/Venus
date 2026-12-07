import logging
import sqlite3
import tkinter as tk

from .. import state
from ..config import NombrePredeterminado, RutaTema
from ..database import BaseDatos
from ..reminders import Recordatorios
from ..text import LimpiarNombre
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
        self.withdraw()
        self._PedirNombre()
        self.deiconify()

        self.Recordatorios = Recordatorios(self, self.BaseDatos)
        self._ConstruirUI()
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
        AlFrente(self.ModuloMemoriza.VentanaMemoriza,
                 getattr(self.ModuloMemoriza, "CampoEntrada", None))

    def AbrirManuales(self):
        self.ModuloManuales.MostrarVentanaManuales()
        AlFrente(self.ModuloManuales.VentanaManuales)

    def AbrirAjustes(self):
        self.ModuloAjustes.MostrarVentanaAjustes()
        AlFrente(self.ModuloAjustes.VentanaAjustes)

    def AbrirMenuIA(self):
        """Menú IA (perfiles / APIs / carpeta) sin pasar por Ajustes."""
        self.ModuloAjustes.MenuIa(self)

    def AbrirHistorial(self):
        """Solo la ventana de historial (sin abrir la consola detrás)."""
        self.Historial = VentanaHistorial(
            self, self.BaseDatos, AlAbrir=self.AbrirConversacion)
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
            return
        self._Cuadernos = VentanaNotasProfesor(self)
        AlFrente(self._Cuadernos.Ventana)

    def AbrirCalendario(self):
        if self._Calendario is not None and self._Calendario.Ventana.winfo_exists():
            self._Calendario.Ventana.lift()
            return
        self._Calendario = VentanaCalendario(self)
        AlFrente(self._Calendario.Ventana)

    def AbrirPerfiles(self):
        if self._Perfiles is not None and self._Perfiles.Ventana.winfo_exists():
            self._Perfiles.Ventana.lift()
            return
        self._Perfiles = VentanaPerfiles(
            self, self.BaseDatos,
            AlCambiar=self._ConfigCambiada,
            AbrirConfig=self.AbrirConfigIA)
        AlFrente(self._Perfiles.Ventana)

    def AbrirConfigIA(self):
        if self._ConfigIA is not None and self._ConfigIA.VentanaConfig.winfo_exists():
            self._ConfigIA.VentanaConfig.lift()
            return
        self._ConfigIA = VentanaConfigIA(
            self, self.BaseDatos, AlGuardar=self._ConfigCambiada, Obligatoria=False)
        AlFrente(self._ConfigIA.VentanaConfig)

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
