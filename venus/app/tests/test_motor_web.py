"""Tests del modo web (``ia/codigo/web/motor_web.py``).

La web es la única ruta que no habla con una API: el puente pega el texto en
el cuadro de la página y lee la respuesta. No se lanza Playwright aquí; se
sustituye ``subprocess.run`` para comprobar qué texto se pega de verdad.
"""
from types import SimpleNamespace

import pytest

from ia.codigo.web import motor_web


def _proveedor_web(**extra):
    Datos = dict(Id=4, SitioWeb="https://chat.ejemplo.com", BaseUrl="",
                 TimeoutWeb=30, Nivel="apiPago", Tipo="web")
    Datos.update(extra)
    return SimpleNamespace(**Datos)


class _Proceso:
    """Respuesta falsa del puente (una línea JSON)."""

    def __init__(self, Salida='{"texto": "hecho"}', Error="", Codigo=0):
        self.stdout = Salida
        self.stderr = Error
        self.returncode = Codigo


def _motor(Proveedor):
    Adaptador = {"sitio": "ejemplo", "url_nueva": "https://chat.ejemplo.com"}
    return motor_web.MotorWeb(Proveedor, Adaptador)


def test_el_motor_guarda_su_proveedor():
    Proveedor = _proveedor_web()
    assert _motor(Proveedor).P is Proveedor


def test_llamar_pega_las_reglas_de_modo_web(monkeypatch):
    """Sin reglas, el modelo lee el prompt de sistema como si fuera el usuario."""
    Pegado = {}

    def FalsoRun(Comando, input=None, **Argumentos):
        Pegado["texto"] = input
        return _Proceso()

    monkeypatch.setattr(motor_web.procesos, "Ejecutar", FalsoRun)
    Motor = _motor(_proveedor_web())

    Texto, Fin = Motor.Llamar([{"role": "system", "content": "SOS P"},
                               {"role": "user", "content": "hola"}])

    assert (Texto, Fin) == ("hecho", "stop")
    Pegado = Pegado["texto"]
    assert Pegado.startswith("REGLAS DEL SISTEMA")
    assert "SOS P" in Pegado
    assert Pegado.rstrip().endswith("andamiaje interno.")
    # Y el mensaje del usuario queda entre las dos marcas.
    assert Pegado.index("SOS P") < Pegado.index("hola") < Pegado.index("[RECORDATORIO]")


def test_llamar_sin_sistema_no_inventa_reglas(monkeypatch):
    Pegado = {}

    def FalsoRun(Comando, input=None, **Argumentos):
        Pegado["texto"] = input
        return _Proceso()

    monkeypatch.setattr(motor_web.procesos, "Ejecutar", FalsoRun)
    Motor = _motor(_proveedor_web())

    Motor.Llamar([{"role": "user", "content": "solo usuario"}])

    assert Pegado["texto"] == "solo usuario"


def test_llamar_propaga_el_error_del_puente(monkeypatch):
    def FalsoRun(Comando, input=None, **Argumentos):
        return _Proceso(Salida='{"error": "sin sesión", "tipo": "sesion"}')

    monkeypatch.setattr(motor_web.procesos, "Ejecutar", FalsoRun)
    with pytest.raises(motor_web.ErrorWeb) as Fallo:
        _motor(_proveedor_web()).Llamar([{"role": "user", "content": "hola"}])
    assert Fallo.value.Tipo == "sesion"


def test_envolver_web_tolera_proveedor_ausente():
    Conv = [{"role": "system", "content": "SOS"}]
    Texto = motor_web.EnvolverWeb(Conv, "cuerpo", None)
    assert Texto.startswith("REGLAS DEL SISTEMA")


def test_llamar_pasa_el_navegador_elegido(monkeypatch):
    """El motor debe reenviar el navegador del slot al puente."""
    Visto = {}

    def FalsoRun(Comando, input=None, **Argumentos):
        Visto["comando"] = Comando
        return _Proceso()

    monkeypatch.setattr(motor_web.procesos, "Ejecutar", FalsoRun)
    Proveedor = _proveedor_web(NavegadorWeb="opera-gx")
    Motor = motor_web.MotorWeb(
        Proveedor, {"sitio": "ejemplo", "url_nueva": "https://chat.ejemplo.com"})
    Motor.Llamar([{"role": "user", "content": "hola"}])

    Comando = Visto["comando"]
    assert "--navegador" in Comando
    assert Comando[Comando.index("--navegador") + 1] == "opera-gx"


def test_llamar_pasa_chat_web(monkeypatch, tmp_path):
    """El motor debe reenviar el chat web del slot al puente."""
    from ia.codigo.web import chats
    monkeypatch.setattr(chats, "RUTA", tmp_path / "web_chats.json")
    Visto = {}

    def FalsoRun(Comando, input=None, **Argumentos):
        Visto["comando"] = Comando
        return _Proceso('{"texto": "ok", "chat_url": "https://x/chat/1"}')

    monkeypatch.setattr(motor_web.procesos, "Ejecutar", FalsoRun)
    Proveedor = _proveedor_web(ChatWeb="tesis")
    Motor = motor_web.MotorWeb(
        Proveedor, {"sitio": "ejemplo", "url_nueva": "https://chat.ejemplo.com"})
    Motor.Llamar([{"role": "user", "content": "hola"}])

    Comando = Visto["comando"]
    assert "--chat-nombre" in Comando
    assert Comando[Comando.index("--chat-nombre") + 1] == "tesis"
    assert Proveedor.ChatUrlWeb == "https://x/chat/1"


def test_web_directo_no_envuelve_ni_duplica(monkeypatch, tmp_path):
    from ia.codigo.web import chats
    monkeypatch.setattr(chats, "RUTA", tmp_path / "web_chats.json")
    Visto = {}

    def FalsoRun(Comando, input=None, **K):
        Visto["stdin"] = input
        return _Proceso('{"texto": "ok", "chat_url": ""}')

    monkeypatch.setattr(motor_web.procesos, "Ejecutar", FalsoRun)
    P = _proveedor_web(ChatWeb="")
    M = motor_web.MotorWeb(
        P, {"sitio": "ejemplo", "url_nueva": "https://chat.ejemplo.com"})
    M.Directo = True
    M.Llamar([{"role": "user", "content": "hola"}])
    # Directo: el texto va tal cual, sin envoltorio de reglas, pero con el
    # recordatorio final (sin él la web contesta como chat).
    assert Visto["stdin"].startswith("hola")
    assert "REGLAS DEL SISTEMA" not in Visto["stdin"]
    assert "[RECORDATORIO]" in Visto["stdin"]
    assert Visto["stdin"].count("hola") == 1
