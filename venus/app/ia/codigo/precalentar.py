"""Carga el modelo local de P antes de que el usuario lo necesite.

Ollama tarda minutos en cargar 6 GB cuando la RAM está justa. Si el primer
mensaje del chat es el que dispara la carga, parece que Venus se colgó.
Se lanza una petición mínima en segundo plano al cambiar de perfil o al abrir
la consola, y el modelo queda caliente (keep_alive) para el primer mensaje.
"""
import logging
import threading
import time

_Bloqueo = threading.Lock()
_EnCurso = False
_Ultimo = 0.0
MinimoEntreIntentos = 120


def PrecalentarP():
    """Carga el modelo local de P. Devuelve True si lo intentó."""
    from .proveedores import CargarTodas
    from .ai import NodoIA

    P = next((X for X in CargarTodas(ParaUso=True) if X.Rol == "P"), None)
    if P is None or P.Tipo != "local" or not P.Lista():
        return False
    try:
        Nodo = NodoIA(P)
        Inicio = time.perf_counter()
        Nodo.Completar([{"role": "user", "content": "hola"}],
                       MaxTokens=4, IgnorarPrompts=True)
        logging.info("Modelo local precalentado (%s) en %.1f s",
                     P.Modelo, time.perf_counter() - Inicio)
        return True
    except Exception:
        logging.exception("No se pudo precalentar el modelo local")
        return False


def PrecalentarEnSegundoPlano(Forzar=False):
    """Evita repetir el precalentado en cada cambio de configuración."""
    global _EnCurso, _Ultimo
    with _Bloqueo:
        if _EnCurso:
            return
        if not Forzar and time.time() - _Ultimo < MinimoEntreIntentos:
            return
        _EnCurso = True

    def Tarea():
        global _EnCurso, _Ultimo
        try:
            PrecalentarP()
        finally:
            _Ultimo = time.time()
            _EnCurso = False

    threading.Thread(target=Tarea, daemon=True).start()
