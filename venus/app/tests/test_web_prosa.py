"""Web: la prosa es la respuesta; solo un anuncio de acción pide reparación."""
from types import SimpleNamespace

import ia.codigo.agente_venus as AV


class NodoFalso:
    EsWeb = True
    Prompts = []
    Motor = None
    Proveedor = None

    def __init__(self, Respuesta):
        self.Respuesta = Respuesta
        self.Llamadas = 0
        self.Mensajes = []

    def Completar(self, Mensajes, **K):
        self.Llamadas += 1
        self.Mensajes.extend(Mensajes)
        return self.Respuesta


def _Agente(monkeypatch, Nodo):
    Proveedor = SimpleNamespace(
        Rol="P", Tipo="web", Id=1, Lista=lambda: True,
        SitioWeb="https://chatgpt.com", BaseUrl="", Nivel="apiGratis")
    monkeypatch.setattr(AV, "CargarTodas", lambda **K: [Proveedor])
    monkeypatch.setattr(AV, "NodoIA", lambda _P: Nodo)
    return AV.AgenteVenus(Terminal=True)


def test_prosa_web_se_acepta_sin_reparacion(monkeypatch):
    Nodo = NodoFalso("En tu escritorio hay dos archivos.")
    Agente = _Agente(monkeypatch, Nodo)
    assert Agente._Bucle("¿qué hay en mi escritorio?") == (
        "En tu escritorio hay dos archivos.")
    assert Nodo.Llamadas == 1


def test_anuncio_web_pide_una_reparacion(monkeypatch):
    Nodo = NodoFalso("Voy a ejecutar el comando ahora.")
    Original = Nodo.Completar

    def Completar(Mensajes, **K):
        Texto = Original(Mensajes, **K)
        if Nodo.Llamadas == 1:
            return Texto
        return '{"accion":"responder","texto":"listo"}'

    Nodo.Completar = Completar
    Agente = _Agente(monkeypatch, Nodo)
    assert Agente._Bucle("lista mi escritorio") == "listo"
    assert Nodo.Llamadas == 2
    assert "REPARACIÓN" in Nodo.Mensajes[-1]["content"]


def test_json_web_sigue_funcionando(monkeypatch):
    Nodo = NodoFalso('{"accion":"responder","texto":"ok"}')
    Agente = _Agente(monkeypatch, Nodo)
    assert Agente._Bucle("hola") == "ok"
    assert Nodo.Llamadas == 1


def test_marcador_terminal_web_es_accion(monkeypatch):
    Nodo = NodoFalso("(-Venus)\n```bash\npwd\n```\n(Venus-)")

    def Completar(Mensajes, **K):
        Nodo.Llamadas += 1
        Nodo.Mensajes.extend(Mensajes)
        if Nodo.Llamadas == 1:
            return "(-Venus)\n```bash\npwd\n```\n(Venus-)"
        return '{"accion":"responder","texto":"/home/emmanuel"}'

    Nodo.Completar = Completar
    Agente = _Agente(monkeypatch, Nodo)
    Ejecutados = []
    monkeypatch.setattr(
        AV.control, "EjecutarAccion",
        lambda Accion, Padre=None, **K: (
            Ejecutados.append(Accion["comando"]) or "/home/emmanuel"))
    assert Agente._Bucle("dónde estoy") == "/home/emmanuel"
    assert Ejecutados == ["pwd"]
    assert Nodo.Llamadas == 2
