"""Tests de detección de navegadores (sin lanzar ninguno)."""
import pytest

from ia.codigo.web import navegadores


def test_detectar_devuelve_estructura():
    Detectados = navegadores.Detectar()
    assert isinstance(Detectados, list)
    for Navegador in Detectados:
        assert {"nombre", "titulo", "familia", "soportado",
                "ejecutable", "perfiles", "perfil"} <= set(Navegador)
        assert Navegador["perfiles"]
        assert Navegador["perfil"] in Navegador["perfiles"]


def test_buscar_ignora_mayusculas():
    Detectados = navegadores.Detectar()
    if not Detectados:
        pytest.skip("no hay navegadores instalados")
    Primero = Detectados[0]
    assert navegadores.Buscar(Primero["nombre"].upper())


def test_auto_solo_devuelve_soportados():
    Auto = navegadores.ElegirAuto()
    if Auto is None:
        pytest.skip("no hay navegador con CDP instalado")
    assert Auto["soportado"] is True
    assert Auto["familia"] == "chromium"


def test_etiquetas_incluyen_propio_y_auto():
    Etiquetas = navegadores.Etiquetas()
    Valores = [Valor for _, Valor in Etiquetas]
    assert "" in Valores
    assert "auto" in Valores
