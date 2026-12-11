"""El ejecutor de terminal debe devolver siempre el texto de la salida.

Regresión: un comando exitoso devolvía None porque el return con la salida
había quedado dentro del bloque except TimeoutExpired (código muerto). El
agente y el marcador web mostraban "None" en lugar del resultado.
"""
import sys

import pytest

from ia.codigo import control


@pytest.fixture(autouse=True)
def espacio(tmp_path, monkeypatch):
    """La terminal trabaja en su carpeta de trabajo: en pruebas, tmp_path."""
    monkeypatch.setattr(control, "EspacioTrabajo", lambda: tmp_path)
    monkeypatch.setattr(control, "InternetActiva", True)
    return tmp_path


def test_comando_exitoso_devuelve_salida():
    Salida = control.EjecutarTerminal("echo hola")
    assert Salida == "hola"


def test_comando_sin_salida_informa_codigo():
    Salida = control.EjecutarTerminal("true")
    assert "(sin salida" in Salida
    assert "0" in Salida


def test_comando_escribe_en_el_espacio_de_trabajo(espacio):
    control.EjecutarTerminal("echo dato > prueba.txt")
    assert (espacio / "prueba.txt").read_text(encoding="utf-8").strip() == "dato"


def test_sudo_se_bloquea():
    Salida = control.EjecutarTerminal("sudo rm -rf /")
    assert Salida.startswith("BLOQUEADO")


def test_ejecutar_accion_terminal_incluye_salida():
    Salida = control.EjecutarAccion(
        {"tipo": "terminal", "comando": "echo accion"}, {})
    assert Salida == "TERMINAL:\naccion"


def test_ejecutar_accion_terminal_sin_captura():
    Salida = control.EjecutarAccion(
        {"tipo": "terminal", "comando": "echo sin-foto"}, None)
    assert Salida == "TERMINAL:\nsin-foto"
