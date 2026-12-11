"""Conduce un navegador *real* por CDP, con la sesión del usuario.

Por qué así:
- Playwright puede controlar cualquier navegador de la familia Chromium
  (Opera, Chrome, Chromium, Brave, Edge, Vivaldi) mediante ``connect_over_cdp``.
- El navegador se lanza con su propio ``--user-data-dir``: la sesión que el
  usuario ya tiene iniciada se reutiliza sin volver a hacer login.
- Los snaps (Opera GX) no pueden escribir en directorios ocultos ni en el
  ``/tmp`` real, por eso el perfil espejo vive en ``~/venus-navegadores``.

El perfil se copia una vez (espejo) y se refresca con ``--refrescar-perfil``.
"""
from __future__ import annotations

import json
import os
import shutil
import socket
import stat
import subprocess
import time
import urllib.request
from pathlib import Path

BASE = Path.home() / ".venus" / "navegadores"

#: Carpeta visible para los perfiles espejo de navegadores snap. Un snap no
#: puede escribir en carpetas ocultas del home (SingletonLock: Permission
#: denied) y aborta sin abrir el puerto CDP; por eso Opera GX necesita el
#: espejo en una ruta visible.
BASE_SNAP = Path.home() / "venus-navegadores"

#: Nombres que no aportan sesión y pesan mucho.
_PATRONES = shutil.ignore_patterns(
    "Cache", "Code Cache", "GPUCache", "DawnCache", "ShaderCache",
    "GrShaderCache", "GraphiteDawnCache", "Service Worker",
    "Crashpad", "SingletonLock", "SingletonSocket", "SingletonCookie",
)


def _Ignorar(Directorio, Nombres):
    """Patrones conocidos + cualquier archivo especial (FIFOs, sockets)."""
    Ignorar = set(_PATRONES(Directorio, Nombres))
    for Nombre in Nombres:
        Ruta = os.path.join(Directorio, Nombre)
        try:
            Modo = os.lstat(Ruta).st_mode
        except OSError:
            Ignorar.add(Nombre)
            continue
        if not (stat.S_ISREG(Modo) or stat.S_ISDIR(Modo) or stat.S_ISLNK(Modo)):
            Ignorar.add(Nombre)
    return Ignorar


class NavegadorRealError(RuntimeError):
    """No se pudo preparar o conectar el navegador real."""


def _Vivo(Puerto):
    try:
        with urllib.request.urlopen(
                f"http://127.0.0.1:{int(Puerto)}/json/version", timeout=0.8) as R:
            return R.status == 200
    except Exception:
        return False


def _PuertoLibre(Desde=9225):
    for Puerto in range(Desde, Desde + 80):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as S:
            S.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                S.bind(("127.0.0.1", Puerto))
                return Puerto
            except OSError:
                continue
    raise NavegadorRealError("No hay ningún puerto libre para CDP.")


def _RutaEstado(Nombre):
    return BASE / ".estado" / f"{Nombre}.json"


def _LeerEstado(Nombre):
    try:
        with open(_RutaEstado(Nombre), "r", encoding="utf-8") as F:
            Datos = json.load(F)
        return Datos if isinstance(Datos, dict) else {}
    except (OSError, ValueError):
        return {}


def _EscribirEstado(Nombre, Datos):
    Ruta = _RutaEstado(Nombre)
    Ruta.parent.mkdir(parents=True, exist_ok=True)
    with open(Ruta, "w", encoding="utf-8") as F:
        json.dump(Datos, F)


def _EsSnap(Navegador):
    """True si el navegador se ejecuta desde un paquete snap."""
    return str(Navegador.get("ejecutable") or "").lstrip().startswith("/snap/")


def CarpetaEspejo(Navegador):
    """Carpeta donde vive el perfil espejo de este navegador.

    Los snap van a ~/venus-navegadores (visible); el resto a la carpeta de
    datos. Si el espejo está en la otra carpeta, se mueve sin copiarlo.
    """
    Nombre = Navegador["nombre"]
    if _EsSnap(Navegador):
        Preferida, Alterna = BASE_SNAP, BASE
    else:
        Preferida, Alterna = BASE, BASE_SNAP
    Destino = Preferida / f"{Nombre}-espejo"
    Antiguo = Alterna / f"{Nombre}-espejo"
    if not Destino.exists() and Antiguo.is_dir():
        try:
            Preferida.mkdir(parents=True, exist_ok=True)
            os.replace(Antiguo, Destino)
        except OSError:
            pass
    return Preferida


def _BorrarEspejo(Navegador):
    Ruta = CarpetaEspejo(Navegador) / f"{Navegador['nombre']}-espejo"
    if Ruta.is_dir():
        shutil.rmtree(Ruta, ignore_errors=True)


def PrepararPerfil(Navegador, Refrescar=False):
    """Copia el perfil del navegador a un espejo que el navegador pueda usar."""
    Base = CarpetaEspejo(Navegador)
    Destino = Base / f"{Navegador['nombre']}-espejo"
    if Refrescar:
        _BorrarEspejo(Navegador)
    Valido = Destino.is_dir()
    if Valido and Navegador.get("familia") == "chromium":
        Valido = (Destino / "Default").is_dir()
    if not Valido:
        if Destino.exists():
            shutil.rmtree(Destino, ignore_errors=True)
        Origen = Path(Navegador["perfil"])
        Temporal = Base / f".{Navegador['nombre']}-espejo-tmp"
        if Temporal.exists():
            shutil.rmtree(Temporal, ignore_errors=True)
        Destino.parent.mkdir(parents=True, exist_ok=True)
        try:
            shutil.copytree(Origen, Temporal, ignore=_Ignorar, symlinks=True)
            os.replace(Temporal, Destino)
        except OSError as E:
            shutil.rmtree(Temporal, ignore_errors=True)
            raise NavegadorRealError(
                f"No se pudo copiar el perfil de {Navegador['titulo']}: {E}") from E
    for Bloqueo in ("SingletonLock", "SingletonSocket", "SingletonCookie"):
        try:
            (Destino / Bloqueo).unlink()
        except OSError:
            pass
    return Destino


def _Contexto(NavegadorPlaywright):
    if NavegadorPlaywright.contexts:
        return NavegadorPlaywright.contexts[0]
    return NavegadorPlaywright.new_context()


def CerrarTodos():
    """Cierra los navegadores espejo lanzados por Venus (PID en el estado)."""
    import signal
    Cerrados = 0
    Carpeta = BASE / ".estado"
    if not Carpeta.is_dir():
        return 0
    for Ruta in Carpeta.glob("*.json"):
        try:
            with open(Ruta, "r", encoding="utf-8") as F:
                Datos = json.load(F)
            Pid = int(Datos.get("pid") or 0)
            if not Pid:
                continue
            Cmd = Path(f"/proc/{Pid}/cmdline").read_bytes()
            if b"--remote-debugging-port" not in Cmd:
                continue
            if os.name == "nt":
                os.kill(Pid, signal.SIGTERM)
            else:
                try:
                    os.killpg(Pid, signal.SIGTERM)
                except (ProcessLookupError, PermissionError, OSError):
                    os.kill(Pid, signal.SIGTERM)
            Cerrados += 1
        except (OSError, ValueError, TypeError):
            continue
    return Cerrados


def Abrir(Pw, Navegador, Refrescar=False):
    """Devuelve un BrowserContext del navegador real (lo lanza si hace falta)."""
    if not Navegador.get("soportado"):
        raise NavegadorRealError(
            f"«{Navegador.get('titulo', '?')}» no se puede conducir por CDP; "
            "usa el modo propio de Venus o la importación de cookies.")

    Nombre = Navegador["nombre"]
    Estado = _LeerEstado(Nombre)
    if not Refrescar and Estado and _Vivo(Estado.get("puerto", 0)):
        try:
            return _Contexto(Pw.chromium.connect_over_cdp(
                f"http://127.0.0.1:{int(Estado['puerto'])}"))
        except Exception:
            pass  # instancia muerta o puerto tomado: se relanza

    Perfil = PrepararPerfil(Navegador, Refrescar)
    Puerto = _PuertoLibre()
    Comando = [
        Navegador["ejecutable"],
        f"--remote-debugging-port={Puerto}",
        f"--user-data-dir={Perfil}",
        "--no-first-run",
        "--no-default-browser-check",
        "about:blank",
    ]
    try:
        Proceso = subprocess.Popen(
            Comando, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            stdin=subprocess.DEVNULL, start_new_session=True)
    except OSError as E:
        raise NavegadorRealError(
            f"No se pudo lanzar {Navegador['titulo']}: {E}") from E

    for _ in range(120):  # hasta ~30 s
        if _Vivo(Puerto):
            break
        time.sleep(0.25)
    else:
        raise NavegadorRealError(
            f"{Navegador['titulo']} no abrió el puerto de depuración CDP.")

    _EscribirEstado(Nombre, {"puerto": Puerto, "perfil": str(Perfil),
                             "pid": Proceso.pid})
    return _Contexto(Pw.chromium.connect_over_cdp(
        f"http://127.0.0.1:{Puerto}"))


def _UrlNormalizada(Url):
    return str(Url or "").split("#")[0].rstrip("/")


def PaginaParaChat(Contexto, Url):
    """Pestaña del navegador real que ya apunta al chat pedido, o None.

    Con el perfil espejo se restauran pestañas de la sesión anterior. Si una
    ya es este chat se reutiliza y se trae al frente, en vez de abrir otra
    pestaña que quedaría en segundo plano.
    """
    Objetivo = _UrlNormalizada(Url)
    if not Objetivo:
        return None
    try:
        Paginas = list(getattr(Contexto, "pages", []) or [])
    except Exception:
        return None
    for Pagina in Paginas:
        try:
            if Pagina.is_closed():
                continue
            Actual = _UrlNormalizada(Pagina.url)
        except Exception:
            continue
        if Actual and Actual == Objetivo:
            return Pagina
    return None
