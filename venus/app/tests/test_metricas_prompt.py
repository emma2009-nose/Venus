"""El texto medido incluye todas las capas que se envían al proveedor."""
from ia.codigo import metricas


def test_texto_entrada_incluye_sistemas_extra_y_mensaje():
    assert metricas.textoEntrada(
        ["SISTEMA 1", "SISTEMA 2"], "EXTRA", "MENSAJE"
    ) == "SISTEMA 1\n\nSISTEMA 2\n\nEXTRA\n\nMENSAJE"


def test_texto_entrada_omite_capas_vacias():
    assert metricas.textoEntrada(["", "  "], "", "solo mensaje") == "solo mensaje"


def test_texto_entrada_sin_sistemas_es_el_mensaje():
    assert metricas.textoEntrada((), "", "hola") == "hola"
