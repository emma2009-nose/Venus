"""El manual adjunto debe viajar como texto al prompt."""
from pathlib import Path

from venus import rag


def test_texto_manuales_extrae_contenido(tmp_path, monkeypatch):
    Base = tmp_path / "manuales"
    Base.mkdir()
    Manual = Base / "MFSS59_2.txt"
    Manual.write_text(
        "MF2259_2 · Desarrollo de las intervenciones de atención personal\n\n"
        "La atención personal en el domicilio incluye higiene y alimentación.\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(rag, "RutaManuales", Base)
    Texto = rag.TextoManuales([Manual], MaxCaracteres=5000)
    assert "MF2259_2" in Texto
    assert "atención personal" in Texto
    assert "Página" not in Texto


def test_texto_manuales_respeta_limite(tmp_path, monkeypatch):
    Base = tmp_path / "manuales"
    Base.mkdir()
    Manual = Base / "largo.txt"
    Manual.write_text("Contenido útil. " * 1000, encoding="utf-8")
    monkeypatch.setattr(rag, "RutaManuales", Base)
    Texto = rag.TextoManuales([Manual], MaxCaracteres=200)
    assert len(Texto) <= 500
