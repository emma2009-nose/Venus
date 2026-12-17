"""Modo web + terminal: contrato de formato y comandos con caracteres."""
import types

from ia.codigo import agente_terminal as ag


def test_contrato_web_pide_marcador_y_json():
    assert "SOLO JSON" in ag.CONTRATO_WEB
    assert "bloque de código" in ag.CONTRATO_WEB
    assert "NUNCA pongas un comando dentro de JSON" in ag.CONTRATO_WEB
    assert "accion" in ag.CONTRATO_WEB


def test_comando_con_marcador():
    Texto = "Claro: (-Venus)ls -la ~/Escritorio(Venus-)"
    assert ag.ComandoDeTexto(Texto) == "ls -la ~/Escritorio"


def test_comando_con_marcador_y_bloque_conserva_caracteres():
    Tic = chr(96) * 3
    Comando = (
        'cd /home/emmanuel/Escritorio/proyecto && python3 -c "import pathlib; '
        'pathlib.Path(\'minisearch/__init__.py\').write_text('
        '\'__version__ = \\"1.0.0\\"\\n\')" && cat > app.py <<\'EOF\'\n'
        'from __future__ import annotations\n'
        'EOF')
    Texto = "(-Venus)\n" + Tic + "bash\n" + Comando + "\n" + Tic + "\n(Venus-)"
    assert ag.ComandoDeTexto(Texto) == Comando


def test_comando_con_cabecera_de_bloque_de_la_web():
    Tic = chr(96) * 3
    Texto = ("(-Venus)\n\nbash\nCopy\nDownload\n" + Tic
             + "bash\ncd /tmp && echo '__init__'\n" + Tic + "\n(Venus-)")
    assert ag.ComandoDeTexto(Texto) == "cd /tmp && echo '__init__'"


def test_json_de_accion_roto_no_se_ejecuta_como_fragmento():
    Texto = ('{"accion":"terminal","comando":"python3 -c "print(1)" '
             '&& touch __init__.py"}')
    assert ag.ComandoDeTexto(Texto) == ""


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


def test_accion_de_respaldo_sirve_para_web_y_local():
    Inst = ag.AgenteTerminal.__new__(ag.AgenteTerminal)
    Inst.AlProgreso = None
    for EsWeb in (True, False):
        Inst.Nodo = types.SimpleNamespace(EsWeb=EsWeb)
        Accion = Inst._AccionDeRespaldo("Ejecuta (-Venus)pwd(Venus-)")
        assert Accion == {"accion": "terminal", "comando": "pwd"}


def test_accion_de_respaldo_rechaza_json_roto():
    Inst = ag.AgenteTerminal.__new__(ag.AgenteTerminal)
    Inst.AlProgreso = None
    Inst.Nodo = types.SimpleNamespace(EsWeb=False)
    Texto = '{"accion":"terminal","comando":"echo "hola""}'
    assert Inst._AccionDeRespaldo(Texto) is None
