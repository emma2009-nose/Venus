"""Zona gris controlada: consentimiento, política, auditoría, kill switch
y verificación humana (CAPTCHA/quiz).

Reglas de diseño:

- Nunca se resuelve un reto ni se escriben credenciales: si aparece una
  verificación humana, se avisa al usuario y se espera (5 min por defecto).
- Si no se resuelve a tiempo, la operación se cancela **sin cerrar el
  navegador**: la pestaña y la sesión quedan para que el usuario termine.
- Todo lo que hace el puente queda en una tabla de auditoría.
- El kill switch es un archivo: si existe, se cancela lo que esté en curso.
"""
from __future__ import annotations

import json
import logging
import os
import shutil
import sqlite3
import subprocess
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse

RUTA_CONFIG = Path.home() / ".venus" / "vision.json"
RUTA_PARAR = Path.home() / ".venus" / "vision_parar"
RUTA_AVISOS = Path.home() / ".venus" / "avisos_vision.log"
RUTA_CAPTURAS = Path.home() / ".venus" / "vision_capturas"

DEFECTO = {
    "habilitado": True,
    "seco": False,
    "captcha_espera": 300,   # 5 minutos
    "sitios": [],            # vacío = cualquiera (menos seguro)
}

#: Selectores que delatan una verificación humana.
DESAFIOS = (
    "iframe[src*='recaptcha']",
    "iframe[src*='hcaptcha']",
    "iframe[src*='turnstile']",
    "div[class*='captcha' i]",
    "text=/verific\\w* que eres humano/i",
    "text=/verify you are human/i",
    "text=/complete the quiz/i",
    "text=/resuelve (el )?(quiz|acertijo)/i",
)


class VisionError(RuntimeError):
    """Base de los errores controlados del modo visión."""


class Detenido(VisionError):
    """El usuario activó el kill switch."""


class DesafioPendiente(VisionError):
    """Hay una verificación humana sin resolver."""


def _RutaBd():
    try:
        from venus.config import RutaArchivoBd
        return Path(RutaArchivoBd)
    except Exception:
        return Path.home() / ".venus" / "venus.db"


def Config():
    """Configuración de visión (archivo + valores por defecto)."""
    Datos = dict(DEFECTO)
    try:
        with open(RUTA_CONFIG, "r", encoding="utf-8") as F:
            Leido = json.load(F)
        if isinstance(Leido, dict):
            Datos.update({K: V for K, V in Leido.items() if K in DEFECTO})
    except (OSError, ValueError):
        pass
    Sitios = Datos.get("sitios")
    Datos["sitios"] = [str(S).strip().lower() for S in Sitios
                       if str(S).strip()] if isinstance(Sitios, list) else []
    return Datos


def Habilitado():
    return bool(Config().get("habilitado", True))


def Seco():
    """True = no enviar; solo preparar y capturar (dry-run)."""
    return bool(Config().get("seco", False))


def Permitido(Url):
    """(bool, motivo): si la URL cae dentro de la lista blanca."""
    if not Habilitado():
        return False, "el modo visión está desactivado en vision.json"
    Sitios = Config()["sitios"]
    if not Sitios:
        return True, ""
    Host = (urlparse(Url or "").hostname or "").lower()
    if not Host:
        return False, "URL sin dominio"
    for Sitio in Sitios:
        if Host == Sitio or Host.endswith("." + Sitio):
            return True, ""
    return False, (f"«{Host}» no está en la lista de sitios permitidos "
                   f"({', '.join(Sitios)}). Añádelo en vision.json.")


def Parado():
    """Kill switch: si el archivo existe, hay que detenerse."""
    return RUTA_PARAR.exists()


def Parar(Motivo=""):
    try:
        RUTA_PARAR.parent.mkdir(parents=True, exist_ok=True)
        RUTA_PARAR.write_text(
            f"{datetime.now().isoformat(timespec='seconds')} {Motivo}\n",
            encoding="utf-8")
    except OSError:
        logging.exception("No se pudo escribir el kill switch")


def Reanudar():
    try:
        RUTA_PARAR.unlink()
    except OSError:
        pass


def Comprobar():
    """Lanza Detenido si el kill switch está activo."""
    if Parado():
        raise Detenido("Cancelado por el usuario (kill switch de visión).")


def _Tabla(Con):
    Con.execute("""
        CREATE TABLE IF NOT EXISTS vision_acciones (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ts TEXT NOT NULL,
            sitio TEXT NOT NULL,
            accion TEXT NOT NULL,
            detalle TEXT NOT NULL DEFAULT '',
            resultado TEXT NOT NULL DEFAULT 'ok'
        )
    """)


def Auditar(Sitio, Accion, Detalle="", Resultado="ok"):
    """Registra una acción en la tabla de auditoría (nunca rompe la llamada)."""
    try:
        Con = sqlite3.connect(str(_RutaBd()), timeout=3)
        try:
            Con.execute("PRAGMA busy_timeout=3000")
            _Tabla(Con)
            Con.execute(
                "INSERT INTO vision_acciones (ts, sitio, accion, detalle, "
                "resultado) VALUES (?, ?, ?, ?, ?)",
                (datetime.now().isoformat(timespec="seconds"),
                 str(Sitio), str(Accion), str(Detalle)[:500], str(Resultado)))
            Con.commit()
        finally:
            Con.close()
    except Exception:
        logging.exception("No se pudo auditar la acción de visión")


def _Notificador():
    return shutil.which("notify-send")


def Notificar(Titulo, Texto):
    """Notificación de escritorio + registro en el archivo de avisos."""
    Linea = (f"{datetime.now().isoformat(timespec='seconds')} "
             f"[{Titulo}] {Texto}")
    try:
        RUTA_AVISOS.parent.mkdir(parents=True, exist_ok=True)
        with open(RUTA_AVISOS, "a", encoding="utf-8") as F:
            F.write(Linea + "\n")
    except OSError:
        logging.exception("No se pudo registrar el aviso de visión")
    Comando = _Notificador()
    if not Comando:
        logging.warning("[VISIÓN] %s", Linea)
        return False
    try:
        subprocess.run(
            [Comando, "-a", "Venus", "-u", "critical", "-t", "15000",
             Titulo, Texto],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            timeout=5, check=False)
        return True
    except Exception:
        logging.exception("No se pudo lanzar la notificación")
        return False


def DetectarDesafio(Pagina):
    """Devuelve el selector del reto visible, o "" si no hay."""
    for Selector in DESAFIOS:
        try:
            Loc = Pagina.locator(Selector)
            if Loc.count() and Loc.first.is_visible():
                return Selector
        except Exception:
            continue
    return ""


def EsperarDesafio(Pagina, Sitio, Espera=None):
    """Espera a que el usuario resuelva el reto. Lanza si no puede seguirse.

    - Detenido: kill switch activo.
    - DesafioPendiente: pasó el tiempo (5 min por defecto) sin resolverse.
    """
    Selector = DetectarDesafio(Pagina)
    if not Selector:
        return ""
    Espera = int(Config()["captcha_espera"] if Espera is None else Espera)
    Minutos = max(1, Espera // 60)
    Notificar(
        "Venus necesita tu ayuda",
        f"El sitio {Sitio} pide una verificación humana. Complétala en el "
        f"navegador; Venus espera {Minutos} min. Si no, se cancela el envío.")
    Auditar(Sitio, "captcha", Selector, "esperando")
    Inicio = time.monotonic()
    while time.monotonic() - Inicio < Espera:
        Comprobar()
        time.sleep(2)
        if not DetectarDesafio(Pagina):
            Auditar(Sitio, "captcha", Selector, "resuelto")
            return Selector
    Auditar(Sitio, "captcha", Selector, "timeout")
    raise DesafioPendiente(
        f"Verificación humana sin resolver en «{Sitio}» tras {Minutos} min. "
        "Se canceló el envío; el navegador queda abierto para que la "
        "completes y vuelvas a intentarlo.")


def CapturarParaRevision(Pagina, Sitio):
    """Captura el estado actual para el modo seco (dry-run). Devuelve la ruta."""
    try:
        RUTA_CAPTURAS.mkdir(parents=True, exist_ok=True)
        Nombre = (f"{Sitio or 'sitio'}-"
                  f"{datetime.now().strftime('%Y%m%d-%H%M%S')}.png")
        Ruta = RUTA_CAPTURAS / Nombre
        Pagina.screenshot(path=str(Ruta))
        return str(Ruta)
    except Exception:
        logging.exception("No se pudo capturar para revisión")
        return ""
