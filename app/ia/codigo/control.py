import atexit
import base64
import ctypes
import ctypes.util
import fcntl
import select
import signal
import threading
import io
import os
import re
import struct
import subprocess
import tempfile
import time
from pathlib import Path

EV_SYN, EV_KEY, EV_REL = 0, 1, 2
REL_X, REL_Y = 0, 1
UI_DEV_CREATE = 0x5501
UI_SET_EVBIT = 0x40045564
UI_SET_KEYBIT = 0x40045565
UI_SET_RELBIT = 0x40045566
UI_SET_PROPBIT = 0x40045566
INPUT_PROP_POINTER = 0
BTN_LEFT, BTN_RIGHT, BTN_MIDDLE = 0x110, 0x111, 0x112
KEY_LEFTSHIFT, KEY_LEFTCTRL, KEY_LEFTALT, KEY_LEFTMETA = 42, 29, 56, 125

_X11 = ctypes.CDLL(ctypes.util.find_library("X11"))
_X11.XOpenDisplay.restype = ctypes.c_void_p
_X11.XOpenDisplay.argtypes = [ctypes.c_char_p]
_X11.XDefaultRootWindow.restype = ctypes.c_ulong
_X11.XDefaultRootWindow.argtypes = [ctypes.c_void_p]
_X11.XQueryPointer.restype = ctypes.c_int
_X11.XQueryPointer.argtypes = [
    ctypes.c_void_p, ctypes.c_ulong,
    ctypes.POINTER(ctypes.c_ulong), ctypes.POINTER(ctypes.c_ulong),
    ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_int),
    ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_int),
    ctypes.POINTER(ctypes.c_uint),
]
_X11.XCloseDisplay.argtypes = [ctypes.c_void_p]

_LETRAS = dict(zip("abcdefghijklmnopqrstuvwxyz", (
    30, 48, 46, 32, 18, 33, 34, 35, 23, 36, 37, 38, 50,
    49, 24, 25, 16, 19, 31, 20, 22, 47, 17, 45, 21, 44)))
_NUMEROS = dict(zip("1234567890", (2, 3, 4, 5, 6, 7, 8, 9, 10, 11)))
_SIMBOLOS = {
    " ": (57, False), "\n": (28, False), "\t": (15, False),
    "-": (12, False), "=": (13, False), "[": (26, False), "]": (27, False),
    "\\": (43, False), ";": (39, False), "'": (40, False), ",": (51, False),
    ".": (52, False), "/": (53, False), "`": (41, False),
    "!": (2, True), "@": (3, True), "#": (4, True), "$": (5, True),
    "%": (6, True), "^": (7, True), "&": (8, True), "*": (9, True),
    "(": (10, True), ")": (11, True), "_": (12, True), "+": (13, True),
    "{": (26, True), "}": (27, True), "|": (43, True), ":": (39, True),
    '"': (40, True), "<": (51, True), ">": (52, True), "?": (53, True),
    "~": (41, True),
}
_NOMBRES_TECLA = {
    "enter": 28, "return": 28, "tab": 15, "space": 57, "esc": 1,
    "escape": 1, "backspace": 14, "delete": 111, "supr": 111,
    "up": 103, "down": 108, "left": 105, "right": 106,
    "home": 102, "end": 107, "pageup": 104, "pagedown": 109,
    "ctrl": KEY_LEFTCTRL, "control": KEY_LEFTCTRL,
    "alt": KEY_LEFTALT, "shift": KEY_LEFTSHIFT, "super": KEY_LEFTMETA,
    "win": KEY_LEFTMETA, "meta": KEY_LEFTMETA,
}


class Dispositivo:
    _Instancia = None

    def __init__(self):
        self.Fd = None
        self.X = None
        self.Y = None
        self.Display = None
        self.Raiz = None
        self.Crear()
        self._AbrirX()

    @classmethod
    def Obtener(cls):
        if cls._Instancia is None:
            cls._Instancia = cls()
        return cls._Instancia

    def Crear(self):
        self.Fd = os.open("/dev/uinput", os.O_WRONLY | os.O_NONBLOCK)
        fcntl.ioctl(self.Fd, UI_SET_EVBIT, EV_KEY)
        fcntl.ioctl(self.Fd, UI_SET_EVBIT, EV_REL)
        for Codigo in range(1, 0x300):
            try:
                fcntl.ioctl(self.Fd, UI_SET_KEYBIT, Codigo)
            except OSError:
                pass
        fcntl.ioctl(self.Fd, UI_SET_RELBIT, REL_X)
        fcntl.ioctl(self.Fd, UI_SET_RELBIT, REL_Y)
        try:
            fcntl.ioctl(self.Fd, UI_SET_PROPBIT, INPUT_PROP_POINTER)
        except OSError:
            pass
        Nombre = f"venus-agent-{os.getpid()}".encode("ascii").ljust(80, b"\0")
        Id = struct.pack("HHHH", 3, 0x1209, 0x0001, 1)
        Ceros = [0] * 64
        Datos = Nombre + Id + struct.pack("I", 0) + struct.pack("64i", *Ceros) * 4
        os.write(self.Fd, Datos)
        fcntl.ioctl(self.Fd, UI_DEV_CREATE)
        time.sleep(0.15)

    def _AbrirX(self):
        try:
            self.Display = _X11.XOpenDisplay(None)
            if self.Display:
                self.Raiz = _X11.XDefaultRootWindow(self.Display)
        except Exception:
            self.Display = None

    def Posicion(self):
        if self.Display and self.Raiz:
            rr = ctypes.c_ulong()
            cr = ctypes.c_ulong()
            rx = ctypes.c_int()
            ry = ctypes.c_int()
            wx = ctypes.c_int()
            wy = ctypes.c_int()
            mask = ctypes.c_uint()
            try:
                _X11.XQueryPointer(
                    self.Display, self.Raiz,
                    ctypes.byref(rr), ctypes.byref(cr),
                    ctypes.byref(rx), ctypes.byref(ry),
                    ctypes.byref(wx), ctypes.byref(wy),
                    ctypes.byref(mask))
                return rx.value, ry.value
            except Exception:
                pass
        return self.X or 0, self.Y or 0

    def Evento(self, Tipo, Codigo, Valor):
        os.write(self.Fd, struct.pack("llHHi", 0, 0, Tipo, Codigo, int(Valor)))
        os.write(self.Fd, struct.pack("llHHi", 0, 0, EV_SYN, 0, 0))

    def Mover(self, X, Y, Ancho, Alto):
        X = max(0, min(Ancho - 1, int(X)))
        Y = max(0, min(Alto - 1, int(Y)))
        for _Intento in range(80):
            ActualX, ActualY = self.Posicion()
            DeltaX = X - ActualX
            DeltaY = Y - ActualY
            if abs(DeltaX) <= 2 and abs(DeltaY) <= 2:
                break
            PasoX = max(-24, min(24, int(DeltaX * 0.55)))
            PasoY = max(-24, min(24, int(DeltaY * 0.55)))
            if PasoX == 0 and DeltaX != 0:
                PasoX = 1 if DeltaX > 0 else -1
            if PasoY == 0 and DeltaY != 0:
                PasoY = 1 if DeltaY > 0 else -1
            self.Evento(EV_REL, REL_X, PasoX)
            self.Evento(EV_REL, REL_Y, PasoY)
            time.sleep(0.04)
        self.X, self.Y = X, Y

    def Click(self, Boton="izq"):
        Codigo = {"izq": BTN_LEFT, "der": BTN_RIGHT, "medio": BTN_MIDDLE}.get(
            str(Boton).lower(), BTN_LEFT)
        self.Evento(EV_KEY, Codigo, 1)
        self.Evento(EV_KEY, Codigo, 0)

    def Pulsar(self, Codigo, Shift=False):
        if Shift:
            self.Evento(EV_KEY, KEY_LEFTSHIFT, 1)
        self.Evento(EV_KEY, Codigo, 1)
        self.Evento(EV_KEY, Codigo, 0)
        if Shift:
            self.Evento(EV_KEY, KEY_LEFTSHIFT, 0)

    def Escribir(self, Texto):
        if _TextoPeligroso(Texto):
            raise RuntimeError("BLOQUEADO: texto con un comando protegido.")
        if not InternetActiva and _RED.search(Texto or ""):
            raise RuntimeError("BLOQUEADO: internet está desactivada.")
        for Caracter in str(Texto):
            if Caracter in _LETRAS:
                self.Pulsar(_LETRAS[Caracter], Caracter.isupper())
            elif Caracter in _NUMEROS:
                self.Pulsar(_NUMEROS[Caracter])
            elif Caracter in _SIMBOLOS:
                Codigo, Shift = _SIMBOLOS[Caracter]
                self.Pulsar(Codigo, Shift)
            elif Caracter.isupper() and Caracter.lower() in _LETRAS:
                self.Pulsar(_LETRAS[Caracter.lower()], True)

    def Tecla(self, Tecla):
        Combinacion = "+".join(
            P.strip().lower() for P in re.split(r"[+\-]", str(Tecla)) if P.strip())
        if Combinacion in _TECLAS_PROHIBIDAS:
            raise RuntimeError("BLOQUEADO: atajo que puede cerrar Venus.")
        Partes = [P.strip().lower() for P in re.split(r"[+\-]", str(Tecla)) if P.strip()]
        if not Partes:
            return
        Modificadores = []
        for Parte in Partes[:-1]:
            Codigo = _NOMBRES_TECLA.get(Parte)
            if Codigo:
                Modificadores.append(Codigo)
                self.Evento(EV_KEY, Codigo, 1)
        Final = Partes[-1]
        Codigo = _NOMBRES_TECLA.get(Final)
        if Codigo is None and len(Final) == 1:
            Codigo = _LETRAS.get(Final) or _NUMEROS.get(Final)
        if Codigo:
            self.Evento(EV_KEY, Codigo, 1)
            self.Evento(EV_KEY, Codigo, 0)
        for Codigo in reversed(Modificadores):
            self.Evento(EV_KEY, Codigo, 0)

    def Cerrar(self):
        if self.Fd is not None:
            try:
                os.close(self.Fd)
            except OSError:
                pass
            self.Fd = None


def _Pil():
    try:
        from PIL import Image, ImageGrab
        return Image, ImageGrab
    except Exception:
        return None, None


class ServicioCaptura:
    def __init__(self, Padre=None):
        Helper = Path(__file__).with_name("captura_screencast.py")
        self.Proceso = subprocess.Popen(
            ["/usr/bin/python3", "-u", str(Helper), ""],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, text=True, bufsize=1,
            start_new_session=True,
        )
        self.Lock = threading.Lock()
        Linea = self._Leer(180)
        if not Linea.startswith("NODE "):
            self.Cerrar()
            raise RuntimeError(f"ScreenCast no arrancó: {Linea[:300]}")
        self.Nodo = Linea.split(" ", 1)[1].strip()

    def _Leer(self, Tiempo=30):
        Listos, _, _ = select.select([self.Proceso.stdout], [], [], Tiempo)
        if not Listos:
            raise RuntimeError("ScreenCast no respondió a tiempo")
        return (self.Proceso.stdout.readline() or "").strip()

    def Capturar(self, Ruta):
        with self.Lock:
            self.Proceso.stdin.write(f"CAPTURA {Ruta}\n")
            self.Proceso.stdin.flush()
            Linea = self._Leer(30)
            if not Linea.startswith("OK"):
                raise RuntimeError(f"ScreenCast falló: {Linea[:300]}")

    def _MatarGrupo(self, Sig=signal.SIGTERM):
        if self.Proceso.poll() is not None:
            return
        try:
            os.killpg(os.getpgid(self.Proceso.pid), Sig)
        except (ProcessLookupError, PermissionError, OSError):
            try:
                self.Proceso.terminate()
            except OSError:
                pass

    def Cerrar(self):
        if self.Proceso.poll() is None:
            try:
                self.Proceso.stdin.write("SALIR\n")
                self.Proceso.stdin.flush()
            except (AttributeError, BrokenPipeError, OSError, ValueError):
                pass
            try:
                self.Proceso.wait(timeout=2)
            except subprocess.TimeoutExpired:
                self._MatarGrupo(signal.SIGTERM)
                try:
                    self.Proceso.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    self._MatarGrupo(signal.SIGKILL)
                    try:
                        self.Proceso.wait(timeout=1)
                    except subprocess.TimeoutExpired:
                        pass
        else:
            try:
                self.Proceso.wait(timeout=1)
            except subprocess.TimeoutExpired:
                pass
        for Flujo in (self.Proceso.stdin, self.Proceso.stdout):
            try:
                if Flujo is not None:
                    Flujo.close()
            except OSError:
                pass


_Servicio = None


def _ObtenerServicio(Padre=None):
    global _Servicio
    if _Servicio is not None and _Servicio.Proceso.poll() is not None:
        _Servicio.Cerrar()
        _Servicio = None
    if _Servicio is None:
        _Servicio = ServicioCaptura(Padre)
    return _Servicio


def _CerrarServicio():
    global _Servicio
    if _Servicio is not None:
        _Servicio.Cerrar()
        _Servicio = None


atexit.register(_CerrarServicio)


def CerrarServicio():
    """Cierra el ScreenCast y sus hijos antes de salir."""
    _CerrarServicio()


def AutorizarCaptura(Padre=None):
    """Pide el permiso de pantalla haciendo una captura descartable.

    El modo Venus la llama en el primer Enviar para que el aviso del sistema
    (GNOME pide compartir la pantalla; macOS lo pide al capturar) aparezca
    pegado a esa acción y no interrumpa al agente a mitad de la tarea. Lanza
    RuntimeError si el usuario cancela o el sistema no responde.
    """
    CapturarPantalla(Padre)
    return True


def CapturarPantalla(Padre=None):
    Imagen, ImageGrab = _Pil()
    Ruta = Path(tempfile.gettempdir()) / f"venus_captura_{os.getpid()}.png"
    try:
        Ruta.unlink()
    except OSError:
        pass
    if Imagen is not None and ImageGrab is not None:
        try:
            ImageGrab.grab().save(Ruta)
        except Exception:
            pass
    if not Ruta.exists() or Ruta.stat().st_size == 0:
        try:
            _ObtenerServicio(Padre).Capturar(Ruta)
        except Exception as Error:
            raise RuntimeError(f"No se pudo capturar la pantalla: {Error}") from Error
    if Imagen is None:
        raise RuntimeError("Pillow no está disponible para preparar la captura.")
    with Imagen.open(Ruta) as Foto:
        Ancho, Alto = Foto.size
        Copia = Foto.convert("RGB")
        Copia.thumbnail((1400, 900))
        Buffer = io.BytesIO()
        Copia.save(Buffer, format="PNG")
        return {
            "b64": base64.b64encode(Buffer.getvalue()).decode("ascii"),
            "ancho": Copia.width,
            "alto": Copia.height,
            "pantalla_ancho": Ancho,
            "pantalla_alto": Alto,
        }


ZonasProtegidas = []
InternetActiva = True
AtajosTerminal = {}

_PELIGROSOS = re.compile(
    r"(rm\s+-rf\s+/|mkfs|dd\s+if=|shutdown|reboot|poweroff|halt|"
    r":\(\)\s*\{|chmod\s+-R\s+777\s+/|passwd\s+root|sudo\s+|"
    r"\bpkill\b|\bkillall\b|\bkill\b|\bxkill\b|"
    r"wmctrl\s+-c|windowclose|gnome-session-quit|"
    r"systemctl\s+--user\s+(stop|restart)\s+"
    r"(xdg-desktop-portal|pipewire|wireplumber)|"
    r"ScreenCast.*Close)",
    re.IGNORECASE)

_RED = re.compile(
    r"(\bcurl\b|\bwget\b|\bapt(-get)?\b|\bpip3?\s+install\b|"
    r"\bgit\s+clone\b|\bssh\b|\bscp\b|\bnc\s|\bnmap\b|\bping\b|"
    r"xdg-open\s+https?://|\bfirefox\b|\bchromium\b|google-chrome)",
    re.IGNORECASE)

_TECLAS_PROHIBIDAS = {
    "alt+f4", "ctrl+q", "ctrl+shift+w", "ctrl+f4", "super+q",
    "alt+escape", "ctrl+alt+delete", "alt+f9", "super+h",
    "super+d", "ctrl+alt+d", "alt+space", "super+pageup",
    "super+pagedown",
}


def _ZonaProtegida(X, Y):
    for ZX, ZY, ZAncho, ZAlto in list(ZonasProtegidas):
        if ZX <= X <= ZX + ZAncho and ZY <= Y <= ZY + ZAlto:
            return True
    return False


def _TextoPeligroso(Texto):
    return bool(_PELIGROSOS.search(Texto or ""))


def _ExpandirAtajos(Comando):
    Comando = (Comando or "").strip()
    if not Comando or not AtajosTerminal:
        return Comando
    Partes = Comando.split(None, 1)
    Alias = Partes[0]
    if Alias in AtajosTerminal:
        Resto = Partes[1] if len(Partes) > 1 else ""
        return AtajosTerminal[Alias] + ((" " + Resto) if Resto else "")
    return Comando


def EjecutarTerminal(Comando):
    Comando = _ExpandirAtajos(Comando)
    if _PELIGROSOS.search(Comando or ""):
        return "BLOQUEADO: el comando parece destructivo."
    if not InternetActiva and _RED.search(Comando or ""):
        return "BLOQUEADO: internet está desactivada."
    try:
        Proceso = subprocess.Popen(
            Comando, shell=True, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, text=True, cwd=str(Path.home()),
            start_new_session=True)
    except Exception as Error:
        return f"ERROR: {Error}"
    try:
        Salida, Error = Proceso.communicate(timeout=180)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(os.getpgid(Proceso.pid), signal.SIGTERM)
        except (ProcessLookupError, PermissionError, OSError):
            Proceso.terminate()
        try:
            Proceso.communicate(timeout=3)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(os.getpgid(Proceso.pid), signal.SIGKILL)
            except (ProcessLookupError, PermissionError, OSError):
                Proceso.kill()
            try:
                Proceso.communicate(timeout=2)
            except subprocess.TimeoutExpired:
                pass
        return "ERROR: el comando excedió 180 s y fue terminado."
    Texto = (Salida or "") + (Error or "")
    return Texto.strip()[:12000] or f"(sin salida, código {Proceso.returncode})"


def EjecutarAccion(Accion, Captura):
    Tipo = str(Accion.get("tipo", "")).lower()
    Ancho = Captura.get("pantalla_ancho") or Captura.get("ancho") or 1
    Alto = Captura.get("pantalla_alto") or Captura.get("alto") or 1
    EscalaX = Ancho / max(1, Captura.get("ancho") or Ancho)
    EscalaY = Alto / max(1, Captura.get("alto") or Alto)
    try:
        if Tipo in ("mover", "click", "doble_click"):
            DestinoX = float(Accion.get("x", 0)) * EscalaX
            DestinoY = float(Accion.get("y", 0)) * EscalaY
            if _ZonaProtegida(DestinoX, DestinoY):
                return "BLOQUEADO: no puedo tocar la ventana de Venus."
            Dispositivo.Obtener().Mover(DestinoX, DestinoY, Ancho, Alto)
            time.sleep(0.12)
            if Tipo == "click":
                Dispositivo.Obtener().Click(Accion.get("boton", "izq"))
            elif Tipo == "doble_click":
                Dispositivo.Obtener().Click(Accion.get("boton", "izq"))
                time.sleep(0.08)
                Dispositivo.Obtener().Click(Accion.get("boton", "izq"))
            return f"OK: {Tipo} en ({Accion.get('x')}, {Accion.get('y')})"
        if Tipo == "escribir":
            Dispositivo.Obtener().Escribir(Accion.get("texto", ""))
            return "OK: texto escrito"
        if Tipo == "tecla":
            Dispositivo.Obtener().Tecla(Accion.get("tecla", "enter"))
            return f"OK: tecla {Accion.get('tecla')}"
        if Tipo == "terminal":
            return "TERMINAL:\n" + EjecutarTerminal(Accion.get("comando", ""))
        if Tipo == "esperar":
            time.sleep(float(Accion.get("segundos", 1)))
            return "OK: espera"
        return f"ERROR: acción desconocida {Tipo}"
    except Exception as Error:
        return f"ERROR: {Error}"
