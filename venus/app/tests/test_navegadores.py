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


def test_puente_usa_el_navegador_real_por_defecto(monkeypatch):
    """Sin nombre de navegador se usan las cookies del navegador del usuario."""
    import web_bridge

    Falso = {"nombre": "opera-gx", "titulo": "Opera GX", "soportado": True,
             "familia": "chromium"}
    monkeypatch.setattr(web_bridge.navegadores, "ElegirAuto", lambda: Falso)
    assert web_bridge.ElegirNavegador("") is Falso
    assert web_bridge.ElegirNavegador("auto") is Falso


def test_puente_propio_fuerza_chromium_de_venus(monkeypatch):
    import web_bridge

    monkeypatch.setattr(
        web_bridge.navegadores, "ElegirAuto",
        lambda: (_ for _ in ()).throw(AssertionError("no debe preguntar")))
    assert web_bridge.ElegirNavegador("propio") is None
    assert web_bridge.ElegirNavegador("venus") is None


def test_puente_sin_navegador_instalado_cae_al_propio(monkeypatch):
    import web_bridge

    monkeypatch.setattr(web_bridge.navegadores, "ElegirAuto", lambda: None)
    assert web_bridge.ElegirNavegador("") is None


def test_puente_busca_el_navegador_pedido(monkeypatch):
    import web_bridge

    Falso = {"nombre": "chrome", "titulo": "Chrome", "soportado": True,
             "familia": "chromium"}
    Vistos = []

    def Buscar(Nombre):
        Vistos.append(Nombre)
        return Falso

    monkeypatch.setattr(web_bridge.navegadores, "Buscar", Buscar)
    assert web_bridge.ElegirNavegador("chrome") is Falso
    assert Vistos == ["chrome"]
