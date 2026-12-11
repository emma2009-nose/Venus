import logging
import sys
import tkinter as tk
from pathlib import Path

from ia.codigo.proveedores import Completa

from . import state
from .config import VersionApp
from .database import BaseDatos
from .logging_setup import ConfigurarLogging, InstalarRegistroErroresUI
from .reminders import EjecutarAviso
from .system import EsWine
from .theme import AplicarTema, ElegirFuenteMono
from .ui.config_ias import VentanaConfigIA
from .ui.main import VentanaPrincipal


def _ConfigurarIAsAntesDeAbrir(BaseDatos):
    """Muestra la pantalla de APIs/modelos si toca. False = el usuario salió."""
    if BaseDatos.LeerAjuste("mostrar_config_ias") == "0":
        return True
    if Completa((4,)):
        return True

    Raiz = tk.Tk()
    Raiz.withdraw()
    ElegirFuenteMono()
    AplicarTema(Raiz)
    Ventana = VentanaConfigIA(Raiz, BaseDatos, Obligatoria=True)
    Raiz.mainloop()
    Continuar = Ventana.Continuar
    Raiz.destroy()
    return Continuar


_Vigilante = None


def Main():
    ConfigurarLogging()
    InstalarRegistroErroresUI()
    logging.info("Venus %s | Wine=%s | frozen=%s | notify-send=%s",
                 VersionApp, EsWine(), getattr(sys, "frozen", False),
                 Path("Z:/usr/bin/notify-send").exists())
    if len(sys.argv) >= 3 and sys.argv[1] == "--aviso":
        EjecutarAviso(sys.argv[2])
        return

    try:
        from .migracion import MigrarCarpetasAntiguas
        MigrarCarpetasAntiguas()
    except Exception:
        logging.exception("No se pudieron migrar las carpetas antiguas")

    try:
        from .instrucciones import ImportarPromptsAntiguos
        Importados = ImportarPromptsAntiguos()
        if Importados:
            logging.info("Instrucciones importadas de prompts antiguos: %s",
                         ", ".join(Importados))
    except Exception:
        logging.exception("No se pudieron importar los prompts antiguos")

    global _Vigilante
    try:
        from ia.codigo.promptos.watcher import Vigilante
        _Vigilante = Vigilante()
        _Vigilante.Iniciar()
    except Exception:
        logging.exception("No se pudo iniciar el vigilante de prompts")

    BaseDatosObj = BaseDatos()
    try:
        state.NombreUsuario = (
            BaseDatosObj.LeerAjuste("nombre_usuario") or state.NombreUsuario)
    except Exception:
        logging.exception("No se pudo leer el nombre del usuario")

    try:
        Continuar = _ConfigurarIAsAntesDeAbrir(BaseDatosObj)
    except Exception:
        logging.exception("No se pudo abrir la configuración de IAs")
        Continuar = True

    if not Continuar:
        BaseDatosObj.Cerrar()
        return

    App = VentanaPrincipal(BaseDatosObj)
    App.mainloop()


if __name__ == "__main__":
    Main()
