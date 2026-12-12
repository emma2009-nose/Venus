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


def test_gemini_mismo_esquema():
    A = CargarAdaptador("gemini")
    assert "ql-editor" in A["entrada"]
    assert "contenteditable" in A["entrada"]          # fallback (lección ChatGPT)
    assert A["respuesta"] == ".model-response-text"   # selector estrecho
    assert "cdk-visually-hidden" in A["excluir_texto"]  # texto oculto de Angular
    assert any("conversación" in S for S in A["contexto_lleno"])
    assert A.get("sesion_obligatoria") is True
    assert A["chats"]["url_re"] == "/app/[0-9a-zA-Z]{6,}"
