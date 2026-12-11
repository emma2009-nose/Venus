"""Migración de las carpetas viejas (~/Venus/trabajo)."""
from venus import migracion


def test_mueve_trabajo(tmp_path):
    Casa = tmp_path / "casa"
    Datos = tmp_path / "datos"
    (Casa / "Venus" / "trabajo").mkdir(parents=True)
    (Casa / "Venus" / "trabajo" / "nota.txt").write_text("hola", encoding="utf-8")

    Cambios = migracion.MigrarCarpetasAntiguas(Casa=Casa, Datos=Datos)

    assert len(Cambios) == 1
    assert (Datos / "trabajo" / "nota.txt").read_text(encoding="utf-8") == "hola"
    assert not (Casa / "Venus").exists()


def test_no_toca_venus_navegadores(tmp_path):
    """~/venus-navegadores es visible a propósito (navegadores snap)."""
    Casa = tmp_path / "casa"
    Datos = tmp_path / "datos"
    (Casa / "venus-navegadores" / "opera-gx-espejo").mkdir(parents=True)
    (Casa / "venus-navegadores" / "opera-gx-espejo" / "x").write_text(
        "perfil", encoding="utf-8")

    migracion.MigrarCarpetasAntiguas(Casa=Casa, Datos=Datos)

    assert (Casa / "venus-navegadores" / "opera-gx-espejo" / "x").is_file()
    assert not (Datos / "navegadores").exists()


def test_no_pisa_lo_que_ya_existe(tmp_path):
    Casa = tmp_path / "casa"
    Datos = tmp_path / "datos"
    (Casa / "Venus" / "trabajo").mkdir(parents=True)
    (Casa / "Venus" / "trabajo" / "x.txt").write_text("viejo", encoding="utf-8")
    (Datos / "trabajo").mkdir(parents=True)
    (Datos / "trabajo" / "x.txt").write_text("nuevo", encoding="utf-8")

    migracion.MigrarCarpetasAntiguas(Casa=Casa, Datos=Datos)

    assert (Datos / "trabajo" / "x.txt").read_text(encoding="utf-8") == "nuevo"
    assert (Casa / "Venus" / "trabajo" / "x.txt").is_file()


def test_sin_carpetas_no_hace_nada(tmp_path):
    assert migracion.MigrarCarpetasAntiguas(
        Casa=tmp_path / "casa", Datos=tmp_path / "datos") == []
