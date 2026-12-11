"""Contrato local corto, nudge de terminal y detección real de local."""
from types import SimpleNamespace

import ia.codigo.agente_venus as AV
from ia.codigo import limites


class NodoSecuencia:
    EsWeb = False
    Prompts = []
    Motor = None
    Proveedor = None

    def __init__(self, Respuestas):
        self.Respuestas = list(Respuestas)
        self.Mensajes = []

    def Completar(self, Mensajes, **K):
        self.Mensajes.extend(Mensajes)
        return self.Respuestas.pop(0)


def _Proveedor():
    return SimpleNamespace(
        Rol="P", Tipo="api", Id=1, Lista=lambda: True, SitioWeb="",
        BaseUrl="https://api.deepseek.com/v1", Modelo="deepseek-flash",
        Nivel="auto")


def _Agente(monkeypatch, Respuestas):
    P = _Proveedor()
    Nodos = []

    def NodoIA(Proveedor):
        N = NodoSecuencia(Respuestas)
        Nodos.append(N)
        return N

    monkeypatch.setattr(AV, "CargarTodas", lambda **K: [P])
    monkeypatch.setattr(AV, "NodoIA", NodoIA)
    monkeypatch.setattr(AV.control, "EjecutarAccion",
                        lambda *A, **K: "salida real")
    return AV.AgenteVenus(Terminal=True), Nodos


def test_prompt_local_corto(monkeypatch):
    Agente, _ = _Agente(monkeypatch, ['{"accion":"responder","texto":"ok"}'])
    Texto = Agente.InstruccionesPrompt
    assert "[ENTORNO LOCAL]" in Texto
    assert "[REGLAS DE TERMINAL]" in Texto
    assert "REGLAS DE P" not in Texto
    assert "VENUS — ROL PRINCIPAL" not in Texto


def test_nudge_si_responde_sin_terminal(monkeypatch):
    Agente, Nodos = _Agente(monkeypatch, [
        '{"accion":"responder","texto":"no puedo verlo"}',
        '{"accion":"terminal","comando":"ls /home/emmanuel/Escritorio"}',
        '{"accion":"responder","texto":"ok"}',
    ])
    assert Agente._Bucle("q hay en mi escritorio") == "ok"
    assert len(Nodos[0].Mensajes) == 3
    assert "reclamando" not in Agente.InstruccionesPrompt


def test_local_por_url_no_por_etiqueta():
    Groq = SimpleNamespace(BaseUrl="https://api.groq.com/openai/v1",
                           Tipo="local", Nivel="auto")
    Ollama = SimpleNamespace(BaseUrl="http://localhost:11434/v1",
                             Tipo="api", Nivel="auto")
    assert limites.nivelDeProveedor(Groq) == "apiGratis"
    assert limites.nivelDeProveedor(Ollama) in ("local8", "local16")


def test_limita_verificaciones_despues_de_operacion(monkeypatch):
    Agente, Nodos = _Agente(monkeypatch, [
        '{"accion":"terminal","comando":"cp -r ia Descargas/prueba1"}',
        '{"accion":"terminal","comando":"ls Descargas/prueba1"}',
        '{"accion":"terminal","comando":"ls Descargas/prueba1"}',
        '{"accion":"terminal","comando":"ls Descargas/prueba1"}',
        '{"accion":"responder","texto":"copiada"}',
    ])
    Ejecutados = []
    monkeypatch.setattr(AV.control, "EjecutarAccion",
                        lambda E, C, Autorizado=False: (
                            Ejecutados.append(E.get("comando", ""))
                            or "ok"))
    assert Agente._Bucle("copia ia a Descargas como prueba1") == "copiada"
    # cp + 2 verificaciones permitidas; la tercera se corta.
    assert len(Ejecutados) == 3


def test_nudge_cuando_prosa_niega_acceso(monkeypatch):
    Agente, Nodos = _Agente(monkeypatch, [
        "No tengo acceso a tu equipo ni a tu sistema de archivos.",
        '{"accion":"terminal","comando":"ls /home/emmanuel/Escritorio"}',
        '{"accion":"responder","texto":"hay 7 archivos"}',
    ])
    assert Agente._Bucle("q hay en mi escritorio") == "hay 7 archivos"
    assert "reclamando" not in Agente.InstruccionesPrompt
    assert len(Nodos[0].Mensajes) == 3


def test_rechaza_no_acceso_despues_de_terminal(monkeypatch):
    Agente, Nodos = _Agente(monkeypatch, [
        '{"accion":"terminal","comando":"ls /home/emmanuel/Escritorio"}',
        '{"accion":"responder","texto":"No tengo acceso a tu equipo"}',
        '{"accion":"responder","texto":"hay 7 archivos"}',
    ])
    assert Agente._Bucle("q hay en mi escritorio") == "hay 7 archivos"
    assert Agente._CierrePedido is True
