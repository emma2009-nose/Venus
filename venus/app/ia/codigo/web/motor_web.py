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
import re
import subprocess
import sys
import threading
import time
from concurrent.futures import Future
from pathlib import Path
from urllib.parse import urlparse

from .. import biblioteca, limites, procesos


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
    if "chatgpt" in Host or "openai" in Host:
        return "chatgpt"
    if "perplexity" in Host:
        return "perplexity"
    if "kimi" in Host or "moonshot" in Host:
        return "kimi"
    # Cualquier otra web de IA: nombre de sitio derivado del dominio, para
    # que el usuario pueda sobrescribir su JSON en web_adaptadores.
    return re.sub(r"[^a-z0-9]+", "_", Host).strip("_")


def AdaptadorGenerico(Sitio=""):
    """Selectores amplios para cualquier web de chat con IA."""
    return {
        "sitio": Sitio,
        "entrada": ("textarea, [contenteditable=\"true\"], "
                    "div[role=\"textbox\"], .ProseMirror, .ql-editor"),
        "enviar": "",
        "detener": ("button[aria-label*=\"Stop\" i], "
                    "button[aria-label*=\"Detener\" i]"),
        "respuesta": ("[data-message-author-role=\"assistant\"], "
                      ".model-response-text, .ds-markdown, "
                      ".font-claude-response, .markdown, "
                      "article[data-testid*=\"conversation-turn\"]"),
        "subir": "input[type=file]",
        "subir_archivos": "input[type=file]",
        "adjuntar": [
            "button[aria-label*=\"Attach\" i]",
            "button[aria-label*=\"Adjuntar\" i]",
            "button[aria-label*=\"Upload\" i]",
            "button[aria-label*=\"Archivo\" i]",
        ],
        "estable_ms": 1500,
    }


#: DeepSeek (dic-2026): DeepThink dibuja el razonamiento como un .ds-markdown
#: dentro de .ds-think-content, y la respuesta final es otro .ds-markdown con
#: la clase .ds-assistant-message-main-content. Un adaptador viejo que use
#: «.ds-markdown» a secas también captura el razonamiento y Venus se queda con
#: una respuesta parcial (sin el comando). Además, el botón para parar es un
#: div[role=button], no un <button>, así que el selector estrecho no detectaba
#: que la web seguía generando.
_DEEPSEEK_RESPUESTA = ".ds-markdown.ds-assistant-message-main-content"

#: Selectores de «detener» que se añaden a los del adaptador. Varios chats
#: usan div[role=button] (DeepSeek, entre otros); el del JSON puede ser viejo.
_DETENER_EXTRA = (
    "[role=\"button\"][aria-label*=\"Stop\" i], "
    "[role=\"button\"][aria-label*=\"Detener\" i], "
    "button[aria-label*=\"Stop\" i], "
    "button[aria-label*=\"Detener\" i], "
    ".ds-icon-stop")


def SelectorDetener(Adaptador):
    """Selector combinado para saber si la web sigue generando."""
    Base = str((Adaptador or {}).get("detener") or "").strip()
    if not Base:
        return _DETENER_EXTRA
    return f"{Base}, {_DETENER_EXTRA}"


def CargarAdaptador(Sitio):
    """Carga el JSON de selectores del sitio (usuario primero, luego empaquetado)."""
    Sitio = (Sitio or "").strip()
    if not Sitio:
        return {}
    Datos = {}
    for Carpeta in (CarpetaAdaptadores(), CarpetaAdaptadoresEmpaquetados()):
        Datos = _LeerJson(Carpeta / f"{Sitio}.json")
        if Datos:
            break
    if not Datos:
        # Sin adaptador propio: se intenta con los selectores genéricos.
        Datos = AdaptadorGenerico(Sitio)
    if Sitio == "deepseek":
        # Un adaptador viejo del usuario no debe tapar la corrección: el
        # .ds-markdown a secas coincide con el bloque de razonamiento.
        Datos = dict(Datos)
        Datos["respuesta"] = _DEEPSEEK_RESPUESTA
    return Datos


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
    """Concatena prompts y mensajes tal cual, sin etiquetas ni reformular.

    Si ``content`` es una lista (mensaje multimodal), se concatenan solo las
    partes de tipo ``text``; las imágenes se gestionan aparte en ``ImagenesDe``.
    """
    Partes = []
    for Mensaje in Conversacion or []:
        if not isinstance(Mensaje, dict):
            continue
        Contenido = Mensaje.get("content")
        if isinstance(Contenido, str):
            Contenido = (Contenido or "").strip()
        elif isinstance(Contenido, list):
            Contenido = "\n".join(
                (Parte.get("text") or "").strip()
                for Parte in Contenido
                if isinstance(Parte, dict) and Parte.get("type") == "text"
            ).strip()
        else:
            Contenido = ""
        if Contenido:
            Partes.append(Contenido)
    return "\n\n".join(Partes)


def EnvolverWeb(Conversacion, Texto, Proveedor=None):
    """Marca las reglas de sistema dentro del texto que se pega en la web.

    La web no tiene mensajes con rol ``system``: ``TextoDirecto`` lo pega todo
    como si el usuario lo hubiera escrito. Sin esta marca el modelo lee las
    reglas de la app como una petición más y las obedece a medias (o contesta
    explicándolas). Se abre con el bloque de reglas y se cierra recordando qué
    hay que entregar; la posición importa: el cierre va al final.

    Solo envuelve si de verdad hay reglas de sistema; un chat con prompts
    propios del usuario se queda como está.
    """
    TieneSistema = any(
        isinstance(Mensaje, dict) and Mensaje.get("role") == "system"
        for Mensaje in (Conversacion or []))
    if not TieneSistema:
        return Texto
    try:
        Variante = limites.varianteDe(limites.nivelDeProveedor(Proveedor))
    except Exception:
        Variante = "corta"
    Reglas = biblioteca.ReglasWeb(Variante)
    if not Reglas:
        return Texto
    Cierre = biblioteca.CierreWeb()
    return "\n\n".join(P for P in (Reglas, Texto, Cierre) if P)


def ImagenesDe(Conversacion):
    """Guarda las imágenes PNG en base64 de la conversación como archivos temporales.

    Devuelve la lista de rutas en el mismo orden en que aparecen. Solo se acepta
    ``data:image/png;base64,...``; el resto (otras ``data:`` u URLs externas) se
    descarta sin error y, si se descartó alguna imagen, se avisa con un ``warning``
    que indica únicamente cuántas fueron (sin contenido ni rutas).
    """
    import base64
    import tempfile

    Prefijo = "data:image/png;base64,"
    Rutas = []
    Descartadas = 0
    for Mensaje in Conversacion or []:
        if not isinstance(Mensaje, dict):
            continue
        Contenido = Mensaje.get("content")
        if not isinstance(Contenido, list):
            continue
        for Parte in Contenido:
            if not isinstance(Parte, dict) or Parte.get("type") != "image_url":
                continue
            Url = (((Parte.get("image_url") or {}).get("url")) or "")
            if not isinstance(Url, str) or not Url.startswith("data:"):
                continue  # URL externa: no se descarga nada de internet.
            if not Url.startswith(Prefijo):
                Descartadas += 1
                continue
            try:
                Binario = base64.b64decode(Url[len(Prefijo):], validate=True)
            except Exception:
                Descartadas += 1
                continue
            Temporal = tempfile.NamedTemporaryFile(
                delete=False, suffix=".png")
            Ruta = Path(Temporal.name)
            Temporal.close()
            try:
                os.chmod(Ruta, 0o600)
            except OSError:
                pass
            try:
                Ruta.write_bytes(Binario)
            except OSError:
                Descartadas += 1
                try:
                    Ruta.unlink()
                except OSError:
                    pass
                continue
            Rutas.append(Ruta)
    if Descartadas:
        logging.warning(
            "motor_web: se descartaron %d imagen(es) (no son PNG en base64).",
            Descartadas)
    return Rutas


def _EsperarAdjunto(Pagina, Adaptador):
    """Espera a que el sitio confirme el adjunto o termine de subirlo.

    - ``adjunto_listo``: selector que aparece cuando el adjunto está listo.
    - ``cargando``: selector del indicador de subida; se espera a que aparezca
      y luego desaparezca, para no enviar el mensaje mientras la imagen sube.
    - Si no hay ninguno: margen fijo de 3 s (compatibilidad).
    """
    Listo = (Adaptador.get("adjunto_listo") or "").strip()
    Cargando = (Adaptador.get("cargando") or "").strip()
    if Listo:
        try:
            Pagina.locator(Listo).first.wait_for(state="visible", timeout=30000)
            return
        except Exception:
            raise ErrorWeb(
                "adaptador",
                f"No se pudo adjuntar la imagen: no apareció «{Listo}».")
    if not Cargando:
        # Respaldo del adaptador: no hay selector de «adjunto listo».
        time.sleep(3)
        return
    try:
        Pagina.locator(Cargando).first.wait_for(state="visible", timeout=5000)
    except Exception:
        return  # no hubo indicador visible: la subida fue instantánea
    Fin = time.monotonic() + 60
    while time.monotonic() < Fin:
        try:
            if Pagina.locator(Cargando).count() == 0:
                return
            if not Pagina.locator(Cargando).first.is_visible():
                return
        except Exception:
            return
        try:
            Pagina.wait_for_timeout(250)
        except Exception:
            raise ErrorWeb(
                "adaptador",
                "La ventana del navegador se cerró durante la subida de la "
                "imagen.")
    raise ErrorWeb(
        "adaptador",
        "No se pudo adjuntar la imagen: la subida no terminó a tiempo.")


def SubirAdjuntos(Pagina, Adaptador, Rutas):
    """Adjunta las imágenes a la web del sitio.

    Orden: input directo (si ya existe) -> clics de ``pasos_subir`` -> input
    que crean esos clics -> diálogo de archivos del sistema. Muchos sitios
    (Gemini, parte de Claude) no tienen el ``<input type=file>`` en el DOM
    hasta pulsar el botón de adjuntar. Si nada funciona, lanza
    ``ErrorWeb("adaptador", ...)``.
    """
    if not Rutas:
        return
    ExtensionesImagen = (".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp")
    EsDocumento = any(
        Path(str(Ruta)).suffix.lower() not in ExtensionesImagen
        for Ruta in Rutas)
    Subir = (Adaptador.get("subir") or "").strip()
    if EsDocumento:
        Subir = ((Adaptador.get("subir_archivos") or "").strip() or Subir)
    Pasos = [S for S in (Adaptador.get("pasos_subir") or [])
             if isinstance(S, str) and S.strip()]
    Adjuntar = [S for S in (Adaptador.get("adjuntar") or [])
                if isinstance(S, str) and S.strip()]
    Archivos = [str(Ruta) for Ruta in Rutas]

    # 0) Si el adaptador sabe detectar que no hay sesión, se avisa al instante:
    #    sin sesión la imagen no termina de subir y el chat se queda bloqueado.
    SinSesion = (Adaptador.get("sin_sesion") or "").strip()
    if SinSesion:
        try:
            if Pagina.locator(SinSesion).first.is_visible():
                Sitio = (Adaptador.get("sitio") or "el sitio").strip()
                raise ErrorWeb(
                    "sesion",
                    f"No hay sesión iniciada en «{Sitio}». Pulsa «Abrir "
                    "navegador» e inicia sesión: sin sesión la imagen no sube.")
        except ErrorWeb:
            raise
        except Exception:
            pass

    # 1) El input ya está en el DOM: se usa sin tocar nada más.
    if Subir:
        try:
            if Pagina.locator(Subir).count():
                Pagina.locator(Subir).first.set_input_files(Archivos)
                _EsperarAdjunto(Pagina, Adaptador)
                return
        except Exception:
            logging.debug("Subida directa falló; se probarán botones",
                          exc_info=True)

    # 2) Clics en orden: abren el menú que crea el input (Gemini) o el
    #    diálogo de archivos nativo.
    if Pasos:
        Elegido = {"Chooser": None}

        def _Guardar(Chooser):
            Elegido["Chooser"] = Chooser

        Pagina.on("filechooser", _Guardar)
        try:
            for Selector in Pasos:
                Pagina.locator(Selector).first.click(timeout=10000)
            # El sitio puede crear el input o abrir el diálogo de forma
            # asíncrona: se da un instante antes de decidir.
            Pagina.wait_for_timeout(300)
            if Elegido["Chooser"] is not None:
                Elegido["Chooser"].set_files(Archivos)
            else:
                Adjuntado = False
                if Subir:
                    try:
                        Pagina.locator(Subir).first.wait_for(
                            state="attached", timeout=3000)
                        Pagina.locator(Subir).first.set_input_files(Archivos)
                        Adjuntado = True
                    except Exception:
                        Adjuntado = False
                if not Adjuntado:
                    raise ErrorWeb(
                        "adaptador",
                        "No se pudo adjuntar la imagen: sin input ni selector "
                        "de archivos.")
            _EsperarAdjunto(Pagina, Adaptador)
            return
        finally:
            try:
                Pagina.remove_listener("filechooser", _Guardar)
            except Exception:
                pass

    # 2b) Botones heurísticos: adjuntar, upload, clip...
    for Selector in Adjuntar:
        Elegido = {"Chooser": None}

        def _Guardar(Chooser):
            Elegido["Chooser"] = Chooser

        try:
            Pagina.on("filechooser", _Guardar)
            if not Pagina.locator(Selector).count():
                continue
            Pagina.locator(Selector).first.click(timeout=8000)
            Pagina.wait_for_timeout(400)
            if Elegido["Chooser"] is not None:
                Elegido["Chooser"].set_files(Archivos)
                _EsperarAdjunto(Pagina, Adaptador)
                return
            if Subir and Pagina.locator(Subir).count():
                Pagina.locator(Subir).first.set_input_files(Archivos)
                _EsperarAdjunto(Pagina, Adaptador)
                return
        except Exception:
            logging.debug("Botón de adjuntar %s no funcionó", Selector,
                          exc_info=True)
        finally:
            try:
                Pagina.remove_listener("filechooser", _Guardar)
            except Exception:
                pass

    # 3) Sin pasos conocidos: última espera corta por si el input aparece solo.
    if Subir:
        try:
            Pagina.locator(Subir).first.wait_for(state="attached", timeout=4000)
            Pagina.locator(Subir).first.set_input_files(Archivos)
            _EsperarAdjunto(Pagina, Adaptador)
            return
        except ErrorWeb:
            raise
        except Exception:
            pass

    raise ErrorWeb(
        "adaptador",
        "No se pudo adjuntar la imagen: sin input ni selector de archivos.")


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

    @classmethod
    def CerrarTodo(cls, Espera=3):
        with cls._Cerrojo:
            Instancia = cls._Instancia
        if Instancia is not None and Instancia.is_alive():
            Instancia.Cola.put((None, None))
            Instancia.join(Espera)
            with cls._Cerrojo:
                if cls._Instancia is Instancia:
                    cls._Instancia = None

    def _CerrarContextos(self):
        for Directorio, Contexto in list(self.Contextos.items()):
            try:
                Contexto.close()
            except Exception:
                logging.exception("motor_web: no se pudo cerrar %s", Directorio)
        self.Contextos.clear()

    def run(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            logging.error("motor_web: falta playwright (pip install playwright)")
            while True:
                _Funcion, Futuro = self.Cola.get()
                if _Funcion is None:
                    break
                Futuro.set_exception(ErrorWeb(
                    "navegador", "Falta Playwright. Ejecuta: pip install playwright"))
            return
        try:
            with sync_playwright() as Pw:
                while True:
                    Funcion, Futuro = self.Cola.get()
                    if Funcion is None:
                        self._CerrarContextos()
                        break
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
        # Navegador para el modo web: "" = el navegador real del usuario si
        # existe (sus cookies, sin login); "propio" = Chromium de Venus;
        # "auto" o el nombre de un navegador = se conduce por CDP.
        self.NavegadorWeb = (getattr(Proveedor, "NavegadorWeb", "") or "").strip()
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

    def Llamar(self, Conversacion, Tokens=None, AlFragmento=None, Cancelar=None,
               Adjuntos=None):
        """Ejecuta el puente (script) en la terminal y devuelve el texto."""
        Url = (self.A.get("url_nueva") or "").strip()
        if not Url:
            raise ErrorWeb("adaptador", "Falta la URL de la web.")
        Directo = bool(getattr(self, "Directo", False))
        self.Directo = False
        if Directo:
            # El camino directo (flujo normal) no lleva envoltorio de reglas,
            # pero sí el recordatorio final: sin él la web contesta como chat.
            Texto = TextoDirecto(Conversacion)
            Cierre = biblioteca.CierreWeb()
            if Cierre:
                Texto = Texto + "\n\n" + Cierre
        else:
            Texto = EnvolverWeb(Conversacion, TextoDirecto(Conversacion),
                                self.P)
        Puente = Path(__file__).resolve().parents[3] / "web_bridge.py"
        Sitio = (self.A.get("sitio") or SitioDeUrl(Url)).strip()
        NombreChat = (getattr(self.P, "ChatWeb", "") or "").strip()
        EsChatNuevo = False
        if NombreChat:
            try:
                from .chats import Obtener as ObtenerChat
                Registro = ObtenerChat(NombreChat, Sitio) or {}
                EsChatNuevo = not str(Registro.get("url") or "").strip()
            except Exception:
                EsChatNuevo = False
            if EsChatNuevo and not Directo:
                Encabezado = self._EncabezadoContexto(Conversacion)
                if Encabezado:
                    Texto = Encabezado + "\n\n" + Texto
        Rutas = ImagenesDe(Conversacion)
        Archivos = []
        for Ruta in Adjuntos or []:
            try:
                Ruta = Path(Ruta)
            except (TypeError, ValueError):
                continue
            if Ruta.is_file():
                Archivos.append(Ruta)
        try:
            Comando = [sys.executable, str(Puente), "--url", Url,
                       "--perfil", str(self.Directorio),
                       "--sitio", Sitio, "--timeout", str(self.Timeout)]
            if self.NavegadorWeb:
                Comando += ["--navegador", self.NavegadorWeb]
            if NombreChat:
                Comando += ["--chat-nombre", NombreChat]
            for Ruta in Rutas:
                Comando += ["--imagen", str(Ruta)]
            for Ruta in Archivos:
                Comando += ["--archivo", str(Ruta)]
            Proc = procesos.Ejecutar(
                Comando, input=Texto, timeout=self.Timeout + 180)
        except subprocess.TimeoutExpired:
            raise ErrorWeb("timeout", "La web no respondió a tiempo.")
        except Exception as E:
            raise ErrorWeb("navegador", f"No se pudo lanzar el puente: {E}")
        finally:
            for Ruta in Rutas:
                try:
                    Ruta.unlink()
                except OSError:
                    pass
        Salida = (Proc.stdout or "").strip()
        Linea = Salida.splitlines()[-1] if Salida else ""
        try:
            Datos = json.loads(Linea)
        except Exception:
            # Sin este registro, un fallo del puente queda en un "inesperado".
            logging.error(
                "Puente web: código %s. stderr completo:\n%s",
                Proc.returncode, (Proc.stderr or "(vacío)")[-4000:])
            raise ErrorWeb(
                "navegador",
                f"Salida inesperada del puente (código {Proc.returncode}): "
                f"{(Proc.stderr or Salida or '(sin salida)')[-300:]}")
        if Datos.get("error"):
            raise ErrorWeb(Datos.get("tipo") or "adaptador", Datos["error"])
        UrlChat = str(Datos.get("chat_url") or "").strip()
        if UrlChat:
            try:
                self.P.ChatUrlWeb = UrlChat
            except Exception:
                logging.exception("No se pudo anotar la URL del chat web")
        if NombreChat and UrlChat:
            try:
                from .chats import ActualizarUrl, Crear
                if not ActualizarUrl(NombreChat, UrlChat, Sitio):
                    Crear(NombreChat, Sitio, UrlChat)
            except Exception:
                logging.exception("No se pudo guardar la URL del chat web")
        return Datos.get("texto", ""), "stop"

    def _EncabezadoContexto(self, Conversacion):
        """Bloque para un chat nuevo: tarea, capacidades, últimos 3 y reglas."""
        Utiles = [M for M in (Conversacion or [])
                  if isinstance(M, dict)
                  and M.get("role") in ("user", "assistant")
                  and isinstance(M.get("content"), str)]
        Tarea = (Utiles[-1]["content"][:500] if Utiles else "(sin tarea)")
        Resumen = "\n".join(
            f"{M['role']}: {M['content'][:220]}" for M in Utiles[-3:])
        Sistema = "\n\n".join(
            M["content"] for M in (Conversacion or [])
            if isinstance(M, dict) and M.get("role") == "system"
            and isinstance(M.get("content"), str))
        Partes = [
            "[QUÉ DEBES HACER]",
            Tarea,
            "",
            "[QUÉ PUEDES HACER]",
            f"Respondes como {getattr(self.P, 'Rol', 'P')} dentro de Venus, "
            "en el chat web del usuario. Contesta solo la respuesta final.",
            "",
            "[RESUMEN DE LOS ÚLTIMOS 3 MENSAJES]",
            Resumen or "(sin historial)",
        ]
        if Sistema:
            Partes += ["", "[REGLAS ACTIVAS AHORA]", Sistema[:2000]]
        return "\n".join(Partes)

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

    def _Turno(self, Pw, Texto, Trozos, Cancelar=None, Rutas=None):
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
        if Rutas:
            SubirAdjuntos(Pagina, self.A, Rutas)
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
        """Abre la web visible con el navegador de Venus (proceso aparte).

        No bloquea la interfaz: la ventana queda abierta hasta que el usuario
        la cierre, y la sesión queda guardada en el perfil del slot.
        """
        Url = (self.A.get("url_nueva") or "").strip()
        if not Url:
            raise ErrorWeb("adaptador", "Falta la URL de la web.")
        Puente = Path(__file__).resolve().parents[3] / "web_bridge.py"
        Argumentos = [sys.executable, str(Puente), "--url", Url,
                      "--perfil", str(self.Directorio),
                      "--sitio", SitioDeUrl(Url), "--solo-abrir"]
        if self.NavegadorWeb:
            Argumentos += ["--navegador", self.NavegadorWeb]
        Proceso = subprocess.Popen(
            Argumentos, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            start_new_session=True)
        procesos.Registrar(Proceso, Grupo=True)
        return True

    def _AbrirTurno(self, Pw):
        Pagina = self._Pagina(Pw)
        Url = str(self.A.get("url_nueva") or "")
        if Url:
            Pagina.goto(Url, wait_until="domcontentloaded")
        return True
