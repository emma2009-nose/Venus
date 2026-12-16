"""Adjuntos de Planifica: imágenes y documentos.

Reutiliza la lectura de documentos de los manuales y prepara las imágenes
para las IAs que admiten visión. Los archivos se copian a una carpeta estable
para poder reabrir un historial sin depender del archivo original.
"""
import base64
import logging
import mimetypes
import re
import shutil
import uuid
from io import BytesIO
from pathlib import Path

from .config import DirDatos
from .rag import Extensiones as ExtensionesDocumento, TextoManuales

try:
    from PIL import Image, ImageOps
except ImportError:  # pragma: no cover - depende del entorno
    Image = ImageOps = None

ExtensionesImagen = (".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp")
ExtensionesCompatibles = tuple(sorted(ExtensionesDocumento)) + ExtensionesImagen
CarpetaAdjuntos = DirDatos / "planifica_adjuntos"


def TipoAdjunto(Ruta):
    """Devuelve «imagen», «documento» o None según la extensión."""
    Sufijo = Path(str(Ruta or "")).suffix.lower()
    if Sufijo in ExtensionesImagen:
        return "imagen"
    if Sufijo in ExtensionesDocumento:
        return "documento"
    return None


def EsImagen(Ruta):
    return TipoAdjunto(Ruta) == "imagen"


def EsDocumento(Ruta):
    return TipoAdjunto(Ruta) == "documento"


def _NombreSeguro(Nombre):
    Nombre = Path(str(Nombre or "archivo")).name.strip() or "archivo"
    Nombre = re.sub(r"[^\w.\-áéíóúüñÁÉÍÓÚÜÑ ()]+", "_", Nombre)
    return Nombre[:120].strip() or "archivo"


def CopiarAdjunto(Ruta, Carpeta=None):
    """Copia un archivo a la carpeta de adjuntos con un nombre único."""
    Origen = Path(Ruta)
    if not Origen.is_file():
        raise OSError(f"No se encontró el archivo «{Origen.name}».")
    DestinoBase = Path(Carpeta) if Carpeta is not None else CarpetaAdjuntos
    DestinoBase.mkdir(parents=True, exist_ok=True)
    Nombre = _NombreSeguro(Origen.name)
    Destino = DestinoBase / f"{uuid.uuid4().hex[:10]}-{Nombre}"
    shutil.copy2(Origen, Destino)
    return Destino


def DatosAdjunto(Ruta, Nombre=None):
    """Metadatos compatibles con TarjetaAdjunto y con el historial."""
    Ruta = Path(Ruta)
    try:
        Tamano = Ruta.stat().st_size
    except OSError:
        Tamano = 0
    return {
        "n": str(Nombre or Ruta.name),
        "t": Ruta.suffix.lower(),
        "s": Tamano,
        "r": str(Ruta.resolve()),
    }


_TextoPlano = {".txt", ".md", ".csv", ".json", ".html", ".htm", ".mm"}


def TextoDocumentos(Rutas, MaxCaracteres=20000):
    """Extrae el texto de los documentos adjuntos (no de las imágenes).

    TextoManuales descarta trozos de menos de 40 caracteres; para un archivo
    corto que el usuario adjunta a propósito se usa su texto tal cual.
    """
    Partes = []
    Total = 0
    for Ruta in [Path(R) for R in (Rutas or []) if EsDocumento(R)]:
        Restante = MaxCaracteres - Total
        if Restante <= 0:
            break
        Texto = ""
        try:
            Texto = TextoManuales([Ruta], MaxCaracteres=Restante)
        except Exception:
            logging.exception("No se pudo extraer el documento %s", Ruta)
        if not Texto and Ruta.suffix.lower() in _TextoPlano:
            try:
                Texto = Ruta.read_text(encoding="utf-8", errors="replace")
            except OSError:
                logging.exception("No se pudo leer el texto %s", Ruta)
                Texto = ""
            if Texto:
                Texto = f"[Archivo: {Ruta.name}]\n" + Texto
        if not Texto:
            Texto = (f"[Archivo adjunto: {Ruta.name}]\n"
                     "(No se pudo extraer texto de este archivo.)")
        Texto = Texto[:Restante]
        Partes.append(Texto)
        Total += len(Texto)
    return "\n\n---\n\n".join(Partes)


def DataUrlImagen(Ruta, MaxLado=1600):
    """Convierte una imagen en data URL; reduce fotos grandes con Pillow."""
    Ruta = Path(Ruta)
    if not Ruta.is_file():
        raise OSError(f"No se encontró la imagen «{Ruta.name}».")
    Sufijo = Ruta.suffix.lower()
    if Image is None:
        Mime = mimetypes.guess_type(Ruta.name)[0] or "image/png"
        if not Mime.startswith("image/"):
            raise OSError(
                f"No sé leer la imagen «{Ruta.name}» sin la librería Pillow.")
        return ("data:" + Mime + ";base64,"
                + base64.b64encode(Ruta.read_bytes()).decode("ascii"))
    try:
        with Image.open(Ruta) as Original:
            Original.seek(0)
            if ImageOps is not None:
                Imagen = ImageOps.exif_transpose(Original)
            else:
                Imagen = Original.copy()
            if Imagen.mode == "P":
                Imagen = Imagen.convert("RGBA")
            Formato = "PNG" if Sufijo in (".png", ".gif") else "JPEG"
            if Formato == "JPEG":
                if Imagen.mode in ("RGBA", "LA") or "transparency" in Imagen.info:
                    Fondo = Image.new("RGB", Imagen.size, (255, 255, 255))
                    ConAlfa = Imagen.convert("RGBA")
                    Fondo.paste(ConAlfa, mask=ConAlfa.split()[-1])
                    Imagen = Fondo
                elif Imagen.mode != "RGB":
                    Imagen = Imagen.convert("RGB")
            elif Imagen.mode not in ("RGB", "RGBA"):
                Imagen = Imagen.convert("RGBA")
            Imagen.thumbnail((MaxLado, MaxLado))
            Buf = BytesIO()
            if Formato == "PNG":
                Imagen.save(Buf, format="PNG", optimize=True)
                Mime = "image/png"
            else:
                Imagen.save(Buf, format="JPEG", quality=84, optimize=True)
                Mime = "image/jpeg"
            Datos = Buf.getvalue()
    except Exception as E:
        logging.exception("No se pudo preparar la imagen %s", Ruta)
        raise OSError(f"No se pudo leer la imagen «{Ruta.name}»: {E}") from E
    return f"data:{Mime};base64,{base64.b64encode(Datos).decode('ascii')}"
