"""Heurísticas del chat: enrutado a terminal y pie de la consola."""
import types

from venus.ui import chat as chat_mod
from venus.ui.chat import VentanaMemoriza


def test_pregunta_sobre_el_escritorio_va_a_terminal():
    assert VentanaMemoriza._PareceTareaDeTerminal("q hay en mi escritorio?")
    assert VentanaMemoriza._PareceTareaDeTerminal("muéstrame las descargas")
    assert VentanaMemoriza._PareceTareaDeTerminal("qué hay en ~/Documentos")


def test_chat_normal_no_va_a_terminal():
    assert not VentanaMemoriza._PareceTareaDeTerminal("¿qué es un bucle for?")
    assert not VentanaMemoriza._PareceTareaDeTerminal("escríbeme un poema")


def _VentanaVenus(historial=None, ultimo="", modo="venus", terminal=True):
    Inst = VentanaMemoriza.__new__(VentanaMemoriza)
    Inst.Modo = modo
    Inst.TerminalActiva = terminal
    Inst._UltimoAgente = ultimo
    Inst._HistorialIA = list(historial or [])
    return Inst


def test_continua_reanuda_agente_tras_ejecucion_web():
    Historial = [
        {"role": "user", "content": "arregla el proyecto"},
        {"role": "assistant",
         "content": "[VENUS EJECUTÓ]\n$ ls -la\nminisearch\n"},
    ]
    Inst = _VentanaVenus(Historial)
    assert Inst._ContinuaAgenteVenus("continua")
    assert Inst._ContinuaAgenteVenus("sigue")
    assert Inst._ContinuaAgenteVenus("hazlo")


def test_continua_reanuda_agente_con_resumen_en_memoria():
    Inst = _VentanaVenus([], ultimo="Objetivo: arregla el proyecto")
    assert Inst._ContinuaAgenteVenus("continua")


def test_continua_sin_contexto_no_fuerza_agente():
    Inst = _VentanaVenus([
        {"role": "user", "content": "hola"},
        {"role": "assistant", "content": "Hola, ¿en qué te ayudo?"},
    ])
    assert not Inst._ContinuaAgenteVenus("continua")


def test_seguimiento_no_es_continuacion_de_agente():
    Inst = _VentanaVenus([], ultimo="Objetivo: arregla el proyecto")
    assert not Inst._ContinuaAgenteVenus("¿qué hiciste?")


def test_continua_solo_en_venus_con_terminal():
    Historial = [{"role": "assistant",
                  "content": "[VENUS EJECUTÓ]\n$ pwd\n/home/emmanuel"}]
    assert not _VentanaVenus(Historial, modo="normal")._ContinuaAgenteVenus(
        "continua")
    assert not _VentanaVenus(Historial, terminal=False)._ContinuaAgenteVenus(
        "continua")


def test_boton_crear_clase_sin_mensaje_previo_envia_prompt():
    Inst = VentanaMemoriza.__new__(VentanaMemoriza)
    Inst._UltimoMensajeIA = lambda: ""
    Capturado = {}

    def Enviar(Texto=None, TextoIA=None, Visible=None, SoloP=False):
        Capturado.update(Texto=Texto, TextoIA=TextoIA, Visible=Visible,
                         SoloP=SoloP)

    Inst.Enviar = Enviar
    Inst._UsarBotonPrompt("crear_clase", Visible="Quiero crear una clase",
                          SinMensaje=True)
    assert Capturado["Texto"] == "Quiero crear una clase"
    assert "CLASE PERSONALIZADA" in Capturado["TextoIA"]
    assert "[MENSAJE DEL USUARIO]" in Capturado["TextoIA"]
    assert Capturado["SoloP"] is True


def test_pie_web_recomienda_pro(monkeypatch):
    P = types.SimpleNamespace(Rol="P", Tipo="web")
    monkeypatch.setattr(chat_mod, "CargarTodas", lambda: [P])
    assert VentanaMemoriza._PWeb()
    assert "Pro" in VentanaMemoriza.PIE_WEB


def test_pie_normal_sin_web(monkeypatch):
    P = types.SimpleNamespace(Rol="P", Tipo="api")
    monkeypatch.setattr(chat_mod, "CargarTodas", lambda: [P])
    assert not VentanaMemoriza._PWeb()
