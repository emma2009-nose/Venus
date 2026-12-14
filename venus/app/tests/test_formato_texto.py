"""El formateador común de respuestas: párrafos, negritas y bloques."""
from venus.text import SegmentosFormato


def _texto(Segmentos):
    return "".join(Texto for Texto, _Estilos in Segmentos)


def _con(Segmentos, Estilo):
    return "".join(Texto for Texto, Estilos in Segmentos if Estilo in Estilos)


def test_conserva_parrafos_y_quita_negritas():
    Segmentos = SegmentosFormato("**IDEA CENTRAL:** Uno.\n\nDos.")
    Texto = _texto(Segmentos)
    assert "Uno.\n\nDos." in Texto
    assert "**" not in Texto
    assert _con(Segmentos, "negrita") == "IDEA CENTRAL:"


def test_cabecera_y_lista():
    Segmentos = SegmentosFormato("## ANALOGÍA\n\n1. Uno\n2. Dos")
    assert _con(Segmentos, "titulo") == "ANALOGÍA"
    assert "ANALOGÍA" in _texto(Segmentos)
    assert _con(Segmentos, "lista") == "1. Uno2. Dos"
    assert "##" not in _texto(Segmentos)


def test_bloque_de_codigo_no_se_interpreta():
    Segmentos = SegmentosFormato("Antes\n\n```\n**no** tocar\n```\n\nDespués")
    Texto = _texto(Segmentos)
    assert "**no** tocar" in Texto
    assert "Antes" in Texto and "Después" in Texto
    assert _con(Segmentos, "negrita") == ""
    assert "**no** tocar" in _con(Segmentos, "codigo")


def test_codigo_en_linea():
    Segmentos = SegmentosFormato("Usa `control.py` y listo.")
    assert "`" not in _texto(Segmentos)
    assert _con(Segmentos, "codigo_linea") == "control.py"


def test_lista_suelta_y_titulo_quedan_juntos():
    Segmentos = SegmentosFormato(
        "**CÓMO FUNCIONA:**\n\n1. Uno\n\n2. Dos\n\n## RESUMEN\n\nFin")
    Texto = _texto(Segmentos)
    assert "CÓMO FUNCIONA:\n1. Uno\n2. Dos" in Texto
    assert _con(Segmentos, "titulo") == "RESUMEN"
