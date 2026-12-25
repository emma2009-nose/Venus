"""Clasificación/archivo de prompts por IA (sin borrar originales)."""
import json

from ia.codigo import biblioteca, migracion_prompts, proveedores


def test_clasifica_y_archiva_sin_borrar_originales(tmp_path, monkeypatch):
    Ias = tmp_path / "ias"
    Overrides = tmp_path / "prompts" / "overrides"
    (Ias / "4" / "prompts").mkdir(parents=True)
    (Ias / "1" / "prompts").mkdir(parents=True)
    Oficial = biblioteca.Leer("normal", "P.txt")
    (Ias / "4" / "prompts" / "prompt_1.txt").write_text(
        Oficial + "\n", encoding="utf-8")
    (Ias / "1" / "prompts" / "prompt_1.txt").write_text(
        "Mi prompt personalizado de Amy.\n", encoding="utf-8")
    monkeypatch.setattr("venus.config.DirIAs", Ias)
    monkeypatch.setenv("VENUS_DIR_OVERRIDES", str(Overrides))

    Estados4 = {X["numero"]: X["estado"]
                for X in migracion_prompts.ClasificarPromptsIA(4)}
    assert Estados4 == {1: "oficial", 2: "vacio"}
    Estados1 = {X["numero"]: X["estado"]
                for X in migracion_prompts.ClasificarPromptsIA(1)}
    assert Estados1 == {1: "personalizado", 2: "vacio"}

    Informe = migracion_prompts.ArchivarPromptsLegados()
    assert (Ias / "4" / "prompts" / "prompt_1.txt").is_file()
    assert (Ias / "1" / "prompts" / "prompt_1.txt").is_file()
    Destino = tmp_path / "prompts" / "migracion" / "ias"
    assert (Destino / "4" / "prompt_1.txt").read_text(
        encoding="utf-8").strip() == Oficial
    assert "Amy" in (Destino / "1" / "prompt_1.txt").read_text(
        encoding="utf-8")
    Manifiesto = json.loads((Destino / "manifiesto.json").read_text(
        encoding="utf-8"))
    PorClave = {(P["id"], P["prompt"]): P for P in Manifiesto["prompts"]}
    assert PorClave[(4, 1)]["estado"] == "oficial"
    assert PorClave[(4, 1)]["tratamiento"] == "copia_oficial_ignorada"
    assert PorClave[(1, 1)]["estado"] == "personalizado"
    assert PorClave[(1, 1)]["tratamiento"] == "override_heredado_activo"
    assert PorClave[(1, 1)]["activo"] is True
    assert PorClave[(4, 2)]["estado"] == "vacio"
    assert Informe["destino"].endswith("migracion/ias")
