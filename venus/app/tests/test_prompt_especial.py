"""Prompts de botón: activables y manuales del catálogo.

Regresión: el menú de Profesor ("crear clase" / "iniciar clase") avisaba
"Falta el prompt ... en ia/prompts/" porque buscaba archivos sueltos; esos
prompts ya son manuales del catálogo (familias clase y tutoria).
"""
from ia.codigo import prompt_especial


def test_crear_clase_es_un_manual_del_catalogo():
    assert prompt_especial.ExisteEspecial("crear_clase")
    Texto = prompt_especial.TextoEspecial("crear_clase", "Tkinter básico")
    assert "CLASE PERSONALIZADA" in Texto
    assert "Tkinter básico" in Texto
    assert "[ENTRADA DEL USUARIO]" in Texto


def test_iniciar_clase_resuelve_tutoria():
    assert prompt_especial.ExisteEspecial("iniciar_clase")
    Texto = prompt_especial.TextoEspecial("iniciar_clase", "módulo 1")
    assert "tutor personalizado" in Texto
    assert "módulo 1" in Texto


def test_activables_siguen_funcionando():
    for Nombre in ("resumir", "explicar", "random", "explicar2"):
        assert prompt_especial.ExisteEspecial(Nombre), Nombre
    assert "texto largo" in prompt_especial.TextoEspecial("resumir", "texto largo")


def test_manual_sin_mensaje_previo_no_deja_entrada_vacia():
    for Nombre in ("crear_clase", "iniciar_clase"):
        Texto = prompt_especial.TextoEspecial(Nombre, "")
        assert Texto.strip()
        assert "[ENTRADA DEL USUARIO]" not in Texto


def test_resumir2_es_el_resumen_detallado():
    assert prompt_especial.ExisteEspecial("resumir2")
    Texto = prompt_especial.TextoEspecial("resumir2", "texto de prueba")
    assert "texto de prueba" in Texto
    assert "{input_usuario}" not in Texto


def test_prompt_desconocido_no_existe():
    assert not prompt_especial.ExisteEspecial("no_existe")
    assert prompt_especial.TextoEspecial("no_existe", "x") == "x"

def test_resumir2_usa_variante_corta():
    Larga = prompt_especial.TextoEspecial("resumir2", "tema de prueba")
    Corta = prompt_especial.TextoEspecial("resumir2", "tema de prueba",
                                          Variante="corta")
    assert "tema de prueba" in Corta
    assert Corta != Larga


def test_variante_completa_cae_al_prompt_base():
    assert (prompt_especial.TextoEspecial("resumir2", "tema", Variante="completa")
            == prompt_especial.TextoEspecial("resumir2", "tema"))
