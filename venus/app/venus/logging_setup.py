import logging
import sys
import traceback
import tkinter as tk

from .config import DirDatos, RutaLog


def ConfigurarLogging():
    try:
        DirDatos.mkdir(parents=True, exist_ok=True)
        logging.basicConfig(
            filename=RutaLog,
            level=logging.INFO,
            format="%(asctime)s [%(levelname)s] %(message)s",
            encoding="utf-8",
        )
    except OSError:
        logging.basicConfig(level=logging.INFO)


def InstalarRegistroErroresUI():
    """Guarda en el log los errores que ocurren dentro de callbacks de Tk.

    Sin esto, un fallo al pulsar un botón o abrir una ventana solo aparece en
    la terminal desde la que se lanzó Venus. Así queda registrado en
    ``~/.venus/venus.log`` para poder diagnosticarlo después.
    """

    def Reportar(exc, valor, tb):
        Texto = "".join(traceback.format_exception(exc, valor, tb))
        logging.error("Error en la interfaz:\n%s", Texto)
        try:
            sys.stderr.write(Texto)
        except Exception:
            pass

    tk.Tk.report_callback_exception = staticmethod(Reportar)
