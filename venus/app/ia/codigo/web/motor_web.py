"""Motor de inferencia por interfaz web (Playwright).

Modo Web: en vez de hablar con una API, se abre la web de la IA en un navegador
visible, se pega el mensaje del usuario TAL CUAL y se lee la respuesta.

  - La URL del slot es la web a la que se le pregunta (gemini/claude/deepseek).
  - No hace falta clave API: la sesión se inicia a mano en el navegador.
  - El texto se pega verbatim, sin reformular.
"""
import json
import logging
import os
import queue
import subprocess
import sys
import threading
import time
from concurrent.futures import Future
from pathlib import Path
from urllib.parse import urlparse


class ErrorWeb(Exception):
    """Fallo específico de la inferencia web, con un ``Tipo`` tipado."""

    def __init__(self, Tipo, Mensaje):
        super().__init__(Mensaje)
        self.Tipo = Tipo  # sesion | verificacion | limite | adaptador | timeout | navegador


def _TimeoutPlaywright():
    try:
        from playwright.sync_api import TimeoutError
        return TimeoutError
    except ImportError:
        return Exception


def CarpetaAdaptadores():
    """Carpeta del usuario (tiene prioridad sobre la empaquetada)."""
    try:
        from venus import config
        return Path(config.DirIAs) / "web_adaptadores"
    except Exception:
        return Path.home() / ".venus" / "ias" / "web_adaptadores"


def CarpetaAdaptadoresEmpaquetados():
    return Path(__file__).resolve().parent / "adaptadores"


def _LeerJson(Ruta):
    try:
        with open(Ruta, "r", encoding="utf-8") as F:
            Datos = json.load(F)
        return Datos if isinstance(Datos, dict) else {}
    except (OSError, ValueError):
        return {}


def SitioDeUrl(Url):
    """Deduce el sitio (adaptador) a partir del dominio de la URL."""
    Host = (urlparse(Url or "").hostname or "").lower()
    if not Host:
        return ""
    if "gemini" in Host or "google" in Host:
        return "gemini"
    if "claude" in Host or "anthropic" in Host:
        return "claude"
    if "deepseek" in Host:
        return "deepseek"
    return ""


def CargarAdaptador(Sitio):
    """Carga el JSON de selectores del sitio (usuario primero, luego empaquetado)."""
    Sitio = (Sitio or "").strip()
    if not Sitio:
        return {}
    for Carpeta in (CarpetaAdaptadores(), CarpetaAdaptadoresEmpaquetados()):
        Datos = _LeerJson(Carpeta / f"{Sitio}.json")
        if Datos:
            return Datos
    return {}


def _DominiosDe(Url):
    """Dominios de cookies relevantes para una URL (host + dominio padre)."""
    from urllib.parse import urlparse
    Host = (urlparse(Url or "").hostname or "").strip().lower()
    if not Host:
        return []
    Partes = Host.split(".")
    Dominios = [Host]
    if len(Partes) >= 3:
        Dominios.append(".".join(Partes[-2:]))
    return list(dict.fromkeys(Dominios))


def CarpetaCookiesFirefox():
    """Rutas de cookies.sqlite de Firefox (snap y clásico)."""
    Raices = [
        Path.home() / "snap" / "firefox" / "common" / ".mozilla" / "firefox",
        Path.home() / ".mozilla" / "firefox",
    ]
    Rutas = []
    for Raiz in Raices:
        try:
            Rutas.extend(sorted(Raiz.glob("*/cookies.sqlite")))
        except OSError:
            continue
    return Rutas


_MismoSitio = {0: "None", 1: "Lax", 2: "Strict"}


def _SegundosCookie(Expira):
    """Firefox guarda la caducidad en milisegundos; Playwright la quiere en segundos."""
    try:
        Valor = int(Expira)
    except (TypeError, ValueError):
        return -1
    if Valor <= 0:
        return -1
    if Valor > 100_000_000_000:
        Valor //= 1000
    return Valor


def LeerCookiesFirefox(Dominios):
    """Cookies de Firefox para esos dominios, en formato de Playwright."""
    import shutil
    import sqlite3
    import tempfile

    Encontradas = {}
    for Ruta in CarpetaCookiesFirefox():
        Copia = None
        try:
            Copia = Path(tempfile.mktemp(suffix=".sqlite"))
            shutil.copy2(Ruta, Copia)
            Conexion = sqlite3.connect(str(Copia))
            try:
                Cur = Conexion.cursor()
                for Dominio in Dominios:
                    Cur.execute(
                        "SELECT host, name, value, path, expiry, isSecure, "
                        "isHttpOnly, sameSite FROM moz_cookies WHERE host LIKE ?",
                        (f"%{Dominio}",))
                    for (Host, Nombre, Valor, Camino, Expira,
                         Seguro, SoloHttp, Mismo) in Cur.fetchall():
                        Encontradas[(Host, Nombre, Camino)] = {
                            "name": Nombre,
                            "value": Valor,
                            "domain": Host,
                            "path": Camino or "/",
                            "expires": _SegundosCookie(Expira),
                            "httpOnly": bool(SoloHttp),
                            "secure": bool(Seguro),
                            "sameSite": _MismoSitio.get(int(Mismo or 0), "Lax"),
                        }
            finally:
                Conexion.close()
        except Exception:
            continue
        finally:
            if Copia is not None:
                try:
                    Copia.unlink()
                except OSError:
                    pass
    return list(Encontradas.values())


def TextoDirecto(Conversacion):
    """Concatena prompts y mensajes tal cual, sin etiquetas ni reformular."""
    Partes = []
    for Mensaje in Conversacion or []:
        if not isinstance(Mensaje, dict):
            continue
        Contenido = Mensaje.get("content")
        if not isinstance(Contenido, str):
            Contenido = ""
        Contenido = (Contenido or "").strip()
        if Contenido:
            Partes.append(Contenido)
    return "\n\n".join(Partes)


# ---------------------------------------------------------------------------
# Hilo único dueño de Playwright
# ---------------------------------------------------------------------------

class HiloNavegador(threading.Thread):
    """Único dueño de Playwright: sus objetos no son thread-safe."""

    _Instancia = None
    _Cerrojo = threading.Lock()

    @classmethod
    def Obtener(cls):
        with cls._Cerrojo:
            if cls._Instancia is None or not cls._Instancia.is_alive():
                cls._Instancia = cls()
                cls._Instancia.start()
            return cls._Instancia

    def __init__(self):
        super().__init__(daemon=True, name="HiloNavegador")
        self.Cola = queue.Queue()
        self.Contextos = {}  # directorio -> BrowserContext persistente

    def Enviar(self, Funcion):
        Futuro = Future()
        self.Cola.put((Funcion, Futuro))
        return Futuro

    def Contexto(self, Pw, Directorio, Lanzador):
        Contexto = self.Contextos.get(Directorio)
        if Contexto is not None:
            try:
                _ = Contexto.pages
            except Exception:
                self.Descartar(Directorio)
                Contexto = None
        if Contexto is None:
            Contexto = Lanzador(Pw, Directorio)
            try:
                Contexto.on("close", lambda _c, D=Directorio: self.Descartar(D))
            except Exception:
                pass
            self.Contextos[Directorio] = Contexto
        return Contexto

    def Descartar(self, Directorio):
        Contexto = self.Contextos.pop(Directorio, None)
        if Contexto is not None:
            try:
                Contexto.close()
            except Exception:
                pass

    def run(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            logging.error("motor_web: falta playwright (pip install playwright)")
            while True:
                _Funcion, Futuro = self.Cola.get()
                Futuro.set_exception(ErrorWeb(
                    "navegador", "Falta Playwright. Ejecuta: pip install playwright"))
            return
        try:
            with sync_playwright() as Pw:
                while True:
                    Funcion, Futuro = self.Cola.get()
                    try:
                        Futuro.set_result(Funcion(Pw))
                    except BaseException as E:
                        Futuro.set_exception(E)
        except Exception as E:
            logging.exception("HiloNavegador terminó inesperadamente")
            while True:
                _Funcion, Futuro = self.Cola.get()
                Futuro.set_exception(ErrorWeb(
                    "navegador", f"El navegador falló: {E}"))


# ---------------------------------------------------------------------------
# MotorWeb
# ---------------------------------------------------------------------------

class MotorWeb:
    """Abre la web de la IA, pega el mensaje tal cual y lee la respuesta."""

    def __init__(self, Proveedor, Adaptador=None):
        self.P = Proveedor
        self.A = dict(Adaptador or {})
        # La URL del slot manda: es la web a la que se le pregunta.
        UrlUsuario = ((getattr(Proveedor, "SitioWeb", "")
                       or getattr(Proveedor, "BaseUrl", "")) or "").strip()
        if UrlUsuario:
            self.A["url_nueva"] = UrlUsuario
        self.Timeout = int(getattr(Proveedor, "TimeoutWeb", 180) or 180)
        self.Lock = threading.Lock()  # un envío a la vez
        self.Directorio = self._DirectorioPerfil()

    def _DirectorioPerfil(self):
        try:
            from venus import config
            Base = Path(config.DirIAs)
        except Exception:
            Base = Path.home() / ".venus" / "ias"
        return Base / str(self.P.Id) / "navegador"

    def _Lanzar(self, Pw, Directorio):
        Path(Directorio).mkdir(parents=True, exist_ok=True)
        try:
            os.chmod(Directorio, 0o700)
        except OSError:
            pass
        Argumentos = ["--no-first-run", "--no-default-browser-check",
                      "--disable-dev-shm-usage"]
        return Pw.chromium.launch_persistent_context(
            Directorio, headless=False, args=Argumentos)

    def _Ejecutar(self, Funcion):
        """Ejecuta en el hilo del navegador con un reintento si se cerró."""
        try:
            return Funcion()
        except Exception as E:
            if "target page, context or browser has been closed" not in str(E or "").lower():
                raise
            logging.warning("motor_web: el navegador se cerró; se reabre")
            HiloNavegador.Obtener().Descartar(self.Directorio)
            return Funcion()

    def Llamar(self, Conversacion, Tokens=None, AlFragmento=None, Cancelar=None):
        """Ejecuta el puente (script) en la terminal y devuelve el texto."""
        Url = (self.A.get("url_nueva") or "").strip()
        if not Url:
            raise ErrorWeb("adaptador", "Falta la URL de la web.")
        Texto = TextoDirecto(Conversacion)
        Puente = Path(__file__).resolve().parents[3] / "web_bridge.py"
        Sitio = (self.A.get("sitio") or SitioDeUrl(Url)).strip()
        try:
            Proc = subprocess.run(
                [sys.executable, str(Puente), "--url", Url,
                 "--perfil", str(self.Directorio),
                 "--sitio", Sitio, "--timeout", str(self.Timeout)],
                input=Texto, capture_output=True, text=True,
                timeout=self.Timeout + 180)
        except subprocess.TimeoutExpired:
            raise ErrorWeb("timeout", "La web no respondió a tiempo.")
        except Exception as E:
            raise ErrorWeb("navegador", f"No se pudo lanzar el puente: {E}")
        Salida = (Proc.stdout or "").strip()
        Linea = Salida.splitlines()[-1] if Salida else ""
        try:
            Datos = json.loads(Linea)
        except Exception:
            raise ErrorWeb(
                "navegador",
                f"Salida inesperada del puente: {(Proc.stderr or Salida)[:300]}")
        if Datos.get("error"):
            raise ErrorWeb("adaptador", Datos["error"])
        return Datos.get("texto", ""), "stop"

    def _Pagina(self, Pw):
        Contexto = HiloNavegador.Obtener().Contexto(
            Pw, self.Directorio, self._Lanzar)
        for Pagina in Contexto.pages:
            try:
                if not Pagina.is_closed():
                    return Pagina
            except Exception:
                continue
        return Contexto.new_page()

    def _Turno(self, Pw, Texto, Trozos, Cancelar=None):
        Pagina = self._Pagina(Pw)
        Url = str(self.A.get("url_nueva") or "")
        if not Url:
            raise ErrorWeb("adaptador", "El adaptador no tiene url_nueva.")
        Pagina.goto(Url, wait_until="domcontentloaded")
        PwT = _TimeoutPlaywright()

        Entrada = self.A["entrada"]
        Respuesta = self.A["respuesta"]
        Enviar = self.A.get("enviar")
        try:
            Pagina.locator(Entrada).first.wait_for(state="visible", timeout=20000)
        except PwT:
            raise ErrorWeb(
                "adaptador",
                f"No aparece el selector de entrada «{Entrada}». "
                "¿Cambió la interfaz o falta iniciar sesión?")
        Antes = Pagina.locator(Respuesta).count()
        Pagina.locator(Entrada).first.fill(Texto)
        if Enviar:
            try:
                Pagina.locator(Enviar).first.wait_for(state="visible", timeout=10000)
                Pagina.locator(Enviar).first.click()
            except PwT:
                raise ErrorWeb("adaptador",
                               f"No aparece el botón enviar «{Enviar}».")
        else:
            Pagina.locator(Entrada).first.press("Enter")

        Emitido = ""
        Inicio = time.monotonic()
        UltimoCambio = Inicio
        Estable = (int(self.A.get("estable_ms") or 1500) or 1500) / 1000
        while True:
            if Cancelar is not None and Cancelar.is_set():
                break
            Nodos = Pagina.locator(Respuesta)
            if Nodos.count() > Antes:
                Actual = (Nodos.last.inner_text() or "").strip()
                if Actual != Emitido:
                    if Actual.startswith(Emitido):
                        Trozos.put(Actual[len(Emitido):])
                    Emitido = Actual
                    UltimoCambio = time.monotonic()
            Generando = False
            if self.A.get("detener"):
                try:
                    Det = Pagina.locator(self.A["detener"])
                    Generando = Det.count() > 0 and Det.first.is_visible()
                except Exception:
                    Generando = False
            if Emitido and not Generando and time.monotonic() - UltimoCambio > Estable:
                break
            if time.monotonic() - Inicio > self.Timeout:
                raise ErrorWeb("timeout", "El sitio no respondió a tiempo.")
            Pagina.wait_for_timeout(250)
        return Emitido

    def AbrirSesion(self):
        """Abre la web visible para que el usuario inicie sesión (proceso aparte)."""
        Url = (self.A.get("url_nueva") or "").strip()
        if not Url:
            raise ErrorWeb("adaptador", "Falta la URL de la web.")
        Puente = Path(__file__).resolve().parents[3] / "web_bridge.py"
        subprocess.run(
            [sys.executable, str(Puente), "--url", Url,
             "--perfil", str(self.Directorio),
             "--sitio", SitioDeUrl(Url), "--solo-abrir"])
        return True

    def _AbrirTurno(self, Pw):
        Pagina = self._Pagina(Pw)
        Url = str(self.A.get("url_nueva") or "")
        if Url:
            Pagina.goto(Url, wait_until="domcontentloaded")
        return True
