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


def test_conserva_bloque_de_acciones_del_calendario():
    Bloque = (
        '[ACCIONES_CALENDARIO]\\n'
        '{"acciones":[{"accion":"crear","fecha":"2026-12-17",'
        '"inicio":"18:00","fin":"19:00","titulo":"Cita","alarma":false}]}\\n'
        '[/ACCIONES_CALENDARIO]'
    )
    Texto = "Voy a prepararlo. " + Bloque
    Quitado = text.QuitarAccionesJSON(Texto)
    assert "[ACCIONES_CALENDARIO]" in Quitado
    assert '"accion":"crear"' in Quitado
    assert "[/ACCIONES_CALENDARIO]" in Quitado


def test_quita_accion_normal_fuera_del_calendario():
    Texto = (
        'Voy a abrir la carpeta. {"accion":"terminal","comando":"ls"}\\n'
        '[ACCIONES_CALENDARIO]\\n'
        '{"acciones":[{"accion":"borrar","id":"e1"}]}\\n'
        '[/ACCIONES_CALENDARIO]'
    )
    Quitado = text.QuitarAccionesJSON(Texto)
    assert '"comando":"ls"' not in Quitado
    assert '"accion":"borrar"' in Quitado


def test_protege_bloque_de_calendario_en_minusculas():
    Bloque = (
        '[acciones_calendario]\n'
        '{"acciones":[{"accion":"borrar","id":"e1"}]}\n'
        '[/acciones_calendario]'
    )
    Texto = "Voy a prepararlo. " + Bloque
    assert "[acciones_calendario]" in text.QuitarAccionesJSON(Texto)
