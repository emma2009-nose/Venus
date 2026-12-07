"""La captura no debe confundir el mensaje del usuario con la respuesta."""
from ia.codigo.web.captura import EsNueva


def test_nodo_nuevo_por_conteo():
    assert EsNueva("Hola", 3, 2, "antes") is True


def test_nodo_ignorado_si_es_el_mensaje_enviado():
    assert EsNueva("hola", 3, 2, "antes", "hola") is False


def test_nodo_reutilizado_por_cambio_de_texto():
    assert EsNueva("respuesta nueva", 2, 2, "respuesta vieja") is True


def test_sin_texto_no_es_respuesta():
    assert EsNueva("", 3, 2, "") is False


def test_texto_igual_al_anterior_no_es_nueva():
    assert EsNueva("mismo", 3, 2, "mismo") is False
