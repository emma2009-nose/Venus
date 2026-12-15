"""Conversión entre horas de 24 horas y formato am/pm."""
import pytest

from venus.times import FormatearHora, FormatearRango, NormalizarHora


@pytest.mark.parametrize("entrada,minutos,texto", [
    ("00:00", 0, "00:00"),
    ("9:05", 545, "09:05"),
    ("12:00 am", 0, "00:00"),
    ("12:00 pm", 720, "12:00"),
    ("6:30 pm", 1110, "18:30"),
    ("6:30 p. m.", 1110, "18:30"),
    ("11:59 PM", 1439, "23:59"),
    ("7 pm", 1140, "19:00"),
])
def test_normalizar_hora(entrada, minutos, texto):
    assert NormalizarHora(entrada) == (minutos, texto)


@pytest.mark.parametrize("invalida", ["25:00", "13:00 pm", "13 pm", "6:60 pm",
                                      "abc", ""])
def test_rechaza_horas_invalidas(invalida):
    with pytest.raises(ValueError):
        NormalizarHora(invalida)


def test_formatear_hora_12h():
    assert FormatearHora("00:00") == "12:00 am"
    assert FormatearHora("00:30") == "12:30 am"
    assert FormatearHora("12:00") == "12:00 pm"
    assert FormatearHora("18:30") == "6:30 pm"
    assert FormatearHora(1110) == "6:30 pm"


def test_formatear_rango_compacto():
    assert FormatearRango("18:30", "19:10") == "6:30–7:10 pm"
    assert FormatearRango("11:30", "13:00") == "11:30 am–1:00 pm"
    assert FormatearRango("00:00", "00:30") == "12:00–12:30 am"
