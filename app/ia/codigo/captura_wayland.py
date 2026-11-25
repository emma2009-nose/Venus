#!/usr/bin/python3
import shutil
import sys

import gi
gi.require_version("Gio", "2.0")
from gi.repository import Gio, GLib

if len(sys.argv) < 2:
    raise SystemExit(2)
Destino = sys.argv[1]
Padre = sys.argv[2] if len(sys.argv) > 2 else ""

Bus = Gio.bus_get_sync(Gio.BusType.SESSION)
Resultado = {}
Loop = GLib.MainLoop()
Token = "venus_captura"
Unico = Bus.get_unique_name().lstrip(":").replace(".", "_")
RutaEsperada = f"/org/freedesktop/portal/desktop/request/{Unico}/{Token}"
Resultado["handle"] = RutaEsperada


def AlResponder(_Conexion, _Emisor, Ruta, _Interfaz, _Senal, Parametros):
    if not Resultado.get("handle") or Ruta != Resultado["handle"]:
        return
    Codigo, Datos = Parametros.unpack()
    if Codigo == 0:
        Resultado["uri"] = str(Datos.get("uri", ""))
    else:
        Resultado["error"] = f"permiso denegado ({Codigo})"
    Loop.quit()


Bus.signal_subscribe(
    "org.freedesktop.portal.Desktop",
    "org.freedesktop.portal.Request",
    "Response",
    RutaEsperada,
    None,
    Gio.DBusSignalFlags.NONE,
    AlResponder,
)


def Llamar():
    try:
        Proxy = Gio.DBusProxy.new_sync(
            Bus, Gio.DBusProxyFlags.NONE, None,
            "org.freedesktop.portal.Desktop",
            "/org/freedesktop/portal/desktop",
            "org.freedesktop.portal.Screenshot", None)
        Proxy.call_sync(
            "Screenshot", GLib.Variant(
                "(sa{sv})", (Padre, {
                    "handle_token": GLib.Variant("s", Token),
                    "interactive": GLib.Variant("b", True),
                })),
            Gio.DBusCallFlags.NONE, -1, None)
    except Exception as Error:
        Resultado["error"] = str(Error)
        Loop.quit()
    return False


GLib.idle_add(Llamar)
def Tiempo():
    Resultado["error"] = "tiempo agotado"
    Loop.quit()
    return False


GLib.timeout_add_seconds(120, Tiempo)
Loop.run()

if Resultado.get("uri"):
    Origen = Gio.File.new_for_uri(Resultado["uri"]).get_path()
    if Origen:
        shutil.copyfile(Origen, Destino)
        raise SystemExit(0)
print(Resultado.get("error", "sin respuesta"), file=sys.stderr)
raise SystemExit(3)
