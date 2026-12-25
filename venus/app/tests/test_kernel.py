"""Rutas y compilador del Kernel de Prompts."""
import pytest

from ia.codigo.contratos import EntornoLocal
from ia.codigo.promptos import kernel


def _Local():
    return kernel.Compilar(
        "agent.local", Dinamicos={"entorno_local": EntornoLocal()})


def test_rutas_de_agente_existen_y_compilan():
    Local = _Local()
    Web = kernel.Compilar("agent.web")
    assert Local.route_id == "agent.local"
    assert Web.route_id == "agent.web"
    assert Local.tokens > 0 and Web.tokens > 0
    assert Local.output_contract == "venus.acciones.local.v1"


def test_la_ruta_local_incluye_limites_seguridad_reglas_y_contrato():
    Plan = _Local()
    Texto = Plan.Texto
    assert "[LÍMITES]" in Texto
    assert "[SEGURIDAD]" in Texto
    assert "[REGLAS DE TERMINAL]" in Texto
    assert "[CONTRATO LOCAL" in Texto
    assert "[AYUDA ENTRE AGENTES]" in Texto
    assert "[ENTORNO LOCAL]" in Texto
    assert Plan.tokens_system > 0 and Plan.tokens_user > 0


def test_la_ruta_web_no_anuncia_ayuda_de_asesores_no_configurados():
    Plan = kernel.Compilar("agent.web")
    assert "pedir_ayuda" not in Plan.Texto
    assert "Si hay asesores configurados" not in Plan.Texto


def test_slot_dinamico_requerido_falla_si_falta():
    with pytest.raises(kernel.ErrorRuta, match="entorno_local"):
        kernel.Compilar("agent.local")


def test_pieza_requerida_vacia_rompe_la_compilacion(monkeypatch):
    monkeypatch.setattr(kernel.catalogo, "LeerConOrigen",
                        lambda *A, **K: ("", "", False))
    with pytest.raises(kernel.ErrorRuta, match="requeridas"):
        kernel.Compilar("agent.web")


def test_ruta_inexistente_es_error():
    with pytest.raises(kernel.ErrorRuta, match="No existe"):
        kernel.Compilar("agent.no.existe")


def test_el_hash_del_plan_cambia_con_el_slot_y_el_prefijo_no():
    A = _Local()
    B = kernel.Compilar(
        "agent.local", Dinamicos={"entorno_local": "OTRO ENTORNO"})
    assert A.plan_hash != B.plan_hash
    assert A.prefix_hash == B.prefix_hash


def test_el_plan_expone_mensajes_por_rol():
    Plan = _Local()
    Mensajes = Plan.mensajes
    assert Mensajes[0]["role"] == "system"
    assert Mensajes[-1]["role"] == "user"
    assert "ENTORNO" in Mensajes[-1]["content"].upper()


def test_todas_las_rutas_compilan_con_slots_y_variables():
    import re
    for RutaId, Datos in kernel.Rutas().items():
        Dinamicos = {str(D.get("slot")): "DINAMICO"
                     for D in (Datos.get("dynamic") or [])}
        Plan = kernel.Compilar(RutaId, Dinamicos=Dinamicos)
        assert Plan.tokens > 0
        Marcas = sorted(set(re.findall(r"<<[A-Z0-9_]+>>", Plan.Texto)))
        if Marcas:
            Plan = kernel.Compilar(
                RutaId, Dinamicos=Dinamicos,
                Variables={M[2:-2]: "VALOR" for M in Marcas})
        assert "<<" not in Plan.Texto
