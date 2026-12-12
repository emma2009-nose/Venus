"""Adaptadores web específicos y fallback universal."""
from ia.codigo.web.motor_web import (AdaptadorGenerico, CargarAdaptador,
                                    SitioDeUrl)


def test_chatgpt_tiene_adaptador():
    assert SitioDeUrl("https://chatgpt.com/c/abc") == "chatgpt"
    A = CargarAdaptador("chatgpt")
    assert A.get("subir")
    assert A.get("entrada")
    assert "data-content-search-unit-key" in A.get("respuesta")


def test_perplexity_tiene_adaptador():
    assert SitioDeUrl("https://www.perplexity.ai/search") == "perplexity"
    A = CargarAdaptador("perplexity")
    assert A.get("subir")


def test_kimi_usa_generico_si_no_hay_json():
    assert SitioDeUrl("https://kimi.com/chat") == "kimi"
    A = CargarAdaptador("kimi")
    assert A.get("subir")


def test_generico_declara_subida():
    A = AdaptadorGenerico("otro")
    assert A.get("subir")
    assert A.get("subir_archivos")
    assert A.get("adjuntar")
