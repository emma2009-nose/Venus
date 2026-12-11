"""Modo web + terminal: contrato JSON y respaldo en prosa."""
import types

from ia.codigo import agente_terminal as ag


def test_contrato_web_pide_json():
    assert "SOLO JSON" in ag.CONTRATO_WEB
    assert "accion" in ag.CONTRATO_WEB


def test_comando_con_marcador():
    Texto = "Claro: (-Venus)ls -la ~/Escritorio(Venus-)"
    assert ag.ComandoDeTexto(Texto) == "ls -la ~/Escritorio"


def test_comando_en_bloque_de_codigo():
    Tic = chr(96) * 3
    Texto = "Ejecuta esto:\n" + Tic + "bash\nls ~/Descargas\n" + Tic
    assert ag.ComandoDeTexto(Texto) == "ls ~/Descargas"


def test_comando_con_dolar():
    assert ag.ComandoDeTexto("$ ls -la\n") == "ls -la"


def test_comando_desde_json_parcial():
    Texto = 'La acción es {"accion":"terminal","comando":"pwd"} en prosa'
    assert ag.ComandoDeTexto(Texto) == "pwd"


def test_prosa_sin_comando_devuelve_vacio():
    assert ag.ComandoDeTexto("No puedo ejecutar comandos.") == ""


def test_accion_de_respaldo_solo_para_web():
    Inst = ag.AgenteTerminal.__new__(ag.AgenteTerminal)
    Inst.AlProgreso = None
    Inst.Nodo = types.SimpleNamespace(EsWeb=True)
    Accion = Inst._AccionDeRespaldo("Ejecuta (-Venus)pwd(Venus-)")
    assert Accion == {"accion": "terminal", "comando": "pwd"}
    Inst.Nodo = types.SimpleNamespace(EsWeb=False)
    assert Inst._AccionDeRespaldo("Ejecuta (-Venus)pwd(Venus-)") is None
