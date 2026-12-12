"""ChatGPT: adaptador mínimo, con el mismo esquema que DeepSeek.

Sin atributos inventados y sin selector de mensaje del usuario: la garantía
de "respuesta nueva" es la misma que ya usan DeepSeek, Claude y Gemini.
"""
from ia.codigo.web.motor_web import CargarAdaptador


def test_chatgpt_mismo_esquema_que_deepseek():
    A = CargarAdaptador("chatgpt")
    assert A["entrada"] and A["respuesta"]
    assert "data-content-search-unit-key" in A["respuesta"]
    assert "data-chatgpt-assistant-response" not in A["respuesta"]
    assert "mensaje" not in A
    assert A.get("sin_sesion") and A.get("sesion_obligatoria")


def test_chatgpt_no_hereda_selectores_de_otros_sitios():
    A = CargarAdaptador("chatgpt")
    assert "ds-markdown" not in A["respuesta"]
    assert "model-response-text" not in A["respuesta"]


def test_chatgpt_rota_si_el_chat_esta_lleno():
    A = CargarAdaptador("chatgpt")
    assert any("contexto" in S.lower() for S in A["contexto_lleno"])
