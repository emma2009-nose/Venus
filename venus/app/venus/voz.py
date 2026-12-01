"""Lectura en voz alta de la consola de Venus.

pyttsx3 no admite llamadas concurrentes: el motor solo se toca desde el hilo
que lo crea. El resto de la aplicación encola órdenes (decir/callar/ajustes).

Para poder cortar la voz al instante, el hilo sintetiza cada frase a un .wav
con pyttsx3 y la reproduce en un proceso aparte: «callar» mata ese proceso
sin bloquear la interfaz (engine.stop() desde otro hilo puede tardar segundos).
"""

import contextlib
import io
import logging
import os
import platform
import queue
import re
import shutil
import subprocess
import tempfile
import threading
import time
import wave

MENSAJE_SIN_VOZ = (
    "No se pudo iniciar la voz. Revisa que estén instalados pyttsx3 "
    "(pip install pyttsx3) y una voz del sistema (en Linux, espeak-ng)."
)

# Frases cortas: se sintetizan rápido y la reproducción se puede cortar.
MAX_FRASE = 240

_EMOJI = re.compile(
    "["
    "\U0001F000-\U0001FAFF"
    "\u2600-\u27BF"
    "\uFE0F"
    "\u200D"
    "]+"
)


def LimpiarParaVoz(Texto):
    """Quita lo que no se debe leer (markdown, enlaces, código, emojis)."""
    Texto = str(Texto or "")
    Texto = re.sub(r"```.*?```", " ", Texto, flags=re.DOTALL)
    Texto = re.sub(r"`([^`\n]+)`", r"\1", Texto)
    Texto = re.sub(r"!\[([^\]]*)\]\([^)]+\)", r"\1", Texto)
    Texto = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", Texto)
    Texto = re.sub(r"https?://\S+", " ", Texto)
    Texto = re.sub(r"[*_#>~|\\]+", " ", Texto)
    Texto = _EMOJI.sub("", Texto)
    Texto = re.sub(r"\s+", " ", Texto)
    return Texto.strip()


def _Frases(Texto, Limite=MAX_FRASE):
    """Parte el texto en trozos pequeños respetando frases y palabras."""
    Texto = re.sub(r"\s+", " ", str(Texto or "")).strip()
    if not Texto:
        return []
    Trozos = re.split(r"(?<=[.!?\u2026:;])\s+", Texto)
    Frases = []
    Actual = ""
    for Trozo in Trozos:
        Trozo = Trozo.strip()
        if not Trozo:
            continue
        if not Actual:
            Actual = Trozo
        elif len(Actual) + 1 + len(Trozo) <= Limite:
            Actual += " " + Trozo
        else:
            Frases.append(Actual)
            Actual = Trozo
        while len(Actual) > Limite:
            Corte = Actual.rfind(" ", 0, Limite)
            if Corte <= 0:
                Corte = Limite
            Frases.append(Actual[:Corte].strip())
            Actual = Actual[Corte:].lstrip()
    if Actual:
        Frases.append(Actual)
    return [Frase for Frase in Frases if Frase]


def _ComandoReproduccion():
    """Comando del reproductor de audio del sistema (None = usar winsound)."""
    Sistema = platform.system()
    if Sistema == "Windows":
        return None
    if Sistema == "Darwin":
        Candidatos = (["afplay"],)
    else:
        Candidatos = (
            ["aplay", "-q"],
            ["paplay"],
            ["ffplay", "-nodisp", "-autoexit", "-loglevel", "quiet"],
        )
    for Comando in Candidatos:
        if shutil.which(Comando[0]):
            return list(Comando)
    return None


class Voz:
    """Motor de voz en un hilo propio (una instancia por consola abierta)."""

    def __init__(self):
        self.Velocidad = 170
        self.Idioma = "es"
        self.Disponible = None          # None: aún iniciando. False: sin voz.
        self._Cola = queue.Queue()
        self._Listo = threading.Event()
        self._Generacion = 0
        self._Motor = None
        self._Voces = []
        self._ClaveAplicada = None
        self._Comando = _ComandoReproduccion()
        self._Dir = None
        self._Contador = 0
        self._Hilo = threading.Thread(
            target=self._Trabajar, daemon=True, name="voz-venus")
        self._Hilo.start()
        self._Listo.wait(timeout=3.0)

    # ------------------------------------------------------------------
    # Órdenes desde el hilo de la interfaz (nunca tocan pyttsx3)
    # ------------------------------------------------------------------
    def decir(self, Texto):
        Texto = LimpiarParaVoz(Texto)
        if not Texto or self.Disponible is False:
            return
        self._Generacion += 1
        self._Cola.put(("decir", Texto, self._Generacion))

    def callar(self):
        """Silencia la lectura actual sin bloquear (el hilo mata el audio)."""
        self._Generacion += 1
        self._VaciarCola()

    def configurar(self, Velocidad=None, Idioma=None):
        if Velocidad is not None:
            self.Velocidad = max(60, min(320, int(Velocidad)))
        if Idioma is not None:
            self.Idioma = (
                "en" if str(Idioma).lower().startswith("en") else "es")
        if self.Disponible is not False:
            self._Cola.put(("config", None))

    def cerrar(self):
        """Detiene la voz y espera (como mucho) a que muera el reproductor."""
        self._Generacion += 1
        self._VaciarCola()
        self._Cola.put(None)
        Hilo = self._Hilo
        if Hilo.is_alive() and Hilo is not threading.current_thread():
            Hilo.join(timeout=0.6)

    # ------------------------------------------------------------------
    # Hilo del motor
    # ------------------------------------------------------------------
    def _VaciarCola(self):
        while True:
            try:
                self._Cola.get_nowait()
            except queue.Empty:
                break

    def _Trabajar(self):
        try:
            import pyttsx3
            Motor = pyttsx3.init()
            self._Motor = Motor
            try:
                self._Voces = list(Motor.getProperty("voices") or [])
            except Exception:
                self._Voces = []
            self.Disponible = True
        except Exception:
            logging.exception("No se pudo iniciar la voz de Venus")
            self.Disponible = False
            self._Listo.set()
            self._VaciarCola()
            return
        try:
            self._Dir = tempfile.mkdtemp(prefix="venus_voz_")
        except OSError:
            self._Dir = None
        if self._Comando is None and platform.system() != "Windows":
            logging.warning(
                "No hay reproductor de audio (aplay/paplay/ffplay): "
                "la voz no sonará")
        self._Listo.set()

        try:
            while True:
                Orden = self._Cola.get()
                if Orden is None:
                    break
                Accion = Orden[0]
                if Accion == "config":
                    self._Aplicar(Motor)
                elif Accion == "decir":
                    self._Hablar(Motor, Orden[1], Orden[2])
        finally:
            self._Limpiar()
            try:
                Motor.stop()
            except Exception:
                pass

    def _Limpiar(self):
        Directorio = self._Dir
        self._Dir = None
        if not Directorio:
            return
        try:
            shutil.rmtree(Directorio, ignore_errors=True)
        except Exception:
            logging.exception("No se pudo borrar el temporal de voz")

    # ------------------------------------------------------------------
    # Síntesis y reproducción
    # ------------------------------------------------------------------
    def _Aplicar(self, Motor):
        VozId = self._VozParaIdioma()
        try:
            if VozId:
                Motor.setProperty("voice", VozId)
            Motor.setProperty("rate", int(self.Velocidad))
        except Exception:
            logging.exception("No se pudo configurar la voz")
        self._ClaveAplicada = (self.Idioma, int(self.Velocidad))

    def _AplicarSiCambio(self, Motor):
        Clave = (self.Idioma, int(self.Velocidad))
        if self._ClaveAplicada == Clave:
            return
        self._Aplicar(Motor)

    def _Hablar(self, Motor, Texto, Generacion):
        self._Aplicar(Motor)
        for Frase in _Frases(Texto):
            if self._Generacion != Generacion:
                return
            self._AplicarSiCambio(Motor)
            Ruta = self._RutaTemporal()
            if Ruta is None:
                return
            try:
                with contextlib.redirect_stdout(io.StringIO()):
                    Motor.save_to_file(Frase, Ruta)
                    Motor.runAndWait()
            except Exception:
                logging.exception("Error al sintetizar la voz")
                self._Borrar(Ruta)
                return
            if self._Generacion != Generacion:
                self._Borrar(Ruta)
                return
            if os.path.exists(Ruta):
                self._Reproducir(Ruta, Generacion)
            self._Borrar(Ruta)

    def _RutaTemporal(self):
        if not self._Dir:
            return None
        self._Contador += 1
        return os.path.join(self._Dir, f"f{self._Contador}.wav")

    @staticmethod
    def _Borrar(Ruta):
        try:
            os.remove(Ruta)
        except OSError:
            pass

    def _Reproducir(self, Ruta, Generacion):
        if self._Comando is None:
            if platform.system() == "Windows":
                self._ReproducirWindows(Ruta, Generacion)
            return
        try:
            Proceso = subprocess.Popen(
                self._Comando + [Ruta], stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL)
        except Exception:
            logging.exception("No se pudo reproducir la voz")
            return
        try:
            while Proceso.poll() is None:
                if self._Generacion != Generacion:
                    try:
                        Proceso.terminate()
                    except Exception:
                        pass
                    try:
                        Proceso.wait(timeout=2)
                    except Exception:
                        pass
                    return
                time.sleep(0.03)
        finally:
            if Proceso.poll() is None:
                try:
                    Proceso.terminate()
                except Exception:
                    pass

    @staticmethod
    def _DuracionWav(Ruta):
        try:
            with wave.open(Ruta, "rb") as Archivo:
                return Archivo.getnframes() / max(1, Archivo.getframerate())
        except Exception:
            return 0.0

    def _ReproducirWindows(self, Ruta, Generacion):
        try:
            import winsound
        except ImportError:
            return
        try:
            winsound.PlaySound(
                Ruta, winsound.SND_FILENAME | winsound.SND_ASYNC
                | winsound.SND_NODEFAULT)
        except Exception:
            logging.exception("No se pudo reproducir la voz en Windows")
            return
        Fin = time.monotonic() + max(0.2, self._DuracionWav(Ruta)) + 0.15
        while time.monotonic() < Fin:
            if self._Generacion != Generacion:
                try:
                    winsound.PlaySound(None, winsound.SND_PURGE)
                except Exception:
                    pass
                return
            time.sleep(0.03)

    def _VozParaIdioma(self):
        """Elige la mejor voz instalada para el idioma actual."""
        Idioma = "en" if self.Idioma == "en" else "es"
        Candidatos = []
        for VozItem in self._Voces:
            Vid = str(getattr(VozItem, "id", "")).lower()
            Nombre = str(getattr(VozItem, "name", "")).lower()
            Lenguajes = []
            for Lenguaje in (getattr(VozItem, "languages", None) or []):
                if isinstance(Lenguaje, bytes):
                    try:
                        Lenguaje = Lenguaje.decode("utf-8", "ignore")
                    except Exception:
                        Lenguaje = ""
                Lenguajes.append(str(Lenguaje).lower())
            if Idioma == "es":
                Etiqueta = next(
                    (L for L in Lenguajes if re.match(r"es(?:[-_]|$)", L)), None)
                if Etiqueta is None and re.search(
                        r"(?:^|[/_-])es(?:$|[/_-])", Vid):
                    Etiqueta = "es"
                if Etiqueta is None and (
                        "spanish" in Nombre or "español" in Nombre):
                    Etiqueta = "es"
                if Etiqueta is None:
                    continue
                Prioridad = 0 if Etiqueta == "es" else 1
            else:
                Etiqueta = next(
                    (L for L in Lenguajes if re.match(r"en(?:[-_]|$)", L)), None)
                if Etiqueta is None and re.search(
                        r"(?:^|[/_-])en(?:$|[/_-])", Vid):
                    Etiqueta = "en"
                if Etiqueta is None and "english" in Nombre:
                    Etiqueta = "en"
                if Etiqueta is None:
                    continue
                Prioridad = {"en-us": 0, "en": 1, "en-gb": 2}.get(Etiqueta, 3)
            Candidatos.append((Prioridad, Vid))
        if not Candidatos:
            return self._Voces[0].id if self._Voces else None
        Candidatos.sort(key=lambda Par: Par[0])
        return Candidatos[0][1]
