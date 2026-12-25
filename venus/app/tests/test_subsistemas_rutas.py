"""Rutas oficiales de subsistemas."""
import datetime
from types import SimpleNamespace

from ia.codigo.promptos import kernel
from venus import planificacion as P
from venus.calendario_contexto import ReglasCalendario
from venus.ui import notas_profesor as NP


def test_reglas_de_calendario_salen_de_su_ruta():
    Texto = ReglasCalendario()
    assert Texto == kernel.Compilar("calendario.reglas").Texto
    assert "ACCIONES_CALENDARIO" in Texto


def test_la_instruccion_del_planificador_no_deja_marcadores():
    S = P.SesionPlanificacion(
        "Emma", Fecha=datetime.date(2026, 12, 16), Eventos=[],
        Reloj=lambda: datetime.datetime(2026, 12, 16, 8, 0),
        LlamarIA=lambda *A, **K: "")
    Texto = S._Instruccion()
    assert "<<" not in Texto
    assert "Emma" in Texto
    assert "2026" in Texto


def test_el_revisor_de_cuadernos_usa_la_ruta_oficial():
    assert NP.PROMPT_POR_DEFECTO == NP.catalogo.LeerOficial(
        "subsistemas/cuadernos_revisor")
    assert "JSON" in NP.PROMPT_POR_DEFECTO


def test_el_agente_de_terminal_incluye_limites_y_seguridad(monkeypatch):
    import ia.codigo.agente_terminal as AT
    ProveedorP = SimpleNamespace(
        Rol="P", Tipo="api", Id=4, Lista=lambda: True,
        BaseUrl="", Nivel="apiGratis")
    class Nodo:
        EsWeb = False
        Prompts = []
        Proveedor = ProveedorP
    monkeypatch.setattr(AT, "CargarTodas", lambda **K: [ProveedorP])
    monkeypatch.setattr(AT, "NodoIA", lambda P: Nodo())
    Agente = AT.AgenteTerminal()
    assert Agente.PlanAgente.route_id == "agent.terminal"
    assert "[SEGURIDAD]" in Agente.Instrucciones
    assert "[LÍMITES]" in Agente.Instrucciones


def test_el_revisor_legado_se_migra_al_override(tmp_path, monkeypatch):
    import venus.ui.notas_profesor as NP
    monkeypatch.setattr(NP, "DirDatos", tmp_path)
    monkeypatch.setenv("VENUS_DIR_OVERRIDES", str(tmp_path / "overrides"))
    Legado = tmp_path / "cuadernos_revisor.txt"
    Legado.write_text("Regla heredada del revisor.", encoding="utf-8")
    Texto = NP.PromptRevision()
    assert Texto == "Regla heredada del revisor."
    Nuevo = tmp_path / "overrides" / "subsistemas" / "cuadernos_revisor.txt"
    assert Nuevo.is_file()
    assert not Legado.exists()
    assert (tmp_path / "cuadernos_revisor.txt.migrado").is_file()
    assert NP.GuardarPromptRevision("", None)
    assert not Nuevo.exists()
    assert NP.PromptRevision() == NP.PROMPT_POR_DEFECTO
