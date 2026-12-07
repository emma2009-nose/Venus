"""Selector de archivos para Venus.

En Linux usa el dialogo nativo del sistema (zenity o kdialog): grande, con
vista previa y filtros completos. Si no hay ninguno, o en Windows/macOS, usa el
dialogo de Tk (en Linux se agranda y se abre sobre la ventana que lo pide).
Recuerda la ultima carpeta usada y, la primera vez, abre en Descargas.
"""
import logging
import shutil
import subprocess
import sys
import tkinter as tk
from pathlib import Path
from tkinter import filedialog

from ia.codigo import procesos

_Ultima = None


def _CarpetaInicial():
    if _Ultima and Path(_Ultima).is_dir():
        return str(_Ultima)
    Casa = Path.home()
    for Nombre in ("Descargas", "Downloads", "Documentos", "Documents"):
        if (Casa / Nombre).is_dir():
            return str(Casa / Nombre)
    return str(Casa)


def _AmbasCajas(Patrones):
    """'*.pdf' -> '*.pdf *.PDF' (los filtros nativos distinguen mayusculas)."""
    Salida = []
    for P in Patrones.split():
        Salida.append(P)
        if P.startswith("*.") and P[2:].isalnum():
            Salida.append("*." + P[2:].upper())
    return " ".join(Salida)


def _Ejecutar(Parent, Cmd):
    """Corre el selector externo sin congelar la ventana (GNOME avisaria 'no responde')."""
    Proc = subprocess.Popen(Cmd, stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL, text=True)
    procesos.Registrar(Proc)
    Listo = tk.BooleanVar(master=Parent, value=False)

    def Revisar():
        if Proc.poll() is not None:
            Listo.set(True)
        else:
            Parent.after(80, Revisar)

    try:
        Revisar()
        Parent.wait_variable(Listo)
    except tk.TclError:
        Proc.kill()
        raise
    try:
        Salida, _ = Proc.communicate()
        return Proc.returncode, Salida
    finally:
        procesos.Olvidar(Proc)


def _Nativo(Parent, Titulo, Filtros, Carpeta):
    """Devuelve lista de rutas, () si el usuario cancela, o None si no hay selector."""
    if not sys.platform.startswith("linux"):
        return None
    Zenity, Kdialog = shutil.which("zenity"), shutil.which("kdialog")
    if Zenity:
        Cmd = [Zenity, "--file-selection", "--multiple", "--separator=\n",
               f"--title={Titulo}", f"--filename={Carpeta}/"]
        for Nombre, Patrones in Filtros:
            Cmd.append(f"--file-filter={Nombre} | {_AmbasCajas(Patrones)}")
    elif Kdialog:
        Cmd = [Kdialog, "--title", Titulo, "--multiple", "--separate-output",
               "--getopenfilename", Carpeta,
               "\n".join(f"{N} ({_AmbasCajas(P)})" for N, P in Filtros)]
    else:
        return None
    try:
        Codigo, Salida = _Ejecutar(Parent, Cmd)
    except (OSError, tk.TclError):
        return None
    if Codigo == 1:
        return ()
    if Codigo != 0:
        logging.warning("El selector nativo fallo (codigo %s); se usa el de Tk.", Codigo)
        return None
    return [L for L in Salida.splitlines() if L.strip()]


def _AgrandarTk(Parent):
    try:
        for W in Parent.winfo_children():
            if W.winfo_class() == "TkFDialog":
                W.geometry("920x600")
                break
    except tk.TclError:
        pass


def ElegirArchivos(Parent, Titulo, Filtros):
    """Muestra el selector (varios archivos). Devuelve una lista de rutas, vacia si se cancela.

    Filtros: [(nombre, "*.txt *.pdf"), ...]; el primero es el que se muestra al abrir.
    """
    global _Ultima
    Carpeta = _CarpetaInicial()
    Rutas = _Nativo(Parent, Titulo, Filtros, Carpeta)
    if Rutas is None:
        Parent.after(150, lambda: _AgrandarTk(Parent))
        Elegidas = filedialog.askopenfilenames(
            parent=Parent, title=Titulo, initialdir=Carpeta, filetypes=Filtros)
        if isinstance(Elegidas, str):
            Elegidas = Parent.tk.splitlist(Elegidas)
        Rutas = list(Elegidas)
    if Rutas:
        _Ultima = str(Path(Rutas[0]).parent)
    return Rutas
