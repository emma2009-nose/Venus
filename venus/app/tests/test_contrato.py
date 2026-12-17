"""El contrato de acciones: JSON preferente, prosa válida, marcadores simples."""
from ia.codigo import contrato as C


def test_json_exacto():
    Datos, Origen = C.Resolver('{"accion":"responder","texto":"hola"}')
    assert Origen == "json"
    assert Datos == {"accion": "responder", "texto": "hola"}


def test_json_en_bloque_de_codigo():
    Texto = 'Pensando…\n```json\n{"accion":"terminal","comando":"ls"}\n```'
    assert C.ExtraerJson(Texto)["comando"] == "ls"


def test_json_incrustado_en_prosa():
    Texto = 'Voy a usar esto: {"accion":"responder","texto":"ok"} y listo.'
    assert C.ExtraerJson(Texto)["texto"] == "ok"


def test_json_con_coma_final():
    assert C.ExtraerJson('{"accion":"responder","texto":"hola",}') is not None


def test_json_con_comillas_simples():
    assert C.ExtraerJson("{'accion':'responder','texto':'hola'}") is not None


def test_json_con_salto_crudo():
    Texto = '{"accion":"terminal","comando":"mv a\nb"}'
    assert C.ExtraerJson(Texto)["comando"] == "mv a\nb"


def test_json_sin_accion_no_vale():
    assert C.ExtraerJson('{"texto":"hola"}') is None


def test_marcador_terminal():
    Datos, Origen = C.Resolver("TERMINAL: ls -la ~/Descargas")
    assert Origen == "marcador"
    assert Datos == {"accion": "terminal", "comando": "ls -la ~/Descargas"}


def test_marcador_foto():
    assert C.AccionDeTexto("FOTO: pedir") == {"accion": "pedir_vision"}


def test_marcador_no_se_ejecuta_dentro_de_prosa():
    Texto = "Para listar usa:\nTERMINAL: rm -rf /"
    assert C.AccionDeTexto(Texto) is None


def test_varios_comandos_no_se_ejecutan():
    assert C.AccionDeTexto("TERMINAL: ls\nTERMINAL: rm -rf /") is None


def test_prosa_normal_es_respuesta():
    Datos, Origen = C.Resolver("En tu escritorio hay dos archivos.")
    assert Datos is None
    assert Origen == "prosa"
    assert C.PareceAccion("En tu escritorio hay dos archivos.") is False


def test_anuncio_parece_accion():
    assert C.PareceAccion("Voy a ejecutar el comando ahora.") is True
    assert C.PareceAccion("$ ls -la") is True
    assert C.PareceAccion("(-Venus)ls(Venus-)") is True


def test_pregunta_sobre_pantalla_no_parece_accion():
    """Preguntar por la pantalla no es anunciar una captura."""
    assert C.PareceAccion("En tu pantalla hay una ventana abierta.") is False


def test_marcador_a_texto_de_venus():
    assert C.MarcadorATexto("TERMINAL: pwd") == "(-Venus)pwd(Venus-)"
    assert C.MarcadorATexto("hola") == "hola"


def test_tiene_bloque_de_codigo():
    assert C.TieneBloqueCodigo("```bash\nls\n```")
    assert C.TieneBloqueCodigo("~~~bash\nls\n~~~")
    assert not C.TieneBloqueCodigo("ls -la")


def test_accion_tiene_terminal():
    assert C.AccionTieneTerminal({"accion": "terminal"})
    assert C.AccionTieneTerminal({
        "accion": "actuar",
        "acciones": [{"tipo": "click"}, {"tipo": "terminal"}]})
    assert not C.AccionTieneTerminal({"accion": "responder"})
    assert not C.AccionTieneTerminal({})


def test_marcador_web_sin_bloque():
    assert C.MarcadoresWebSinBloque("(-Venus)ls(Venus-)")
    assert C.MarcadoresWebSinBloque("(-Venus)\nls\n(Venus-)")
    assert C.MarcadoresWebSinBloque("TERMINAL: pwd")
    assert not C.MarcadoresWebSinBloque(
        "(-Venus)\n```bash\nls\n```\n(Venus-)")
    assert not C.MarcadoresWebSinBloque(
        "(-Venus)```bash\nls\n```(Venus-)")
    assert not C.MarcadoresWebSinBloque("hola")


def test_desenvolver_comando_ignora_cabecera_de_la_web():
    Texto = ("bash\nCopy\nDownload\n```bash\n"
             "cd /tmp && echo '__init__'\n```")
    assert C.DesenvolverComando(Texto) == "cd /tmp && echo '__init__'"


def test_comando_explicito_con_cabecera_de_bloque():
    Texto = ("(-Venus)\n\nbash\nCopy\nDownload\n```\n"
             "cd /tmp && echo '__init__'\n```\n\n(Venus-)")
    assert C.ComandoExplicito(Texto) == "cd /tmp && echo '__init__'"


def test_comando_explicito_envuelto_en_bloque():
    Texto = "```text\n(-Venus)ls -la(Venus-)\n```"
    assert C.ComandoExplicito(Texto) == "ls -la"
