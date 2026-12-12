"""Capacidad de visión por proveedor, reutilizada por web y API/local."""
from types import SimpleNamespace

from ia.codigo import proveedores
from ia.codigo.ai import NodoIA


def _Proveedor(Vision="auto", Tipo="api"):
    return proveedores._ProveedorDesdeDict(4, {
        "tipo": Tipo, "base_url": "http://localhost:11434/v1",
        "api_key": "x", "modelo": "m", "vision": Vision,
    })


def test_proveedor_guarda_vision():
    assert _Proveedor("no").Vision == "no"
    assert _Proveedor("si").Vision == "si"
    assert _Proveedor("basura").Vision == "auto"


def test_api_local_respeta_vision_no():
    N = NodoIA(_Proveedor("no"))
    assert N.AdmiteImagenes is False


def test_api_local_auto_admite_hasta_fallar():
    N = NodoIA(_Proveedor("auto"))
    assert N.AdmiteImagenes is True


def test_agente_no_pide_vision_si_el_modelo_no_ve(monkeypatch):
    import ia.codigo.agente_venus as AV

    P = _Proveedor("no")
    N = SimpleNamespace(
        EsWeb=False, Prompts=[], Motor=None,
        Proveedor=P, AdmiteImagenes=False,
        Completar=lambda *A, **K: '{"accion":"responder","texto":"ok"}',
    )
    monkeypatch.setattr(AV, "CargarTodas", lambda **K: [P])
    monkeypatch.setattr(AV, "NodoIA", lambda P: N)
    Llamadas = []
    monkeypatch.setattr(AV.control, "AutorizarCaptura",
                        lambda *A, **K: Llamadas.append(True) or True)
    Agente = AV.AgenteVenus(Terminal=True)
    assert Agente.AdmiteImagenes is False
    assert Agente._PedirVision() is False
    assert not Llamadas
