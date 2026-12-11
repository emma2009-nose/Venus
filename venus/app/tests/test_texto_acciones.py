"""Los JSON de acción del agente no deben llegar al chat."""
from venus import text


def test_quita_json_de_accion_al_final():
    Texto = ('Te muestro la carpeta. '
             '{"accion":"terminal","comando":"ls ~"}')
    assert text.QuitarAccionesJSON(Texto) == "Te muestro la carpeta."


def test_quita_json_anidado():
    Texto = ('Listo. {"accion":"actuar","acciones":[{"tipo":"click",'
             '"x":1}]}')
    assert text.QuitarAccionesJSON(Texto) == "Listo."


def test_solo_json_queda_vacio():
    Texto = '{"accion":"terminal","comando":"ls"}'
    assert text.QuitarAccionesJSON(Texto) == ""
    assert text.TieneAccionJSON(Texto)


def test_no_toca_llaves_que_no_son_acciones():
    Texto = "Config: {'clave': 1} y {otra cosa}"
    assert text.QuitarAccionesJSON(Texto) == Texto


def test_limpiar_etiquetas_quita_la_accion():
    Texto = "Método: prueba\nRespuesta útil. {\"accion\":\"responder\"}"
    assert "accion" not in text.LimpiarEtiquetas(Texto)
    assert "Respuesta útil." in text.LimpiarEtiquetas(Texto)
