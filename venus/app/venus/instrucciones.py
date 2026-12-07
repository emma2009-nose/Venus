"""Plantillas de instrucciones reutilizables («usar rápido»).

Las instrucciones de un chat se guardan por conversación en la base de datos.
Estas plantillas son otra cosa: un texto con nombre que se guarda una vez y se
aplica a cualquier chat con un clic.

Cada plantilla es un ``.txt`` en ``config.RutaInstrucciones``
(``~/.venus/instrucciones/``, o ``VENUS_DIR_INSTRUCCIONES``). El nombre visible
es el nombre del archivo (sin ``.txt``), así que se pueden crear, editar o
borrar desde el explorador sin abrir la app.

El orden de la lista es por último uso: ``MarcarUso()`` toca la fecha del
archivo y ``Listar()`` ordena por ella. Lo más usado queda arriba solo.
"""
import os
import time
from pathlib import Path

from . import config

# Caracteres que no pueden formar parte de un nombre de archivo.
_PROHIBIDOS = '<>:"/\\|?*'

LargoMaximoNombre = 60


def Carpeta():
    """Carpeta de plantillas (se crea al guardar)."""
    return Path(config.RutaInstrucciones)


def LimpiarNombre(Nombre):
    """Nombre de plantilla utilizable como archivo.

    Colapsa espacios, quita separadores de ruta y caracteres de control, y
    recorta a ``LargoMaximoNombre``. Devuelve "" si no queda nada.
    """
    Texto = " ".join(str(Nombre or "").split())
    Texto = "".join(C for C in Texto
                    if C not in _PROHIBIDOS and ord(C) >= 32)
    return Texto.strip(" .")[:LargoMaximoNombre]


def RutaDe(Nombre):
    """Ruta del archivo de una plantilla (no comprueba que exista)."""
    return Carpeta() / f"{LimpiarNombre(Nombre)}.txt"


def Existe(Nombre):
    return RutaDe(Nombre).is_file()


def _Archivos():
    Directorio = Carpeta()
    try:
        if not Directorio.is_dir():
            return []
        return [R for R in Directorio.iterdir()
                if R.is_file() and R.suffix.lower() == ".txt"
                and not R.name.startswith(".")]
    except OSError:
        return []


def Listar():
    """Nombres de las plantillas, de la más usada recientemente a la menos."""
    Ordenadas = []
    for Ruta in _Archivos():
        try:
            Ordenadas.append((-Ruta.stat().st_mtime, Ruta.stem))
        except OSError:
            continue
    Ordenadas.sort()
    return [Nombre for _Fecha, Nombre in Ordenadas]


def Leer(Nombre):
    """Texto de la plantilla, o "" si no existe o no se puede leer."""
    try:
        return RutaDe(Nombre).read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def Guardar(Nombre, Texto):
    """Crea o sobrescribe una plantilla. Devuelve su ruta.

    Escribe a un temporal y lo mueve, para no dejar el archivo a medias si la
    app se cierra durante el guardado.
    """
    Nombre = LimpiarNombre(Nombre)
    if not Nombre:
        raise ValueError("Ponle un nombre a la plantilla.")
    Texto = (Texto or "").strip()
    if not Texto:
        raise ValueError("La plantilla está vacía: no hay nada que guardar.")
    Destino = RutaDe(Nombre)
    Directorio = Destino.parent
    Directorio.mkdir(parents=True, exist_ok=True)
    Temporal = Directorio / f".{Nombre}.tmp"
    Temporal.write_text(Texto + "\n", encoding="utf-8")
    os.replace(Temporal, Destino)
    return Destino


def Eliminar(Nombre):
    """Borra la plantilla. True si existía."""
    Ruta = RutaDe(Nombre)
    if not Ruta.is_file():
        return False
    try:
        Ruta.unlink()
        return True
    except OSError:
        return False


def MarcarUso(Nombre):
    """Mueve la plantilla al principio de la lista (toca su fecha).

    La fecha se fuerza a ser mayor que la de cualquier otra plantilla: si dos
    archivos se guardan en el mismo instante (o el sistema de archivos redondea
    a segundos), el «último usado» seguiría sin distinguirse.
    """
    Ruta = RutaDe(Nombre)
    try:
        Ahora = time.time()
        Maxima = max((R.stat().st_mtime for R in _Archivos() if R != Ruta),
                     default=0.0)
        os.utime(Ruta, (Ahora, max(Ahora, Maxima + 1.0)))
    except OSError:
        pass


def ImportarPromptsAntiguos():
    """Importa los prompt_1/2 de cada IA como instrucciones reutilizables.

    Idempotente: si la instrucción ya existe con ese nombre, no la toca.
    """
    try:
        from ia.codigo.proveedores import Ids, Roles, RutaPrompts
    except Exception:
        return []
    Importados = []
    for IdIA in Ids:
        Rol = (Roles.get(IdIA) or {}).get("clave", "")
        if Rol not in ("P", "C", "R1", "R2"):
            continue
        for Numero in (1, 2):
            Ruta = RutaPrompts(IdIA) / f"prompt_{Numero}.txt"
            try:
                Texto = Ruta.read_text(encoding="utf-8").strip()
            except OSError:
                continue
            if not Texto:
                continue
            Nombre = f"{Rol} · antiguo prompt {Numero}"
            if Existe(Nombre):
                continue
            Guardar(Nombre, Texto)
            Importados.append(Nombre)
    return Importados


def CrearDesdeTexto(Texto, Sugerencia="instrucciones"):
    """Nombre libre a partir de la primera línea del texto.

    Sirve para proponer un nombre en el diálogo de guardado.
    """
    Primera = next(
        (L for L in (Texto or "").splitlines() if L.strip()), Sugerencia)
    return LimpiarNombre(Primera.strip("#-* ")) or Sugerencia
