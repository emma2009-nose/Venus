# VENUS_WEB_BRIDGE_DISPATCH: si el binario congelado se relanza con los
# argumentos de web_bridge.py (AbrirSesion/Llamar), ejecutar el puente en
# este mismo proceso en vez de arrancar la GUI. Fix del botón
# "Abrir navegador" (sys.executable apunta al binario en PyInstaller).
import sys as _V_SYS
_V_ARGV = _V_SYS.argv[1:]
_V_ES_PUENTE = (
    len(_V_ARGV) > 0
    and (
        _V_ARGV[0].endswith("web_bridge.py")
        or "--solo-abrir" in _V_ARGV
        or "--url" in _V_ARGV
        or "--perfil" in _V_ARGV
    )
)
if _V_ES_PUENTE:
    if _V_ARGV and _V_ARGV[0].endswith("web_bridge.py"):
        _V_SYS.argv = ["web_bridge.py"] + _V_ARGV[1:]
    else:
        _V_SYS.argv = ["web_bridge.py"] + _V_ARGV
    import web_bridge as _V_WB
    raise SystemExit(_V_WB.main())

import logging
import sys

# El temporizador nativo del calendario se ejecuta cada 15 s. Evitamos cargar
# la interfaz y los proveedores de IA en ese proceso de fondo.
if len(sys.argv) >= 2 and sys.argv[1] == "--aviso-calendario":
    from .logging_setup import ConfigurarLogging
    from .reminders import RevisarEventosCalendario
    ConfigurarLogging()
    RevisarEventosCalendario()
    raise SystemExit(0)

import tkinter as tk
from pathlib import Path

from ia.codigo.proveedores import Completa

from . import state
from .config import VersionApp
from .database import BaseDatos
from .logging_setup import ConfigurarLogging, InstalarRegistroErroresUI
from .reminders import EjecutarAviso, RevisarEventosCalendario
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
    if len(sys.argv) >= 2 and sys.argv[1] == "--aviso-calendario":
        RevisarEventosCalendario()
        return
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
