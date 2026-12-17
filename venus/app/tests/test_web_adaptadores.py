"""Adaptadores web específicos y fallback universal."""
import json

from ia.codigo.web.motor_web import (AdaptadorGenerico, CargarAdaptador,
                                    SelectorDetener, SitioDeUrl)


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


def test_deepseek_ignora_adaptador_viejo(monkeypatch, tmp_path):
    """«.ds-markdown» a secas también lee el razonamiento de DeepThink."""
    from ia.codigo.web import motor_web

    (tmp_path / "deepseek.json").write_text(
        json.dumps({
            "sitio": "deepseek",
            "respuesta": ".ds-markdown",
            "detener": "button[aria-label*=\"Stop\"]",
        }),
        encoding="utf-8")
    monkeypatch.setattr(motor_web, "CarpetaAdaptadores", lambda: tmp_path)
    A = motor_web.CargarAdaptador("deepseek")
    assert A["respuesta"] == ".ds-markdown.ds-assistant-message-main-content"
    assert "role=\"button\"" in SelectorDetener(A)
