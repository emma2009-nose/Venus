"""Reglas de revisión del modo Cuaderno: archivo editable del usuario."""
from venus.ui import notas_profesor as np


def test_sin_archivo_usa_las_de_fabrica(tmp_path):
    Ruta = tmp_path / "cuadernos_revisor.txt"
    assert np.PromptRevision(Ruta) == np.PROMPT_POR_DEFECTO


def test_archivo_vacio_usa_las_de_fabrica(tmp_path):
    Ruta = tmp_path / "cuadernos_revisor.txt"
    Ruta.write_text("   \n\n", encoding="utf-8")
    assert np.PromptRevision(Ruta) == np.PROMPT_POR_DEFECTO


def test_reglas_propias_se_leen(tmp_path):
    Ruta = tmp_path / "cuadernos_revisor.txt"
    assert np.GuardarPromptRevision("Solo ortografía y datos falsos.", Ruta)
    assert np.PromptRevision(Ruta) == "Solo ortografía y datos falsos."


def test_guardar_vacio_restaura_fabrica(tmp_path):
    Ruta = tmp_path / "cuadernos_revisor.txt"
    np.GuardarPromptRevision("algo", Ruta)
    assert np.GuardarPromptRevision("", Ruta)
    assert not Ruta.exists()
    assert np.PromptRevision(Ruta) == np.PROMPT_POR_DEFECTO
