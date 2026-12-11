"""Migración de las carpetas viejas (~/Venus, ~/venus-navegadores)."""
from venus import migracion


def test_mueve_trabajo_y_navegadores(tmp_path):
    Casa = tmp_path / "casa"
    Datos = tmp_path / "datos"
    (Casa / "Venus" / "trabajo").mkdir(parents=True)
    (Casa / "Venus" / "trabajo" / "nota.txt").write_text("hola", encoding="utf-8")
    (Casa / "venus-navegadores" / "opera").mkdir(parents=True)
    (Casa / "venus-navegadores" / "opera" / "estado.json").write_text(
        "{}", encoding="utf-8")

    Cambios = migracion.MigrarCarpetasAntiguas(Casa=Casa, Datos=Datos)

    assert len(Cambios) == 2
    assert (Datos / "trabajo" / "nota.txt").read_text(encoding="utf-8") == "hola"
    assert (Datos / "navegadores" / "opera" / "estado.json").is_file()
    assert not (Casa / "Venus").exists()
    assert not (Casa / "venus-navegadores").exists()


def test_no_pisa_lo_que_ya_existe(tmp_path):
    Casa = tmp_path / "casa"
    Datos = tmp_path / "datos"
    (Casa / "venus-navegadores").mkdir(parents=True)
    (Casa / "venus-navegadores" / "x.txt").write_text("viejo", encoding="utf-8")
    (Datos / "navegadores").mkdir(parents=True)
    (Datos / "navegadores" / "x.txt").write_text("nuevo", encoding="utf-8")

    migracion.MigrarCarpetasAntiguas(Casa=Casa, Datos=Datos)

    assert (Datos / "navegadores" / "x.txt").read_text(encoding="utf-8") == "nuevo"
    # El archivo viejo no se pierde: sigue en la carpeta antigua.
    assert (Casa / "venus-navegadores" / "x.txt").is_file()


def test_sin_carpetas_no_hace_nada(tmp_path):
    assert migracion.MigrarCarpetasAntiguas(
        Casa=tmp_path / "casa", Datos=tmp_path / "datos") == []
