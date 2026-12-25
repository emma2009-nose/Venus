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
    assert biblioteca.Existe("normal", "P.txt")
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


def test_reconoce_prompt_de_rol_de_cualquier_modo():
    """normal/P es de fábrica aunque el rol no sea el de profesor."""
    assert biblioteca.EsPromptBiblioteca(
        biblioteca.Leer("normal", "P.txt"), "P")
    assert biblioteca.EsPromptBiblioteca(
        biblioteca.Leer("normal", "P.corta.txt"), "P")
    assert not biblioteca.EsPromptBiblioteca(
        "VENUS — PROMPT PERSONALIZADO\nno es de fábrica", "P")


def test_la_variante_completa_de_normal_conserva_buscarinfo():
    from ia.codigo.promptos import compositor
    Capas = compositor.Capas(
        "P", "normal", Variante="completa",
        Herramientas=("buscarInfo",))
    assert any(c["id"] == "herramienta:buscarInfo" for c in Capas)


def test_no_quedan_archivos_de_prompt_identicos():
    import hashlib
    Vistos = {}
    for Ruta in biblioteca.Ruta.rglob("*.txt"):
        Huella = hashlib.sha256(Ruta.read_bytes()).hexdigest()
        Vistos.setdefault(Huella, []).append(
            Ruta.relative_to(biblioteca.Ruta).as_posix())
    Duplicados = [G for G in Vistos.values() if len(G) > 1]
    assert Duplicados == []


def test_las_variantes_cortas_no_son_mas_caras_que_las_completas():
    from ia.codigo import limites
    for Familia in ("universal", "red", "blue"):
        Corta = limites.contarTokens(biblioteca.Manual(Familia, "corta"))
        Completa = limites.contarTokens(biblioteca.Manual(Familia, "completa"))
        assert Corta <= Completa, (Familia, Corta, Completa)
    for Base in ("profesor/P/rol/generar/nucleo/nucleo",
                 "normal/buscarInfo"):
        Corta = limites.contarTokens(biblioteca.catalogo.Leer(Base, "corta"))
        Completa = limites.contarTokens(biblioteca.catalogo.Leer(Base, "completa"))
        assert Corta <= Completa, (Base, Corta, Completa)


def test_las_herramientas_se_resuelven_por_el_catalogo():
    assert biblioteca.PromptHerramienta("terminal")
    assert biblioteca.PromptHerramienta("EscribirCodigo")
    assert biblioteca.PromptHerramienta("terminal") == biblioteca.PromptHerramienta(
        "terminal", "completa")


def test_los_niveles_de_ingles_se_distinguen_y_el_4_conserva_espanol():
    from ia.codigo import prompt_ingles
    N1 = prompt_ingles.TextoIngles(1)
    N2 = prompt_ingles.TextoIngles(2)
    N3 = prompt_ingles.TextoIngles(3)
    N4 = prompt_ingles.TextoIngles(4)
    assert "~15 % inglés" in N1
    assert "~40 % inglés" in N2
    assert "~50 % inglés" in N3
    assert "~70 % inglés" in N4
    assert "siempre sueltas" in N2.lower()
    assert "nunca uses dos o más palabras seguidas en inglés" in N2.lower()
    assert "algunas frases cortas" in N3.lower()
    assert "alrededor de ~50 % inglés" in N3.lower()
    assert "tampoco es el nivel 4" in N3.lower()
    assert "no es inglés completo" in N4.lower()
    assert "el español no puede desaparecer" in N4.lower()
    assert "no debe ocupar la mitad" in N4.lower()
    assert "al menos ~30 %" in N4
