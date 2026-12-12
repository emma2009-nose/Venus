"""La portada debe listar todos los formatos de manual indexados."""
from pathlib import Path

import pytest

from venus.ui import inicio


def test_lee_pdf_txt_docx_y_descarta_zip(tmp_path, monkeypatch):
    Base = tmp_path / "manuales"
    Base.mkdir()
    (Base / "a.pdf").write_bytes(b"pdf")
    (Base / "b.txt").write_text("texto", encoding="utf-8")
    (Base / "c.docx").write_bytes(b"docx")
    (Base / "d.zip").write_bytes(b"zip")
    (Base / "~$temporal.docx").write_bytes(b"tmp")
    monkeypatch.setattr(inicio, "RutaManuales", Base)
    Falso = object.__new__(inicio.Inicio)
    Nombres = [N for N, _ in inicio.Inicio._LeerManuales(Falso)]
    assert "a.pdf" in Nombres
    assert "b.txt" in Nombres
    assert "c.docx" in Nombres
    assert "d.zip" not in Nombres
    assert "~$temporal.docx" not in Nombres


def test_no_descarta_manuales_dentro_de_carpeta_oculta(tmp_path, monkeypatch):
    Base = tmp_path / ".venus" / "manuales"
    Base.mkdir(parents=True)
    (Base / "MFSS59_2.pdf").write_bytes(b"pdf")
    monkeypatch.setattr(inicio, "RutaManuales", Base)
    Falso = object.__new__(inicio.Inicio)
    Nombres = [N for N, _ in inicio.Inicio._LeerManuales(Falso)]
    assert "MFSS59_2.pdf" in Nombres
