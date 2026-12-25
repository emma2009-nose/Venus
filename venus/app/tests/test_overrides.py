"""Overrides declarados de fragmentos oficiales."""
from ia.codigo.contratos import EntornoLocal
from ia.codigo.promptos import catalogo, kernel


def test_guardar_override_se_usa_y_kernel_lo_marca(tmp_path, monkeypatch):
    monkeypatch.setenv("VENUS_DIR_OVERRIDES", str(tmp_path / "overrides"))
    Ruta = catalogo.GuardarOverride("agentes/seguridad", "SEGURIDAD OVERRIDE")
    assert Ruta.is_file()
    Texto, Origen, EsOverride = catalogo.LeerConOrigen("agentes/seguridad")
    assert Texto == "SEGURIDAD OVERRIDE"
    assert Origen.startswith("overrides/")
    assert EsOverride is True
    assert "agentes/seguridad.txt" in catalogo.ListarOverrides()

    Plan = kernel.Compilar(
        "agent.local", Dinamicos={"entorno_local": EntornoLocal()})
    Componente = next(
        C for C in Plan.componentes if C.ref == "agentes/seguridad")
    assert Componente.override is True
    assert "SEGURIDAD OVERRIDE" in Componente.texto
    assert Componente.origen.startswith("overrides/")
    assert any(C["ref"] == "agentes/seguridad" and C["override"]
               for C in Plan.fuente()["componentes"])

    catalogo.BorrarOverride("agentes/seguridad")
    assert catalogo.Leer("agentes/seguridad") != "SEGURIDAD OVERRIDE"
    assert catalogo.ListarOverrides() == []


def test_override_por_variante_tiene_prioridad_sobre_el_plano(tmp_path,
                                                              monkeypatch):
    monkeypatch.setenv("VENUS_DIR_OVERRIDES", str(tmp_path / "overrides"))
    catalogo.GuardarOverride("normal/P", "OVERRIDE PLANO")
    catalogo.GuardarOverride("normal/P", "OVERRIDE CORTO", "corta")
    assert catalogo.Leer("normal/P", "completa") == "OVERRIDE PLANO"
    assert catalogo.Leer("normal/P", "corta") == "OVERRIDE CORTO"
