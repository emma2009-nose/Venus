import atexit
import base64
import ctypes
import ctypes.util
try:
    import fcntl
except ImportError:  # Windows no tiene fcntl
    fcntl = None
import select
import shutil
import signal
import threading
import io
import logging
import os
import re
import struct
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from . import procesos

EV_SYN, EV_KEY, EV_REL, EV_ABS = 0, 1, 2, 3
REL_X, REL_Y = 0, 1
ABS_X, ABS_Y = 0x00, 0x01
ABS_MAXIMO = 32767
UI_DEV_CREATE = 0x5501
UI_DEV_DESTROY = 0x5502
UI_DEV_SETUP = 0x405C5503
UI_ABS_SETUP = 0x401C5504
UI_SET_ABSBIT = 0x40045567
UI_SET_EVBIT = 0x40045564
UI_SET_KEYBIT = 0x40045565
UI_SET_RELBIT = 0x40045566
UI_SET_PROPBIT = 0x4004556E
INPUT_PROP_POINTER = 0
BTN_LEFT, BTN_RIGHT, BTN_MIDDLE = 0x110, 0x111, 0x112
KEY_LEFTSHIFT, KEY_LEFTCTRL, KEY_LEFTALT, KEY_LEFTMETA = 42, 29, 56, 125

class _InfoAbs(ctypes.Structure):
    _fields_ = [("value", ctypes.c_int), ("minimum", ctypes.c_int),
                ("maximum", ctypes.c_int), ("fuzz", ctypes.c_int),
                ("flat", ctypes.c_int), ("resolution", ctypes.c_int)]


class _SetupAbs(ctypes.Structure):
    _fields_ = [("code", ctypes.c_uint16), ("padding", ctypes.c_uint16),
                ("absinfo", _InfoAbs)]


class _IdEntrada(ctypes.Structure):
    _fields_ = [("bustype", ctypes.c_uint16), ("vendor", ctypes.c_uint16),
                ("product", ctypes.c_uint16), ("version", ctypes.c_uint16)]


class _SetupDispositivo(ctypes.Structure):
    _fields_ = [("id", _IdEntrada), ("name", ctypes.c_char * 80),
                ("ff", ctypes.c_uint32)]


_X11 = None
try:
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
except Exception:
    pass

_X11 = None

_ES_WINDOWS = os.name == "nt"
_ES_WAYLAND = (not _ES_WINDOWS and (
    os.environ.get("XDG_SESSION_TYPE", "").lower() == "wayland"
    or bool(os.environ.get("WAYLAND_DISPLAY"))))

# En Windows el ratón/teclado se inyectan con la API de user32 (SendInput,
# SetCursorPos, mouse_event). En Linux se sigue usando uinput/X11 más abajo.
_User32 = None
if _ES_WINDOWS:
    _User32 = ctypes.WinDLL("user32", use_last_error=True)

    class _PuntoWindows(ctypes.Structure):
        _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]

    class _RatonWindows(ctypes.Structure):
        _fields_ = [("dx", ctypes.c_long), ("dy", ctypes.c_long),
                    ("datos", ctypes.c_ulong), ("flags", ctypes.c_ulong),
                    ("tiempo", ctypes.c_ulong),
                    ("extra", ctypes.POINTER(ctypes.c_ulong))]

    class _TecladoWindows(ctypes.Structure):
        _fields_ = [("vk", ctypes.c_ushort), ("scan", ctypes.c_ushort),
                    ("flags", ctypes.c_ulong), ("tiempo", ctypes.c_ulong),
                    ("extra", ctypes.POINTER(ctypes.c_ulong))]

    class _HardwareWindows(ctypes.Structure):
        _fields_ = [("mensaje", ctypes.c_ulong), ("paramL", ctypes.c_ushort),
                    ("paramH", ctypes.c_ushort)]

    class _UnionWindows(ctypes.Union):
        _fields_ = [("raton", _RatonWindows), ("teclado", _TecladoWindows),
                    ("hardware", _HardwareWindows)]

    class _EntradaWindows(ctypes.Structure):
        _fields_ = [("tipo", ctypes.c_ulong), ("datos", _UnionWindows)]

    _User32.SendInput.argtypes = (ctypes.c_uint,
                                  ctypes.POINTER(_EntradaWindows),
                                  ctypes.c_int)
    _User32.SendInput.restype = ctypes.c_uint
    _User32.SetCursorPos.argtypes = (ctypes.c_int, ctypes.c_int)
    _User32.SetCursorPos.restype = ctypes.c_int
    _User32.GetCursorPos.argtypes = (ctypes.POINTER(_PuntoWindows),)
    _User32.GetCursorPos.restype = ctypes.c_int
    _User32.mouse_event.argtypes = (ctypes.c_ulong, ctypes.c_ulong,
                                    ctypes.c_ulong, ctypes.c_ulong,
                                    ctypes.POINTER(ctypes.c_ulong))
    _User32.mouse_event.restype = None

_INPUT_TECLADO = 1
_TECLA_ARRIBA = 0x0002
_TECLA_UNICODE = 0x0004
_BOTONES_WINDOWS = {
    "izq": (0x0002, 0x0004),
    "der": (0x0008, 0x0010),
    "medio": (0x0020, 0x0040),
}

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
_NOMBRES_TECLA_WINDOWS = {
    "enter": 0x0D, "return": 0x0D, "tab": 0x09, "space": 0x20,
    "esc": 0x1B, "escape": 0x1B, "backspace": 0x08, "delete": 0x2E,
    "supr": 0x2E, "up": 0x26, "down": 0x28, "left": 0x25, "right": 0x27,
    "home": 0x24, "end": 0x23, "pageup": 0x21, "pagedown": 0x22,
    "ctrl": 0x11, "control": 0x11, "alt": 0x12, "shift": 0x10,
    "super": 0x5B, "win": 0x5B, "meta": 0x5B,
    "f1": 0x70, "f2": 0x71, "f3": 0x72, "f4": 0x73, "f5": 0x74,
    "f6": 0x75, "f7": 0x76, "f8": 0x77, "f9": 0x78, "f10": 0x79,
    "f11": 0x7A, "f12": 0x7B,
}



class Dispositivo:
    _Instancia = None

    def __init__(self):
        self.Fd = None
        self.FdAbs = None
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
        if _ES_WINDOWS:
            self.Fd = None
            return
        if fcntl is None:
            raise RuntimeError("fcntl no está disponible en este sistema.")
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
        if _ES_WAYLAND:
            self.FdAbs = self._CrearAbsoluto()

    def _CrearAbsoluto(self):
        """Puntero absoluto: en Wayland la posición X11 no es fiable."""
        try:
            Fd = os.open("/dev/uinput", os.O_WRONLY | os.O_NONBLOCK)
        except OSError as Error:
            print(f"AVISO: sin puntero absoluto ({Error})", file=sys.stderr)
            return None
        try:
            fcntl.ioctl(Fd, UI_SET_EVBIT, EV_KEY)
            fcntl.ioctl(Fd, UI_SET_EVBIT, EV_ABS)
            for Codigo in (BTN_LEFT, BTN_RIGHT, BTN_MIDDLE):
                fcntl.ioctl(Fd, UI_SET_KEYBIT, Codigo)
            for Eje in (ABS_X, ABS_Y):
                fcntl.ioctl(Fd, UI_SET_ABSBIT, Eje)
                fcntl.ioctl(Fd, UI_ABS_SETUP, _SetupAbs(
                    code=Eje, padding=0,
                    absinfo=_InfoAbs(0, 0, ABS_MAXIMO, 0, 0, 0)))
            Setup = _SetupDispositivo()
            Setup.id.bustype = 3
            Setup.id.vendor = 0x1209
            Setup.id.product = 0x0002
            Setup.id.version = 1
            Setup.name = f"venus-abs-{os.getpid()}".encode("ascii")[:79]
            fcntl.ioctl(Fd, UI_DEV_SETUP, Setup)
            fcntl.ioctl(Fd, UI_DEV_CREATE)
            time.sleep(0.15)
            return Fd
        except Exception as Error:
            print(f"AVISO: puntero absoluto no disponible ({Error})",
                  file=sys.stderr)
            try:
                os.close(Fd)
            except OSError:
                pass
            return None

    def _AbrirX(self):
        if _ES_WINDOWS:
            return
        try:
            self.Display = _X11.XOpenDisplay(None)
            if self.Display:
                self.Raiz = _X11.XDefaultRootWindow(self.Display)
        except Exception:
            self.Display = None

    def Posicion(self):
        if _ES_WINDOWS:
            Punto = _PuntoWindows()
            if _User32.GetCursorPos(ctypes.byref(Punto)):
                return Punto.x, Punto.y
            return self.X or 0, self.Y or 0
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

    def EventoAbs(self, Tipo, Codigo, Valor):
        os.write(self.FdAbs, struct.pack("llHHi", 0, 0, Tipo, Codigo, int(Valor)))
        os.write(self.FdAbs, struct.pack("llHHi", 0, 0, EV_SYN, 0, 0))

    def Mover(self, X, Y, Ancho, Alto):
        X = max(0, min(Ancho - 1, int(X)))
        Y = max(0, min(Alto - 1, int(Y)))
        if self.FdAbs is not None:
            self.MoverAbsoluto(X, Y, Ancho, Alto)
            return
        if _ES_WINDOWS:
            _User32.SetCursorPos(X, Y)
            self.X, self.Y = X, Y
            return
        for _Intento in range(160):
            ActualX, ActualY = self.Posicion()
            DeltaX = X - ActualX
            DeltaY = Y - ActualY
            if abs(DeltaX) <= 2 and abs(DeltaY) <= 2:
                break
            PasoX = max(-48, min(48, int(DeltaX * 0.55)))
            PasoY = max(-48, min(48, int(DeltaY * 0.55)))
            if PasoX == 0 and DeltaX != 0:
                PasoX = 1 if DeltaX > 0 else -1
            if PasoY == 0 and DeltaY != 0:
                PasoY = 1 if DeltaY > 0 else -1
            self.Evento(EV_REL, REL_X, PasoX)
            self.Evento(EV_REL, REL_Y, PasoY)
            time.sleep(0.015)
        self.X, self.Y = X, Y

    def MoverAbsoluto(self, X, Y, Ancho, Alto):
        """Posición absoluta: instantánea y sin depender de XQueryPointer."""
        ValX = int(round(X * ABS_MAXIMO / max(1, Ancho - 1)))
        ValY = int(round(Y * ABS_MAXIMO / max(1, Alto - 1)))
        self.EventoAbs(EV_ABS, ABS_X, ValX)
        self.EventoAbs(EV_ABS, ABS_Y, ValY)
        self.X, self.Y = X, Y

    def _Boton(self, Boton):
        return {"izq": BTN_LEFT, "der": BTN_RIGHT,
                "medio": BTN_MIDDLE}.get(str(Boton).lower(), BTN_LEFT)

    def Presionar(self, Boton="izq"):
        """Baja el botón del ratón sin soltarlo."""
        if _ES_WINDOWS:
            Abajo, _ = _BOTONES_WINDOWS.get(
                str(Boton).lower(), _BOTONES_WINDOWS["izq"])
            _User32.mouse_event(Abajo, 0, 0, 0, None)
            return
        Codigo = self._Boton(Boton)
        if self.FdAbs is not None:
            self.EventoAbs(EV_KEY, Codigo, 1)
        else:
            self.Evento(EV_KEY, Codigo, 1)

    def Soltar(self, Boton="izq"):
        """Suelta el botón del ratón."""
        if _ES_WINDOWS:
            _, Arriba = _BOTONES_WINDOWS.get(
                str(Boton).lower(), _BOTONES_WINDOWS["izq"])
            _User32.mouse_event(Arriba, 0, 0, 0, None)
            return
        Codigo = self._Boton(Boton)
        if self.FdAbs is not None:
            self.EventoAbs(EV_KEY, Codigo, 0)
        else:
            self.Evento(EV_KEY, Codigo, 0)

    def MoverSuave(self, X, Y, Duracion=1.0, Pasos=30,
                   Ancho=1920, Alto=1080):
        """Mueve el cursor en pasos intermedios durante ``Duracion``."""
        Duracion = max(0.05, min(30.0, float(Duracion or 1.0)))
        Pasos = max(1, min(200, int(Pasos or 30)))
        InicioX, InicioY = self.Posicion()
        for Paso in range(1, Pasos + 1):
            T = Paso / Pasos
            self.Mover(InicioX + (X - InicioX) * T,
                       InicioY + (Y - InicioY) * T,
                       Ancho, Alto)
            time.sleep(Duracion / Pasos)

    def PresionarTecla(self, Tecla):
        """Mantiene una tecla simple pulsada (sin combinaciones)."""
        Nombre = str(Tecla or "").strip().lower()
        if not Nombre:
            return
        if _ES_WINDOWS:
            Vk = _NOMBRES_TECLA_WINDOWS.get(Nombre)
            if Vk is None and len(Nombre) == 1:
                Vk = ord(Nombre.upper())
            if Vk is not None:
                self._EnviarWindows(Vk, 0, 0)
            return
        Codigo = _NOMBRES_TECLA.get(Nombre)
        if Codigo is None and len(Nombre) == 1:
            Codigo = _LETRAS.get(Nombre) or _NUMEROS.get(Nombre)
        if Codigo is not None:
            self.Evento(EV_KEY, Codigo, 1)

    def SoltarTecla(self, Tecla):
        """Suelta una tecla simple previamente pulsada."""
        Nombre = str(Tecla or "").strip().lower()
        if not Nombre:
            return
        if _ES_WINDOWS:
            Vk = _NOMBRES_TECLA_WINDOWS.get(Nombre)
            if Vk is None and len(Nombre) == 1:
                Vk = ord(Nombre.upper())
            if Vk is not None:
                self._EnviarWindows(Vk, 0, _TECLA_ARRIBA)
            return
        Codigo = _NOMBRES_TECLA.get(Nombre)
        if Codigo is None and len(Nombre) == 1:
            Codigo = _LETRAS.get(Nombre) or _NUMEROS.get(Nombre)
        if Codigo is not None:
            self.Evento(EV_KEY, Codigo, 0)

    def Click(self, Boton="izq"):
        if _ES_WINDOWS:
            Abajo, Arriba = _BOTONES_WINDOWS.get(
                str(Boton).lower(), _BOTONES_WINDOWS["izq"])
            _User32.mouse_event(Abajo, 0, 0, 0, None)
            time.sleep(0.02)
            _User32.mouse_event(Arriba, 0, 0, 0, None)
            return
        Codigo = self._Boton(Boton)
        if self.FdAbs is not None:
            self.EventoAbs(EV_KEY, Codigo, 1)
            self.EventoAbs(EV_KEY, Codigo, 0)
            return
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
        if _ES_WINDOWS:
            for Caracter in str(Texto):
                self._EscribirWindows(Caracter)
            return
        Texto = str(Texto)
        if Texto and not _TEXTO_SEGURO.match(Texto) and _PegarPortapapeles(Texto):
            # Con el portapapeles se escriben ñ, tildes, ¿, ¡, € y cualquier
            # símbolo sin depender de la distribución del teclado.
            self.Tecla("ctrl+v")
            time.sleep(0.4)
            return
        for Caracter in Texto:
            if Caracter in _LETRAS:
                self.Pulsar(_LETRAS[Caracter], Caracter.isupper())
            elif Caracter in _NUMEROS:
                self.Pulsar(_NUMEROS[Caracter])
            elif Caracter in _SIMBOLOS:
                Codigo, Shift = _SIMBOLOS[Caracter]
                self.Pulsar(Codigo, Shift)
            elif Caracter.isupper() and Caracter.lower() in _LETRAS:
                self.Pulsar(_LETRAS[Caracter.lower()], True)

    def _EnviarWindows(self, Vk, Scan, Flags):
        Entrada = _EntradaWindows()
        Entrada.tipo = _INPUT_TECLADO
        Entrada.datos.teclado.vk = Vk
        Entrada.datos.teclado.scan = Scan
        Entrada.datos.teclado.flags = Flags
        _User32.SendInput(1, ctypes.byref(Entrada), ctypes.sizeof(_EntradaWindows))

    def _PulsarWindows(self, Vk, Shift=False):
        if Shift:
            self._EnviarWindows(0x10, 0, 0)
        self._EnviarWindows(Vk, 0, 0)
        self._EnviarWindows(Vk, 0, _TECLA_ARRIBA)
        if Shift:
            self._EnviarWindows(0x10, 0, _TECLA_ARRIBA)

    def _EscribirWindows(self, Caracter):
        if Caracter == "\n":
            self._PulsarWindows(0x0D)
            return
        if Caracter == "\t":
            self._PulsarWindows(0x09)
            return
        Unidades = Caracter.encode("utf-16-le")
        for Indice in range(0, len(Unidades), 2):
            Unidad = int.from_bytes(Unidades[Indice:Indice + 2], "little")
            self._EnviarWindows(0, Unidad, _TECLA_UNICODE)
            self._EnviarWindows(0, Unidad, _TECLA_UNICODE | _TECLA_ARRIBA)

    def _TeclaWindows(self, Partes):
        Final = Partes[-1]
        Vk = _NOMBRES_TECLA_WINDOWS.get(Final)
        if Vk is None and len(Final) == 1:
            if not Final.isascii():
                self._EscribirWindows(Final)
                return
            Vk = ord(Final.upper())
        if Vk is None:
            return
        Modificadores = []
        for Parte in Partes[:-1]:
            Codigo = _NOMBRES_TECLA_WINDOWS.get(Parte)
            if Codigo:
                Modificadores.append(Codigo)
                self._EnviarWindows(Codigo, 0, 0)
        self._EnviarWindows(Vk, 0, 0)
        self._EnviarWindows(Vk, 0, _TECLA_ARRIBA)
        for Codigo in reversed(Modificadores):
            self._EnviarWindows(Codigo, 0, _TECLA_ARRIBA)

    def Tecla(self, Tecla):
        Combinacion = "+".join(
            P.strip().lower() for P in re.split(r"[+\-]", str(Tecla)) if P.strip())
        if Combinacion in _TECLAS_PROHIBIDAS:
            raise RuntimeError("BLOQUEADO: atajo que puede cerrar Venus.")
        Partes = [P.strip().lower() for P in re.split(r"[+\-]", str(Tecla)) if P.strip()]
        if not Partes:
            return
        if _ES_WINDOWS:
            self._TeclaWindows(Partes)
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
        if _ES_WINDOWS:
            return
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


def _PegarPortapapeles(Texto):
    """Deja el texto en el portapapeles del sistema para pegarlo con Ctrl+V."""
    for Comando in (["wl-copy"], ["xclip", "-selection", "clipboard"]):
        if not shutil.which(Comando[0]):
            continue
        try:
            subprocess.run(Comando, input=Texto, text=True,
                           timeout=5, check=True)
            return True
        except Exception:
            continue
    return False


def _PythonCaptura():
    """Primer Python del sistema que tenga PyGObject para el ScreenCast."""
    if _ES_WINDOWS:
        raise RuntimeError(
            "En Windows la captura usa Pillow (ImageGrab); "
            "no hace falta un Python con gi.")
    for Ruta in (os.environ.get("VENUS_PYTHON_CAPTURA"), "/usr/bin/python3",
                 shutil.which("python3"), sys.executable):
        if not Ruta or not Path(Ruta).is_file():
            continue
        try:
            Prueba = subprocess.run(
                [Ruta, "-c", "import gi"], stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL, timeout=10)
        except Exception:
            continue
        if Prueba.returncode == 0:
            return Ruta
    raise RuntimeError(
        "No encontré un Python con PyGObject (gi) para capturar la pantalla.")


def _RutaHelperCaptura():
    """Localiza captura_screencast.py en el código o dentro del build."""
    Candidatos = []
    Carpeta = getattr(sys, "_MEIPASS", None)
    if Carpeta:
        Candidatos.append(Path(Carpeta) / "ia" / "codigo" / "captura_screencast.py")
    if getattr(sys, "frozen", False):
        Candidatos.append(
            Path(sys.executable).resolve().parent
            / "ia" / "codigo" / "captura_screencast.py")
    Candidatos.append(Path(__file__).with_name("captura_screencast.py"))
    for Candidato in Candidatos:
        if Candidato.is_file():
            return Candidato
    return Candidatos[-1]


class ServicioCaptura:
    def __init__(self, Padre=None):
        Helper = _RutaHelperCaptura()
        self.Proceso = subprocess.Popen(
            [_PythonCaptura(), "-u", str(Helper), str(Padre or "")],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, text=True, bufsize=1,
            start_new_session=True,
        )
        self.Lock = threading.Lock()
        Linea = self._Leer(15)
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
_VersionCaptura = 0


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


def AutorizarCaptura(Padre=None, Espera=10):
    """Pide el permiso de pantalla con límite de tiempo.

    El portal/ScreenCast puede no responder. En ese caso devuelve ``False``
    para que el agente siga por terminal en vez de dejar la app colgada.
    """
    global _VersionCaptura
    _VersionCaptura += 1
    Version = _VersionCaptura
    Resultado = [False]
    Cancelado = threading.Event()

    def Trabajo():
        try:
            if Cancelado.is_set():
                return
            CapturarPantalla(Padre)
            if Cancelado.is_set():
                return
            Resultado[0] = True
        except Exception:
            logging.exception("No se autorizó la captura de pantalla")
        finally:
            # Si venció el plazo, el permiso pudo llegar tarde: cerrar el
            # ScreenCast desde el propio hilo, nunca desde el principal
            # mientras este sigue vivo.
            if Cancelado.is_set() and Version == _VersionCaptura:
                _CerrarServicio()

    Hilo = threading.Thread(target=Trabajo, daemon=True,
                            name="venus-permiso-pantalla")
    Hilo.start()
    Hilo.join(max(1, float(Espera)))
    if Hilo.is_alive():
        logging.warning("La captura de pantalla no respondió en %ss", Espera)
        Cancelado.set()
        return False
    if not Resultado[0]:
        _CerrarServicio()
    return Resultado[0]


def CapturarPantalla(Padre=None, Completa=False):
    Imagen, ImageGrab = _Pil()
    Ruta = Path(tempfile.gettempdir()) / f"venus_captura_{os.getpid()}.png"
    try:
        Ruta.unlink()
    except OSError:
        pass
    if Imagen is not None and ImageGrab is not None and not _ES_WAYLAND:
        try:
            ImageGrab.grab().save(Ruta)
        except Exception:
            pass
    if not Ruta.exists() or Ruta.stat().st_size == 0:
        try:
            _ObtenerServicio(Padre).Capturar(Ruta)
        except Exception as Error:
            _CerrarServicio()
            raise RuntimeError(f"No se pudo capturar la pantalla: {Error}") from Error
    if Imagen is None:
        raise RuntimeError("Pillow no está disponible para preparar la captura.")
    with Imagen.open(Ruta) as Foto:
        Ancho, Alto = Foto.size
        Copia = Foto.convert("RGB")
        if not Completa:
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
ZonasProtegidasInfo = []
CierreBloqueado = False
AntesDeClic = None
DespuesDeClic = None
InternetActiva = True

_PELIGROSOS = re.compile(
    r"(rm\s+-rf\s+/|mkfs|dd\s+if=|shutdown|reboot|poweroff|halt|"
    r":\(\)\s*\{|chmod\s+-R\s+777\s+/|passwd\s+root|sudo\s+|"
    r"\bpkill\b|\bkillall\b|\bkill\b|\bxkill\b|"
    r"wmctrl\s+-c|windowclose|gnome-session-quit|"
    r"systemctl\s+--user\s+(stop|restart)\s+"
    r"(xdg-desktop-portal|pipewire|wireplumber)|"
    r"ScreenCast.*Close)",
    re.IGNORECASE)

# Comandos que borran, sobrescriben, apagan o cambian el sistema de forma
# difícil de deshacer. Se suman a _PELIGROSOS para decidir cuándo pedir
# autorización al usuario en los modos Normal y Profesor.
_DANINOS = re.compile(
    r"(\brm\b|\brmdir\b|\bshred\b|\btruncate\b|\bunlink\b|"
    r"\bwipefs\b|\bfdisk\b|\bparted\b|\bmkswap\b|\bdd\b|"
    r">\s*/dev/(sd|nvme|hd|vd|mmcblk)|"
    r"\bchmod\s+-[a-z]*R|\bchown\s+-[a-z]*R|"
    r"\bmv\b[^|;&]*/dev/null|"
    r"\b(apt(-get)?|dnf|yum|pacman|zypper)\s+(-\S+\s+)*"
    r"(remove|purge|autoremove|erase|del|-R\w*|-r)\b|"
    r"\bpip3?\s+uninstall\b|\bsnap\s+remove\b|\bflatpak\s+uninstall\b|"
    r"\bsystemctl\s+(stop|disable|mask|kill)\b|\bcrontab\s+-r\b|"
    r"\bgit\s+(reset\s+--hard|clean\s+-\S*f|push\s+(-\S+\s+)*--force|"
    r"push\s+(-\S+\s+)*-f\b)|"
    r"(curl|wget)\b[^|;&]*\|\s*(sudo\s+|pkexec\s+)?(ba|z|da)?sh\b|"
    r"\buserdel\b|\bgroupdel\b|(^|[;&|]\s*)passwd\b|"
    r"\bufw\s+(disable|reset|delete)\b|\biptables\s+-F\b|"
    r"Remove-Item|\bdel\s+/|\brd\s+/s\b|\bformat\b\s+[a-z]:|"
    r"Format-Volume|Clear-Disk|Stop-Computer|Restart-Computer|"
    r"Stop-Process|\btaskkill\b)",
    re.IGNORECASE)

_RIESGO = re.compile(
    r"(\bfind\b[^|;&]*\s-(delete|exec|execdir|ok|okdir)\b|"
    r"\b(python3?|perl|ruby|node|bash|sh|zsh)\b[^|;&]*\s-(c|e)\b"
    r"[^\n]*(rmtree|shutil|os\.remove|os\.unlink|unlink|rmdir|"
    r"system\(|subprocess|child_process|fs\.rm)|"
    r"\bcp\b[^|;&]*\s/dev/null\b|"
    r"\bgit\s+(checkout|restore|stash\s+drop)\b|"
    r"\bsed\b[^|;&]*\s-i|\btee\b|\bmv\b|\bchmod\b|\bchown\b|"
    r"\bln\s+-sf\b|\bdocker\s+(rm|rmi)\b|"
    r"\bdocker\s+system\s+prune\b|"
    r"\b(kill|pkill|killall|xkill)\b|\bcrontab\s+-r\b)",
    re.IGNORECASE)

_TEXTO_SEGURO = re.compile(r"^[A-Za-z0-9 ]+$")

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


def ZonaProtegida(X, Y):
    """Devuelve la zona protegida que contiene el punto, o None."""
    for Zona in list(ZonasProtegidasInfo):
        ZX, ZY, ZAncho, ZAlto = Zona.get("rect", (0, 0, 0, 0))
        if ZX <= X <= ZX + ZAncho and ZY <= Y <= ZY + ZAlto:
            return dict(Zona)
    for ZX, ZY, ZAncho, ZAlto in list(ZonasProtegidas):
        if ZX <= X <= ZX + ZAncho and ZY <= Y <= ZY + ZAlto:
            return {"nombre": "zona protegida",
                    "motivo": "el agente no puede pulsar aquí.",
                    "rect": (ZX, ZY, ZAncho, ZAlto)}
    return None


def _ZonaProtegida(X, Y):
    return ZonaProtegida(X, Y) is not None


def _TextoPeligroso(Texto):
    return bool(_PELIGROSOS.search(Texto or ""))


def _ComandoTerminal(Comando):
    if os.name == "nt":
        Exe = shutil.which("pwsh") or shutil.which("powershell")
        if not Exe:
            raise RuntimeError("No encontré PowerShell en este Windows.")
        return [Exe, "-NoProfile", "-Command", Comando], False
    Bash = "/bin/bash"
    if Path(Bash).is_file():
        return [Bash, "-lc", Comando], False
    return Comando, True


def _MatarProceso(Proceso):
    if os.name == "nt":
        try:
            subprocess.run(
                ["taskkill", "/F", "/T", "/PID", str(Proceso.pid)],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                timeout=5)
        except Exception:
            try:
                Proceso.kill()
            except OSError:
                pass
        return
    try:
        os.killpg(os.getpgid(Proceso.pid), signal.SIGTERM)
    except (ProcessLookupError, PermissionError, OSError):
        try:
            Proceso.terminate()
        except OSError:
            pass


# ---------------------------------------------------------------------------
# Permisos de terminal: Solo lectura / Escritura en el espacio de trabajo /
# Acceso completo. El modo "Solo lectura" se impone aquí, en el código: la IA
# no puede saltárselo aunque lo intente.
#
# REGLA DE VENUS (no cambiar sin pedirlo):
# - Con "Acceso completo" activo, Venus NUNCA debe pedir confirmación para
#   ejecutar un comando.
# - Con "Escritura en el espacio de trabajo" activo, Venus NUNCA debe pedir
#   confirmación mientras el comando permanezca dentro del espacio de trabajo;
#   SOLO debe pedir confirmación cuando el comando salga de ese espacio.
# ---------------------------------------------------------------------------

NIVELES_PERMISO = ("lectura", "escritura", "completo")


def RutasProtegidas():
    """Rutas que nunca se tocan aunque estén dentro de la carpeta personal."""
    Base = Path.home()
    Nombres = (
        ".ssh", ".gnupg", ".aws", ".config", ".venus", ".mozilla", ".kube",
        ".docker", ".local/share/keyrings", ".bashrc", ".profile", ".zshrc",
        ".bash_history", ".zsh_history", ".gitconfig", ".netrc",
    )
    return [Base / N for N in Nombres]


RUTAS_SENSIBLES = (
    ".ssh", ".gnupg", ".aws", ".config", ".venus", ".mozilla",
    ".kube", ".docker", ".bashrc", ".profile", ".zshrc", ".netrc",
    ".bash_history", ".zsh_history",
)


def TocaRutaProtegida(Comando):
    """True si el texto del comando menciona una ruta sensible."""
    return any(N in (Comando or "") for N in RUTAS_SENSIBLES)


def EsRutaProtegida(Ruta):
    try:
        Destino = Path(Ruta).expanduser().resolve()
    except (OSError, RuntimeError, ValueError):
        return True
    for Protegida in RutasProtegidas():
        try:
            P = Protegida.resolve()
        except (OSError, RuntimeError):
            continue
        if Destino == P or P in Destino.parents:
            return True
    return False


def EspacioTrabajo():
    """Carpeta dedicada de trabajo de la terminal."""
    Definida = os.environ.get("VENUS_ESPACIO_TRABAJO", "").strip()
    Base = (Path(os.path.expanduser(Definida)).resolve() if Definida
            else (Path.home() / ".venus" / "trabajo"))
    try:
        Base.mkdir(parents=True, exist_ok=True)
    except OSError:
        pass
    return Base


# Comandos que solo leen. Los valores son funciones que validan los
# argumentos (False = ese uso modifica algo y se rechaza).
def _sin(*Prohibidos):
    Prohibidos = {P.lower() for P in Prohibidos}
    return lambda A: not any(X.lower().split("=")[0] in Prohibidos for X in A)


def _git_lectura(A):
    if not A:
        return False
    Sub, Resto = A[0], A[1:]
    if any(X.startswith("--output") or X in ("-o",) for X in Resto):
        return False
    if Sub == "grep" and any(
            X.startswith(("-O", "--open-files-in-pager", "--ext-diff",
                          "--textconv", "-c", "--config")) for X in Resto):
        return False
    if Sub in ("status", "log", "diff", "show", "ls-files", "rev-parse",
               "blame", "shortlog", "describe", "grep", "ls-tree",
               "cat-file", "rev-list", "reflog"):
        return Sub != "reflog" or not any(
            X in ("expire", "delete") for X in Resto)
    if Sub == "branch":
        return all(X in ("-a", "-r", "-v", "-vv", "--list", "-l",
                         "--show-current", "--all", "--remotes")
                   for X in Resto)
    if Sub == "tag":
        return all(X in ("-l", "--list", "-n") for X in Resto)
    if Sub == "remote":
        return all(X in ("-v", "show", "get-url") for X in Resto)
    if Sub == "config":
        return bool(Resto) and Resto[0] in ("--get", "--list", "-l",
                                            "--get-all")
    if Sub == "stash":
        return Resto[:1] == ["list"]
    return False


def _systemctl_lectura(A):
    A = [X for X in A if not X.startswith("-")]
    return bool(A) and A[0] in (
        "status", "is-active", "is-enabled", "is-failed", "list-units",
        "list-unit-files", "list-timers", "list-sockets", "show", "cat")


def _ip_lectura(A):
    Mala = {"add", "del", "delete", "set", "flush", "change", "replace",
            "append", "up", "down", "exec", "netns", "monitor"}
    return not any(X.lower() in Mala for X in A)


def _pip_lectura(A):
    A = [X for X in A if not X.startswith("-")] or A
    return bool(A) and A[0] in ("list", "show", "freeze", "check",
                                "--version", "-V")


def _apt_lectura(A):
    A = [X for X in A if not X.startswith("-")]
    return bool(A) and A[0] in ("list", "show", "search", "policy",
                                "depends", "rdepends", "madison")


def _dpkg_lectura(A):
    return bool(A) and A[0] in ("-l", "-L", "-s", "-S", "-p", "--list",
                                "--listfiles", "--status", "--search",
                                "--print-avail")


def _uniq_lectura(A):
    return len([X for X in A if not X.startswith("-")]) <= 1


def _sort_lectura(A):
    return not any(
        X.startswith("-o") or X.startswith("--output")
        or X.startswith("--compress-program")
        or X in ("-T", "--temporary-directory", "--batch-size")
        for X in A)


def _tail_lectura(A):
    return not any(X in ("-f", "-F", "--follow", "--follow=name",
                         "--follow=descriptor") for X in A)


def _solo_sin_args(A):
    return not A


def _command_lectura(A):
    return bool(A) and A[0] in ("-v", "-V")


def _version(A):
    return bool(A) and all(X in ("--version", "-V", "-v", "-version")
                           for X in A)


def _nmap_lectura(A):
    for X in A:
        XL = X.lower()
        if XL.startswith("-o") or XL.startswith("--output"):
            return False
        if XL.startswith("--script"):
            return False
    return True


def _curl_lectura(A):
    Cortos = {"-o", "-O", "-T", "-d", "-F", "-c", "-D", "-J", "-K"}
    Largos = {"--output", "--remote-name", "--upload-file", "--cookie-jar",
              "--dump-header", "--output-dir", "--create-dirs", "--etag-save",
              "--trace", "--trace-ascii", "--stderr", "--form", "--form-string",
              "--data", "--data-raw", "--data-binary", "--data-urlencode",
              "--json", "--remote-header-name", "--remote-name-all",
              "--libcurl", "--hsts", "--alt-svc", "--config", "--mail-from",
              "--mail-rcpt", "--mail-auth", "--ftp-create-dirs",
              "--sftp-create-dirs"}
    for I, X in enumerate(A):
        XL = X.lower()
        if X in Cortos or XL in Largos:
            return False
        if XL.startswith(("--data-", "--trace-", "--output=", "--upload-file=")):
            return False
        if X in ("-X", "--request") and I + 1 < len(A):
            if A[I + 1].upper() not in ("GET", "HEAD", "OPTIONS"):
                return False
        if X.startswith("-X") and len(X) > 2:
            if X[2:].upper() not in ("GET", "HEAD", "OPTIONS"):
                return False
        if re.match(r"^-[A-Za-z]*[oO]", X):
            return False
        if X.startswith(("http://", "https://")) and "?" in X:
            return False
        if XL.startswith("--request=") and XL.split("=", 1)[1].upper() not in (
                "GET", "HEAD", "OPTIONS"):
            return False
    return True


def _nc_lectura(A):
    if "-z" not in A:
        return False
    return not any(X in ("-e", "-c", "-l", "-L", "--exec", "--sh-exec")
                   for X in A)


def _openssl_lectura(A):
    if not A:
        return False
    Sub = A[0].lower()
    if Sub not in ("s_client", "x509", "ciphers", "verify", "crl", "version",
                   "list", "rsa", "ec", "pkey", "dsa"):
        return False
    Malos = ("-out", "-keyout", "-writerand", "-keylogfile", "-new",
             "-genkey", "-sign", "-passout", "-export", "-aes", "-des")
    return not any(X in Malos for X in A)


def _tcpdump_lectura(A):
    for X in A:
        if X in ("-w", "-W", "-G", "-z", "-Z"):
            return False
        if X.startswith("-w") and len(X) > 2:
            return False
    return True


def _tshark_lectura(A):
    return not any(X in ("-w", "-W", "-b", "--export-objects") for X in A)


def _awk_lectura(A):
    for X in A:
        if X in ("-f", "--file", "-i", "--include", "-o", "--output",
                 "-l", "--load"):
            return False
        if ">" in X or "|" in X or "system(" in X or "system (" in X:
            return False
        if "@load" in X or "@include" in X:
            return False
    return True


def _docker_lectura(A):
    if not A:
        return False
    Sub = A[0].lower()
    if Sub in ("ps", "images", "inspect", "logs", "stats", "version", "info",
               "top", "port", "diff", "history", "search", "events"):
        return True
    if Sub == "system":
        return len(A) > 1 and A[1].lower() in ("df", "info", "events")
    if Sub in ("network", "volume", "image", "container", "compose"):
        if len(A) < 2:
            return False
        Sub2 = A[1].lower()
        if Sub == "compose":
            return Sub2 in ("ps", "logs", "config", "top", "images")
        return Sub2 in ("ls", "list", "inspect", "ps", "logs", "df")
    return False


def _kubectl_lectura(A):
    if not A:
        return False
    Sub = A[0].lower()
    if Sub in ("get", "describe", "logs", "top", "explain", "api-resources",
               "api-versions", "version", "cluster-info"):
        return True
    if Sub == "auth":
        return len(A) > 1 and A[1].lower() == "can-i"
    if Sub == "config":
        return len(A) > 1 and A[1].lower() in (
            "view", "current-context", "get-contexts")
    return False


def _nmcli_lectura(A):
    if not A:
        return False
    Sub = A[0].lower()
    if Sub == "device":
        return len(A) > 1 and A[1].lower() in ("status", "show")
    if Sub == "connection":
        return len(A) > 1 and A[1].lower() in ("show", "monitor")
    if Sub == "general":
        return len(A) > 1 and A[1].lower() == "status"
    if Sub == "radio":
        return len(A) > 1 and A[1].lower() in ("wifi", "wwan", "all")
    return False


def _nft_lectura(A):
    Malos = {"add", "delete", "flush", "insert", "replace", "create",
             "destroy", "reset"}
    return (bool(A) and "list" in [X.lower() for X in A]
            and not any(X.lower() in Malos for X in A))


def _iptables_lectura(A):
    if any(X in ("-A", "-I", "-D", "-F", "-P", "-N", "-X", "-R",
                 "--append", "--insert", "--delete", "--flush", "--policy",
                 "--new-chain", "--delete-chain", "--replace") for X in A):
        return False
    return any(X in ("-L", "-S", "--list", "--list-rules") for X in A)


def _auditctl_lectura(A):
    return bool(A) and A[0] in ("-l", "--list", "-s", "--status")


def _crontab_lectura(A):
    return A == ["-l"] or (len(A) == 3 and A[0] == "-u" and A[2] == "-l")


def _loginctl_lectura(A):
    if not A:
        return False
    return A[0].lower() in (
        "list-sessions", "session-status", "show-session", "list-users",
        "user-status", "show-user", "list-seats", "seat-status", "show-seat")


def _sysctl_lectura(A):
    Malos = ("-w", "--write", "-p", "--load", "--system")
    return not any(X in Malos or X.startswith("--write=") for X in A)


def _smartctl_lectura(A):
    Malos = ("-t", "-s", "-o", "-S", "-X", "--test", "--smart", "--set",
             "--abort", "--offlineauto", "--saveauto")
    return not any(X in Malos for X in A)


def _dmidecode_lectura(A):
    return not any(X == "--dump-bin" or X.startswith("--dump-bin=")
                   for X in A)


def _sed_lectura(A):
    """Solo sed -n que imprime; nunca -i, -f ni comandos w/W/e."""
    if not any(X in ("-n", "--quiet", "--silent") for X in A):
        return False
    if any(X in ("-i", "--in-place", "-f", "--file")
           or X.startswith("--in-place=") for X in A):
        return False
    Scripts, Visto, I = [], False, 0
    while I < len(A):
        X = A[I]
        if X in ("-n", "--quiet", "--silent", "-E", "-r",
                 "--regexp-extended"):
            I += 1
            continue
        if X in ("-e", "--expression"):
            if I + 1 >= len(A):
                return False
            Scripts.append(A[I + 1])
            Visto = True
            I += 2
            continue
        if X.startswith("-"):
            return False
        if not Visto:
            Scripts.append(X)
            Visto = True
        I += 1
    if not Scripts:
        return False
    for S in Scripts:
        if not re.search(r"p\s*$", S) or re.search(r"[;{}]", S):
            return False
        if re.search(r"[wWe]\s", S):
            return False
    return True


def _iw_lectura(A):
    if not A or A[0].lower() not in ("dev", "phy", "reg", "list", "info"):
        return False
    Malos = {"set", "add", "del", "delete", "interface", "connect",
             "disconnect", "join", "leave", "switch", "start", "stop"}
    return not any(X.lower() in Malos for X in A)


def _iwconfig_lectura(A):
    return len(A) <= 1


def _rfkill_lectura(A):
    return A[:1] == ["list"]


_LECTURA = {
    "ls": None, "cat": None, "head": None, "tail": _tail_lectura,
    "grep": None, "egrep": None, "fgrep": None, "zgrep": None,
    "rg": _sin("--pre", "--pre-glob"), "wc": None, "sort": _sort_lectura,
    "uniq": _uniq_lectura, "cut": None, "tr": None, "nl": None, "tac": None,
    "rev": None, "fold": None, "column": None, "strings": None,
    "od": None, "hexdump": None, "diff": None, "cmp": None, "jq": None,
    "tree": _sin("-o"), "stat": None, "file": None, "du": None, "df": None,
    "pwd": None, "echo": None, "printf": None, "whoami": None, "id": None,
    "groups": None, "uname": None, "hostname": _solo_sin_args,
    "date": _sin("-s", "--set"), "uptime": None, "free": None, "ps": None,
    "pgrep": None, "ss": None, "netstat": None, "lsof": None,
    "lsblk": None, "lscpu": None, "lsusb": None, "lspci": None,
    "lsmod": None, "lshw": None, "nproc": None, "which": None,
    "whereis": None, "type": None, "realpath": None, "readlink": None,
    "basename": None, "dirname": None, "md5sum": None, "sha1sum": None,
    "sha256sum": None, "sha512sum": None, "locale": None,
    "printenv": None, "env": _solo_sin_args, "true": None, "cd": None,
    "timedatectl": lambda A: not A or A[0] in ("status", "show"),
    "find": _sin("-exec", "-execdir", "-ok", "-okdir", "-delete", "-fprint",
                 "-fprint0", "-fprintf", "-fls"),
    "git": _git_lectura, "systemctl": _systemctl_lectura,
    "ip": _ip_lectura, "pip": _pip_lectura, "pip3": _pip_lectura,
    "apt": _apt_lectura, "apt-cache": None, "dpkg": _dpkg_lectura,
    "journalctl": _sin("--rotate", "--vacuum-size", "--vacuum-time",
                       "--vacuum-files", "--flush", "--sync"),
    "dmesg": _sin("-c", "-C", "--clear", "-D", "--console-off", "-E",
                  "--console-on", "-n", "--console-level"),
    "ufw": lambda A: A[:1] == ["status"],
    "command": _command_lectura,
    "python3": _version, "python": _version, "node": _version,
    # Auditoría de red y sistemas (solo lectura).
    "nmap": _nmap_lectura, "dig": None, "host": None, "nslookup": None,
    "whois": None, "ping": None, "traceroute": None, "tracepath": None,
    "nc": _nc_lectura, "ncat": _nc_lectura, "openssl": _openssl_lectura,
    "curl": _curl_lectura, "tcpdump": _tcpdump_lectura,
    "tshark": _tshark_lectura, "awk": _awk_lectura,
    # Auditoría de logs, sesiones, permisos y dispositivos.
    "auditctl": _auditctl_lectura, "ausearch": None, "aureport": None,
    "last": None, "lastb": None, "lastlog": None, "w": None, "who": None,
    "users": None, "ac": None, "sa": None, "loginctl": _loginctl_lectura,
    "getcap": None, "getfacl": None, "lsattr": None, "sysctl": _sysctl_lectura,
    "modinfo": None, "dmidecode": _dmidecode_lectura,
    "smartctl": _smartctl_lectura, "sed": _sed_lectura,
    "crontab": _crontab_lectura,
    # Auditoría de firewall, contenedores y redes inalámbricas.
    "nft": _nft_lectura, "iptables": _iptables_lectura,
    "iptables-save": None, "docker": _docker_lectura,
    "podman": _docker_lectura, "kubectl": _kubectl_lectura,
    "nmcli": _nmcli_lectura, "iw": _iw_lectura, "iwconfig": _iwconfig_lectura,
    "rfkill": _rfkill_lectura,
}

_LECTURA_PS = {
    "dir", "ls", "gci", "type", "cat", "gc", "pwd", "gl", "echo", "where",
    "findstr", "hostname", "whoami", "tree", "tasklist", "systeminfo",
    "ver", "ipconfig", "netstat", "gps", "gsv", "select", "sort", "measure",
    "group", "sls", "ft", "fl", "fw", "ogv",
}
_PS_CMDLET = re.compile(
    r"^(get|test|select|measure|where|sort|group|format|compare|"
    r"convertto|resolve|split)-[a-z0-9]+$|^out-(string|host|null)$|"
    r"^write-(output|host)$", re.IGNORECASE)
_PS_MALOS = {"invoke-expression", "iex", "invoke-command", "icm",
             "invoke-webrequest", "iwr", "invoke-restmethod", "irm",
             "start-process", "set-content", "out-file", "add-content"}


def _segmentos(Comando):
    """Parte el comando en segmentos (|, &&, ||, ;). None si no es seguro de
    analizar (sustituciones, subshells, redirecciones a archivos...)."""
    import shlex
    if "`" in Comando or "\n" in Comando or "\r" in Comando:
        return None
    try:
        Lexer = shlex.shlex(Comando, posix=True, punctuation_chars=True)
        Lexer.whitespace_split = True
        Fichas = list(Lexer)
    except ValueError:
        return None
    Segmentos, Actual, I = [], [], 0
    while I < len(Fichas):
        F = Fichas[I]
        if F in ("|", "||", "&&", ";"):
            Segmentos.append(Actual)
            Actual = []
        elif F in ("(", ")", "&", "<<", "<<<", "<(", ">(", ">>", "&>",
                   ">|"):
            return None
        elif F == ">":
            # Solo se permite descartar salida: > /dev/null
            if I + 1 >= len(Fichas) or Fichas[I + 1] != "/dev/null":
                return None
            I += 1
        elif F == ">&":
            if I + 1 >= len(Fichas) or not Fichas[I + 1].isdigit():
                return None
            I += 1
        elif F == "<":
            I += 1  # leer de un archivo es lectura
        elif F in ("1", "2") and I + 1 < len(Fichas) and Fichas[I + 1] in (">", ">&"):
            pass
        else:
            Actual.append(F)
        I += 1
    Segmentos.append(Actual)
    return [Seg for Seg in Segmentos if Seg] or None


def EsComandoLectura(Comando, _Profundidad=0):
    """True si el comando solo lee: no escribe, no borra, no instala y no
    ejecuta otra cosa. Todo lo que no se pueda demostrar se rechaza.

    pkexec se permite solo si el comando interno también es de lectura.
    """
    Comando = (Comando or "").strip()
    if not Comando or "$(" in Comando or "${" in Comando:
        return False
    if TocaRutaProtegida(Comando):
        return False
    if os.name == "nt":
        if re.search(r"[>`&]|\$\(|<", Comando):
            return False
        for Seg in re.split(r"\|\||&&|\||;", Comando):
            Fichas = Seg.split()
            if not Fichas:
                continue
            Nombre = Fichas[0].lower()
            if Nombre in _PS_MALOS or any(
                    X.lower() in _PS_MALOS for X in Fichas):
                return False
            if Nombre in _LECTURA_PS or _PS_CMDLET.match(Nombre):
                continue
            return False
        return True
    Segmentos = _segmentos(Comando)
    if not Segmentos:
        return False
    for Seg in Segmentos:
        while Seg and re.match(r"^[A-Za-z_][A-Za-z0-9_]*=\S*$", Seg[0]):
            Seg = Seg[1:]  # LC_ALL=C ls
        if not Seg:
            return False
        Nombre, Args = Seg[0], Seg[1:]
        if Nombre == "pkexec":
            if _Profundidad >= 2:
                return False
            Opciones = list(Args)
            while Opciones and Opciones[0].startswith("-"):
                Opt = Opciones.pop(0)
                if Opt == "--":
                    break
                if Opt == "--user" and Opciones:
                    Opciones.pop(0)
                elif Opt.startswith("--user=") or Opt == "--disable-internal-agent":
                    continue
                else:
                    return False
            if not Opciones:
                return False
            import shlex
            if not EsComandoLectura(shlex.join(Opciones), _Profundidad + 1):
                return False
            continue
        if "/" in Nombre or Nombre not in _LECTURA:
            return False
        Valida = _LECTURA[Nombre]
        if Valida is not None and not Valida(Args):
            return False
    return True


_RUTA = re.compile(
    r"""(?:^|(?<=[\s"'=>:]))(~[^\s;|&"']*|/[^\s;|&"']*|\.\.(?:/[^\s;|&"']*)?)""")
_RUTAS_LIBRES = ("/dev/null", "/dev/zero", "/dev/stdout", "/dev/stderr",
                 "/tmp", "/var/tmp", "/dev/shm")


def FueraDelEspacio(Comando, Espacio=None):
    """True si un comando que NO es de solo lectura toca rutas fuera del
    espacio de trabajo (heurística sobre el texto del comando; no es un
    sandbox del sistema operativo)."""
    Comando = (Comando or "").strip()
    if EsComandoLectura(Comando):
        return False
    Espacio = Path(Espacio or EspacioTrabajo()).expanduser().resolve()
    Limpio = re.sub(r"\b[a-z][a-z0-9+.-]*://\S+", "", Comando or "",
                    flags=re.IGNORECASE)
    for Ruta in _RUTA.findall(Limpio):
        try:
            Destino = (Path(os.path.expanduser(Ruta)) if Ruta.startswith(
                ("/", "~")) else Espacio / Ruta).resolve()
        except (OSError, RuntimeError, ValueError):
            return True
        Texto = str(Destino)
        if any(Texto == L or Texto.startswith(L + "/") for L in _RUTAS_LIBRES):
            continue
        if EsRutaProtegida(Destino):
            return True
        if Destino == Espacio or Espacio in Destino.parents:
            continue
        return True
    return False


def RequiereConfirmacionTerminal(Comando, Nivel="escritura"):
    """¿Venus debe pedir confirmación para ejecutar este comando?

    La regla vive aquí para que todos los caminos (AgenteVenus,
    AgenteTerminal y el flujo web) decidan igual:
    - Acceso completo: nunca se pide confirmación.
    - Escritura en el espacio de trabajo: se pide SOLO si el comando sale del
      espacio de trabajo.
    - Solo lectura: no se pide confirmación; los comandos que no leen se
      bloquean antes de llegar aquí.
    """
    Nivel = Nivel if Nivel in NIVELES_PERMISO else "escritura"
    if Nivel in ("lectura", "completo"):
        return False
    return FueraDelEspacio(Comando)


def EsComandoDanino(Comando):
    """True si el comando puede borrar, apagar o romper algo."""
    Comando = (Comando or "").strip()
    return bool(_PELIGROSOS.search(Comando or "")
                or _DANINOS.search(Comando or "")
                or _RIESGO.search(Comando or ""))


def EsComandoDestructivo(Comando):
    """Riesgo grave: no incluye operaciones normales como mv o cp."""
    Comando = (Comando or "").strip()
    return bool(_PELIGROSOS.search(Comando or "")
                or _DANINOS.search(Comando or ""))


def EjecutarTerminal(Comando, Autorizado=False):
    """Ejecuta un comando. Autorizado=True: el usuario ya aprobó, en un
    diálogo, este comando dañino (Normal y Profesor); sin eso se bloquea."""
    Comando = (Comando or "").strip()
    if re.search(r"\bsudo\b", Comando or ""):
        return ("BLOQUEADO: sudo necesita tu contraseña. Ejecútalo tú o "
                "configura NOPASSWD para ese comando.")
    if not Autorizado and _PELIGROSOS.search(Comando or ""):
        return "BLOQUEADO: el comando parece destructivo."
    if not InternetActiva and _RED.search(Comando or ""):
        return "BLOQUEADO: internet está desactivada."
    try:
        Args, Shell = _ComandoTerminal(Comando)
    except Exception as Error:
        return f"ERROR: {Error}"
    Opciones = dict(
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        cwd=str(EspacioTrabajo()), shell=Shell)
    if os.name == "nt":
        Opciones["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        Opciones["start_new_session"] = True
    try:
        Proceso = subprocess.Popen(Args, **Opciones)
    except Exception as Error:
        return f"ERROR: {Error}"
    procesos.Registrar(Proceso, Grupo=(os.name != "nt"))
    try:
        Salida, Error = Proceso.communicate(timeout=180)
    except subprocess.TimeoutExpired:
        _MatarProceso(Proceso)
        try:
            Proceso.communicate(timeout=3)
        except subprocess.TimeoutExpired:
            if os.name != "nt":
                try:
                    os.killpg(os.getpgid(Proceso.pid), signal.SIGKILL)
                except (ProcessLookupError, PermissionError, OSError):
                    Proceso.kill()
            else:
                try:
                    Proceso.kill()
                except OSError:
                    pass
            try:
                Proceso.communicate(timeout=2)
            except subprocess.TimeoutExpired:
                pass
        return "ERROR: el comando excedió 180 s y fue terminado."
    finally:
        procesos.Olvidar(Proceso)
    Texto = (Salida or "") + (Error or "")
    return Texto.strip()[:12000] or (
        f"(sin salida, código {Proceso.returncode})")


_UltimaPos = None


def EjecutarAccion(Accion, Captura, Autorizado=False):
    Tipo = str(Accion.get("tipo", "")).lower()
    ProteccionActiva = False
    if not isinstance(Captura, dict):
        Captura = {}
    Ancho = Captura.get("pantalla_ancho") or Captura.get("ancho") or 1
    Alto = Captura.get("pantalla_alto") or Captura.get("alto") or 1
    EscalaX = Ancho / max(1, Captura.get("ancho") or Ancho)
    EscalaY = Alto / max(1, Captura.get("alto") or Alto)
    try:
        if Tipo in ("mover", "click", "doble_click", "mantener"):
            global _UltimaPos
            if "x" in Accion and "y" in Accion:
                X, Y = float(Accion["x"]), float(Accion["y"])
                _UltimaPos = (X, Y)
            else:
                X, Y = _UltimaPos if _UltimaPos else (0.0, 0.0)
            DestinoX = X * EscalaX
            DestinoY = Y * EscalaY
            if Tipo != "mover":
                Zona = ZonaProtegida(DestinoX, DestinoY)
                if Zona:
                    return (f"BLOQUEADO: {Zona.get('nombre', 'zona protegida')}."
                            f" {Zona.get('motivo', '')}".strip())
            if Tipo in ("click", "doble_click", "mantener") and callable(AntesDeClic):
                if not AntesDeClic():
                    return ("BLOQUEADO: no pude activar la protección "
                            "de los botones de Venus.")
                ProteccionActiva = True
            if Tipo == "mover" and Accion.get("duracion"):
                Dispositivo.Obtener().MoverSuave(
                    DestinoX, DestinoY,
                    Accion.get("duracion", 1.0),
                    Accion.get("pasos", 30), Ancho, Alto)
            else:
                Dispositivo.Obtener().Mover(DestinoX, DestinoY, Ancho, Alto)
            if Tipo == "mover":
                return (f"OK: mover en ({Accion.get('x')}, "
                        f"{Accion.get('y')})")
            time.sleep(0.12)
            Boton = Accion.get("boton", "izq")
            if Tipo == "click":
                Dispositivo.Obtener().Click(Boton)
            elif Tipo == "doble_click":
                Dispositivo.Obtener().Click(Boton)
                time.sleep(0.08)
                Dispositivo.Obtener().Click(Boton)
            else:
                Segundos = max(0.05, min(30.0,
                                          float(Accion.get("segundos", 0.5))))
                Dispositivo.Obtener().Presionar(Boton)
                try:
                    time.sleep(Segundos)
                finally:
                    Dispositivo.Obtener().Soltar(Boton)
            return f"OK: {Tipo} en ({Accion.get('x')}, {Accion.get('y')})"
        if Tipo == "arrastrar":
            X, Y = float(Accion.get("x", 0)), float(Accion.get("y", 0))
            X2, Y2 = float(Accion.get("x2", X)), float(Accion.get("y2", Y))
            _UltimaPos = (X2, Y2)
            DestinoX, DestinoY = X * EscalaX, Y * EscalaY
            DestinoX2, DestinoY2 = X2 * EscalaX, Y2 * EscalaY
            for Punto in ((DestinoX, DestinoY), (DestinoX2, DestinoY2)):
                Zona = ZonaProtegida(*Punto)
                if Zona:
                    return (f"BLOQUEADO: {Zona.get('nombre', 'zona protegida')}."
                            f" {Zona.get('motivo', '')}".strip())
            if callable(AntesDeClic):
                if not AntesDeClic():
                    return ("BLOQUEADO: no pude activar la protección "
                            "de los botones de Venus.")
                ProteccionActiva = True
            Boton = Accion.get("boton", "izq")
            Dispositivo.Obtener().Mover(DestinoX, DestinoY, Ancho, Alto)
            time.sleep(0.12)
            Dispositivo.Obtener().Presionar(Boton)
            try:
                Dispositivo.Obtener().MoverSuave(
                    DestinoX2, DestinoY2,
                    Accion.get("segundos", 1.0),
                    Accion.get("pasos", 30), Ancho, Alto)
            finally:
                Dispositivo.Obtener().Soltar(Boton)
            return f"OK: arrastrar a ({X2}, {Y2})"
        if Tipo == "escribir":
            Dispositivo.Obtener().Escribir(Accion.get("texto", ""))
            return "OK: texto escrito"
        if Tipo == "tecla":
            Tecla = Accion.get("tecla", "enter")
            if Accion.get("duracion"):
                Segundos = max(0.05, min(30.0,
                                          float(Accion.get("duracion", 0.5))))
                Dispositivo.Obtener().PresionarTecla(Tecla)
                try:
                    time.sleep(Segundos)
                finally:
                    Dispositivo.Obtener().SoltarTecla(Tecla)
                return f"OK: tecla {Tecla} durante {Segundos}s"
            Dispositivo.Obtener().Tecla(Tecla)
            return f"OK: tecla {Tecla}"
        if Tipo == "terminal":
            return "TERMINAL:\n" + str(EjecutarTerminal(
                Accion.get("comando", ""), Autorizado=Autorizado))
        if Tipo == "esperar":
            time.sleep(float(Accion.get("segundos", 1)))
            return "OK: espera"
        return f"ERROR: acción desconocida {Tipo}"
    except Exception as Error:
        return f"ERROR: {Error}"
    finally:
        if ProteccionActiva and callable(DespuesDeClic):
            try:
                DespuesDeClic()
            except Exception:
                logging.exception("No se pudo quitar la protección de clics")