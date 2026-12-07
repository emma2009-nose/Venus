"""Regresiones del modo Profesor tras la auditoría."""
from pathlib import Path

import ia.codigo.flujo as F
from ia.codigo import biblioteca
from ia.codigo.promptos import compositor


def test_modo_comun_sin_docente_en_revisores():
    for Rol in ("C", "R1", "R2"):
        Sistema = compositor.Sistema(Rol, "profesor", Variante="corta")
        assert "Enseñas" not in Sistema
        assert "CAPA DOCENTE" not in Sistema
    P = compositor.Sistema("P", "profesor", Variante="corta")
    assert "CAPA DOCENTE" in P


def test_manuales_clase_y_tutoria_conectados():
    assert "clase" in biblioteca.Familias
    assert "tutoria" in biblioteca.Familias
    assert "diseñador experto de aprendizaje" in biblioteca.Manual("clase")
    assert "tutor personalizado" in biblioteca.Manual("tutoria")


def test_familia_profesor_por_intencion():
    O = F.Orquestador("profesor")
    assert O._ElegirFamilia("hazme una clase de python") == "clase"
    assert O._ElegirFamilia("enséñame python") == "tutoria"
    assert O._ElegirFamilia("explícame los bucles") == "universal"


def test_fallback_profesor_no_pide_a_c_redactar():
    O = F.Orquestador("profesor")
    O._Avisar = lambda M: None
    O._Cuerpo = lambda *A, **K: {"prefijo": [], "piezas": []}
    Llamadas = []

    def Llamar(Rol, Paso, Cuerpo):
        Llamadas.append((Rol, Paso))
        return "" if Paso == "PROFE_BASE" else "x"

    O._Llamar = Llamar
    Salida = O._ModoProfesor("hola", [])
    assert "P no pudo preparar la clase" in Salida
    assert not any(Rol == "C" for Rol, _ in Llamadas)


def test_profesor_usa_version_filtrada_y_no_veredicto():
    O = F.Orquestador("profesor")
    O._Avisar = lambda M: None
    Cuerpos = {}

    def Cuerpo(Rol, Paso, Texto, Contexto, Piezas=None, Idioma=None):
        Cuerpos[(Rol, Paso)] = list(Piezas or [])
        return {"prefijo": [], "piezas": Piezas or []}

    O._Cuerpo = Cuerpo
    O._Llamar = lambda Rol, Paso, Cuerpo: {
        "PROFE_BASE": "base", "PROFE_REVISION": "rev",
        "PROFE_REVISAR": "filtro", "PROFE_ENTREGAR": "final",
    }.get(Paso, "")
    O._Paralelo = lambda *A, **K: {"R1": "r1", "R2": "r2"}
    assert O._ModoProfesor("hola", []) == "final"
    Etiquetas = [E for E, _ in Cuerpos[("P", "PROFE_ENTREGAR")]]
    assert "VERSION_FILTRADA" in Etiquetas
    assert "EXPLICACION_REVISADA" not in Etiquetas


def test_profesor_final_vacio_devuelve_clase_no_veredicto():
    O = F.Orquestador("profesor")
    O._Avisar = lambda M: None
    O._Cuerpo = lambda *A, **K: {"prefijo": [], "piezas": []}
    O._Llamar = lambda Rol, Paso, Cuerpo: {
        "PROFE_BASE": "la clase", "PROFE_REVISION": "rev",
        "PROFE_REVISAR": "informe interno", "PROFE_ENTREGAR": "",
    }.get(Paso, "")
    O._Paralelo = lambda *A, **K: {"R1": "r1", "R2": "r2"}
    assert O._ModoProfesor("hola", []) == "la clase"


def test_ensear_no_se_contradice_al_avanzar():
    Texto = Path("ia/prompts/profesor/P/rol/generar/user/ensear.txt").read_text(
        encoding="utf-8").lower()
    assert "avanza solo si lo confirmo" in Texto
    assert "no avances sin comprobar y sin mi confirmación" in Texto
    assert "pasa al siguiente módulo" not in Texto


def test_manual_clase_llega_al_sistema_de_p():
    O = F.Orquestador("profesor")
    O._Niveles = {"P": "apiGratis", "C": "apiGratis"}
    O._Reparto = {"P": "corta", "C": "corta"}
    O.Familia = "clase"
    P = O._SistemaExtra("P", Paso="PROFE_BASE") or ""
    C = O._SistemaExtra("C", Paso="PROFE_REVISION") or ""
    assert "aprendizaje personalizado" in P
    assert "aprendizaje personalizado" not in C
