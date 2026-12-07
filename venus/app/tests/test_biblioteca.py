"""Tests de la biblioteca de prompts (``ia/codigo/biblioteca.py``).

Este fichero existe por un fallo concreto: cuando ``ia/prompts/`` no estaba
en su sitio, ``Capa()`` devolvía cadena vacía y el pipeline seguía
funcionando con los prompts sueltos de cada IA, así que la rotura no se veía
por ningún lado. Ahora, si el catálogo desaparece, esto falla.
"""
from ia.codigo import biblioteca, terminal_guia


def test_existen_las_carpetas_del_catalogo():
    assert biblioteca.Existe("normal", "reglas_base.txt")
    assert biblioteca.Existe("normal", "P.corta.txt")
    assert biblioteca.Existe("Venus", "P", "P", "P.txt")
    assert biblioteca.Existe("Venus", "P", "P", "venus.txt")
    assert biblioteca.Existe("Venus", "P", "rol", "agente.txt")
    assert biblioteca.Existe("profesor", "P", "rol", "generar",
                             "universal", "universal.completa.txt")
    assert biblioteca.Existe("harness", "reglas_web.txt")
    assert biblioteca.Existe("terminal", "bash.txt")


def test_la_capa_compuesta_no_esta_vacia():
    Texto = biblioteca.Capa("P", "venus")
    assert "REGLAS BASE" in Texto
    assert len(Texto) > 1000


def test_cada_rol_tiene_sus_dos_variantes():
    for Rol in ("P", "R1", "R2", "C"):
        assert biblioteca.PromptRol(Rol, "completa")
        assert biblioteca.PromptRol(Rol, "corta")


def test_cada_modo_tiene_prompt():
    for Modo in ("normal", "profesor", "generacion", "venus"):
        assert biblioteca.PromptModo(Modo)


def test_los_manuales_y_auditores_resuelven():
    for Familia in ("universal", "red", "blue"):
        assert biblioteca.Manual(Familia, "completa")
        assert biblioteca.Manual(Familia, "corta")
    assert biblioteca.Auditor("red", "completa")
    assert biblioteca.Auditor("blue", "corta")
    assert not biblioteca.Auditor("universal")


def test_el_selector_de_familia_existe():
    assert biblioteca.SelectorManual("corta")


def test_el_agente_recibe_su_manual_solo_en_variante_completa():
    Completa = biblioteca.SistemaAgente("completa")
    Corta = biblioteca.SistemaAgente("corta")
    assert "CONTRATO DE ACCIONES" in Completa
    assert "HABILIDADES" in Completa
    assert "HABILIDADES" not in Corta
    assert len(Completa) > len(Corta)


def test_el_modo_web_tiene_reglas_propias():
    Completa = biblioteca.ReglasWeb("completa")
    Corta = biblioteca.ReglasWeb("corta")
    assert "MODO WEB" in Completa
    assert "MODO WEB" in Corta
    assert len(Completa) > len(Corta)
    assert biblioteca.CierreWeb()


def test_el_agente_de_terminal_tiene_contrato_y_permisos():
    assert "accion" in biblioteca.PromptAgenteTerminal()
    for Permiso in ("lectura", "escritura", "completo"):
        assert biblioteca.PromptPermisoTerminal(Permiso)
    assert not biblioteca.PromptPermisoTerminal("inventado")


def test_la_version_existe():
    assert biblioteca.Version() != "1"


def test_los_activables_estan_en_la_raiz():
    from ia.codigo import prompt_especial, prompt_ingles
    assert prompt_especial.TextoRazonamiento2()
    assert prompt_especial.ExisteEspecial("resumir")
    assert prompt_especial.ExisteEspecial("explicar")
    assert "[NIVEL ACTIVO: 1]" in prompt_ingles.TextoIngles(1)


def test_la_guia_de_terminal_resuelve():
    assert terminal_guia.TextoGuia()
    assert terminal_guia.BloqueGuia().startswith("\n\n[SISTEMA OPERATIVO:")
