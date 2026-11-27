import ctypes
import os
import sys
import time
import traceback

RUTA_APP = os.path.join(os.path.expanduser("~"), "Documents", "venus", "app")
RUTA_CONTROL = os.path.join(RUTA_APP, "ia", "codigo", "control.py")

print("== Diagnostico de control en Windows ==")
print("Python:", sys.version.replace("\n", " "))
print("os.name:", os.name)
print("app:", RUTA_APP, "existe:", os.path.isdir(RUTA_APP))
if os.path.exists(RUTA_CONTROL):
    print("control.py:", RUTA_CONTROL,
          "bytes:", os.path.getsize(RUTA_CONTROL),
          "fecha:", time.ctime(os.path.getmtime(RUTA_CONTROL)))
else:
    print("control.py: NO EXISTE en", RUTA_CONTROL)
sys.path.insert(0, RUTA_APP)

Usuario32 = ctypes.WinDLL("user32", use_last_error=True)


class Punto(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]


def Posicion():
    P = Punto()
    if not Usuario32.GetCursorPos(ctypes.byref(P)):
        return None
    return (P.x, P.y)


ANCHO = Usuario32.GetSystemMetrics(0)
ALTO = Usuario32.GetSystemMetrics(1)
print("pantalla:", ANCHO, "x", ALTO)
print("cursor antes:", Posicion())

print("-- SetCursorPos --")
for X, Y in ((400, 400), (1200, 700), (100, 100)):
    Ok = Usuario32.SetCursorPos(X, Y)
    time.sleep(0.25)
    print(f"SetCursorPos({X},{Y}) -> {Ok} error={ctypes.get_last_error()} cursor={Posicion()}")

print("-- mouse_event absoluto (plan B) --")
MOUSEEVENTF_MOVE = 0x0001
MOUSEEVENTF_ABSOLUTE = 0x8000


def MoverAbsoluto(X, Y):
    NX = int(X * 65535 / max(1, ANCHO - 1))
    NY = int(Y * 65535 / max(1, ALTO - 1))
    Usuario32.mouse_event(MOUSEEVENTF_MOVE | MOUSEEVENTF_ABSOLUTE, NX, NY, 0, None)


for X, Y in ((500, 500), (1400, 800), (200, 200)):
    MoverAbsoluto(X, Y)
    time.sleep(0.25)
    print(f"mouse_event absoluto({X},{Y}) -> cursor={Posicion()}")

try:
    Shcore = ctypes.WinDLL("shcore", use_last_error=True)
    Nivel = ctypes.c_int()
    Shcore.GetProcessDpiAwareness(None, ctypes.byref(Nivel))
    print("DPI awareness:", Nivel.value)
except Exception as Error:
    print("DPI awareness: no disponible:", Error)

try:
    from ia.codigo import control
    print("control.py importado desde:", control.__file__)
    print("_ES_WINDOWS:", getattr(control, "_ES_WINDOWS", "NO EXISTE (version vieja)"))
    print("_User32:", getattr(control, "_User32", "NO EXISTE"))
    D = control.Dispositivo()
    print("Dispositivo OK; Fd:", D.Fd, "; posicion:", D.Posicion())
    D.Mover(700, 550, ANCHO, ALTO)
    time.sleep(0.3)
    print("tras control.Mover(700,550):", D.Posicion())
    C = control.CapturarPantalla()
    print("captura:", C.get("pantalla_ancho"), "x", C.get("pantalla_alto"),
          "| miniatura:", C.get("ancho"), "x", C.get("alto"))
except Exception:
    print("FALLO con el control.py del proyecto:")
    traceback.print_exc()
