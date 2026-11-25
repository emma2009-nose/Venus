#!/usr/bin/python3
import os
import signal
import subprocess
import sys

import gi
gi.require_version("Gio", "2.0")
from gi.repository import Gio, GLib

Padre = sys.argv[1] if len(sys.argv) > 1 else ""
Bus = Gio.bus_get_sync(Gio.BusType.SESSION)
Proxy = Gio.DBusProxy.new_sync(
    Bus, Gio.DBusProxyFlags.NONE, None,
    "org.freedesktop.portal.Desktop",
    "/org/freedesktop/portal/desktop",
    "org.freedesktop.portal.ScreenCast", None)
Unico = Bus.get_unique_name().lstrip(":").replace(".", "_")
Contador = [0]


def Ruta(Token):
    return f"/org/freedesktop/portal/desktop/request/{Unico}/{Token}"


def Pedir(Metodo, Parametros, Token, Firma):
    RutaPeticion = Ruta(Token)
    Resultado = {}
    Loop = GLib.MainLoop()

    def Responder(_C, _E, RutaSenal, _I, _S, ParametrosSenal):
        if RutaSenal != RutaPeticion:
            return
        Codigo, Datos = ParametrosSenal.unpack()
        Resultado["codigo"] = Codigo
        Resultado["datos"] = Datos
        Loop.quit()

    Bus.signal_subscribe(
        "org.freedesktop.portal.Desktop",
        "org.freedesktop.portal.Request", "Response",
        RutaPeticion, None, Gio.DBusSignalFlags.NONE, Responder)
    Proxy.call_sync(Metodo, GLib.Variant(Firma, Parametros),
                    Gio.DBusCallFlags.NONE, -1, None)

    def Tiempo():
        Resultado["codigo"] = -1
        Loop.quit()
        return False

    GLib.timeout_add_seconds(180, Tiempo)
    Loop.run()
    if Resultado.get("codigo") != 0:
        raise RuntimeError(f"{Metodo}: permiso denegado/cancelado")
    return Resultado.get("datos") or {}


Contador[0] += 1
Datos = Pedir("CreateSession", ({
    "handle_token": GLib.Variant("s", f"venus_sesion_{Contador[0]}"),
    "session_handle_token": GLib.Variant("s", f"venus_{os.getpid()}"),
},), f"venus_sesion_{Contador[0]}", "(a{sv})")
Sesion = str(Datos.get("session_handle", ""))
if not Sesion:
    print("ERROR: sin sesión de ScreenCast", file=sys.stderr)
    raise SystemExit(3)

Contador[0] += 1
Pedir("SelectSources", (Sesion, {
    "handle_token": GLib.Variant("s", f"venus_fuentes_{Contador[0]}"),
    "types": GLib.Variant("u", 1),
    "multiple": GLib.Variant("b", False),
    "cursor_mode": GLib.Variant("u", 1),
},), f"venus_fuentes_{Contador[0]}", "(oa{sv})")

Contador[0] += 1
Datos = Pedir("Start", (Sesion, Padre, {
    "handle_token": GLib.Variant("s", f"venus_inicio_{Contador[0]}"),
},), f"venus_inicio_{Contador[0]}", "(osa{sv})")
Streams = Datos.get("streams") or []
if not Streams:
    print("ERROR: ScreenCast no devolvió streams", file=sys.stderr)
    raise SystemExit(4)
Nodo = Streams[0][0]
print(f"NODE {Nodo}", flush=True)
ProcesoGst = [None]


def _MatarGst():
    Proceso = ProcesoGst[0]
    if Proceso is None or Proceso.poll() is not None:
        return
    try:
        os.killpg(os.getpgid(Proceso.pid), signal.SIGTERM)
    except (ProcessLookupError, PermissionError, OSError):
        try:
            Proceso.terminate()
        except OSError:
            pass
    try:
        Proceso.wait(timeout=2)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(os.getpgid(Proceso.pid), signal.SIGKILL)
        except (ProcessLookupError, PermissionError, OSError):
            try:
                Proceso.kill()
            except OSError:
                pass


def _Senal(_Numero, _Cuadro):
    _MatarGst()
    raise SystemExit(0)


signal.signal(signal.SIGTERM, _Senal)
signal.signal(signal.SIGINT, _Senal)

for Linea in sys.stdin:
    Linea = Linea.strip()
    if Linea == "SALIR":
        break
    if not Linea.startswith("CAPTURA "):
        continue
    Destino = Linea[8:].strip()
    Comando = [
        "gst-launch-1.0", "-q", "pipewiresrc", f"path={Nodo}",
        "num-buffers=1", "!", "videoconvert", "!",
        "video/x-raw,format=RGB", "!", "pngenc", "!",
        "filesink", f"location={Destino}",
    ]
    Proceso = None
    try:
        Proceso = subprocess.Popen(
            Comando, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, start_new_session=True)
        ProcesoGst[0] = Proceso
        Salida, Error = Proceso.communicate(timeout=30)
        if Proceso.returncode == 0 and os.path.exists(Destino):
            print("OK", flush=True)
        else:
            print("ERROR " + (Error or "gst-launch falló")[:400], flush=True)
    except subprocess.TimeoutExpired:
        if Proceso is not None:
            try:
                os.killpg(os.getpgid(Proceso.pid), signal.SIGTERM)
            except (ProcessLookupError, PermissionError, OSError):
                Proceso.terminate()
            try:
                Proceso.communicate(timeout=2)
            except subprocess.TimeoutExpired:
                try:
                    os.killpg(os.getpgid(Proceso.pid), signal.SIGKILL)
                except (ProcessLookupError, PermissionError, OSError):
                    Proceso.kill()
        print("ERROR captura agotada", flush=True)
    except Exception as Error:
        print("ERROR " + str(Error)[:400], flush=True)
    finally:
        if ProcesoGst[0] is Proceso:
            ProcesoGst[0] = None
