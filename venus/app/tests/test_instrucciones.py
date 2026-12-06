"""Tests de las plantillas de instrucciones (``venus/instrucciones.py``).

Todo va contra un directorio temporal: no hace falta ni base de datos ni
ventana. Se prueba lo que puede romper la función: nombres con rutas, textos
vacíos, sobrescritura y el orden por último uso.
"""
import pytest

from venus import instrucciones


@pytest.fixture
def Carpeta(tmp_path, monkeypatch):
    Ruta = tmp_path / "instrucciones"
    monkeypatch.setattr(instrucciones, "Carpeta", lambda: Ruta)
    return Ruta


def test_guardar_y_leer(Carpeta):
    instrucciones.Guardar("Auditoría", "Revisa este código y señala errores.")
    assert instrucciones.Leer("Auditoría") == ("Revisa este código y "
                                               "señala errores.")
    assert (Carpeta / "Auditoría.txt").is_file()


def test_listar_ordenado_por_ultimo_uso(Carpeta):
    for Nombre in ("uno", "dos", "tres"):
        instrucciones.Guardar(Nombre, f"texto {Nombre}")
    instrucciones.MarcarUso("uno")
    assert instrucciones.Listar()[0] == "uno"


def test_sobrescribir_no_duplica(Carpeta):
    instrucciones.Guardar("clase", "primera versión")
    instrucciones.Guardar("clase", "segunda versión")
    assert instrucciones.Listar() == ["clase"]
    assert instrucciones.Leer("clase") == "segunda versión"


def test_eliminar(Carpeta):
    instrucciones.Guardar("temporal", "texto")
    assert instrucciones.Eliminar("temporal") is True
    assert instrucciones.Eliminar("temporal") is False
    assert instrucciones.Leer("temporal") == ""


def test_leer_inexistente_no_revienta(Carpeta):
    assert instrucciones.Leer("no-existe") == ""
    assert instrucciones.Existe("no-existe") is False


@pytest.mark.parametrize("Nombre", ["", "   ", "..", "...", " . . "])
def test_nombre_vacio_no_guarda(Carpeta, Nombre):
    with pytest.raises(ValueError):
        instrucciones.Guardar(Nombre, "texto")


def test_texto_vacio_no_guarda(Carpeta):
    with pytest.raises(ValueError):
        instrucciones.Guardar("clase", "   \n  ")


@pytest.mark.parametrize("Nombre", [
    "../../fuera", "/etc/passwd", "sub/dir/archivo", "a\\b", "con:punto",
])
def test_el_nombre_no_escapa_de_la_carpeta(Carpeta, Nombre):
    instrucciones.Guardar(Nombre, "texto")
    Destino = instrucciones.RutaDe(Nombre).resolve()
    assert Destino.parent == Carpeta.resolve()
    assert Destino.is_file()


def test_limpiar_nombre():
    assert instrucciones.LimpiarNombre("  hola   mundo  ") == "hola mundo"
    assert instrucciones.LimpiarNombre("a/b") == "ab"
    assert len(instrucciones.LimpiarNombre("x" * 200)) == \
        instrucciones.LargoMaximoNombre


def test_la_carpeta_se_crea_al_guardar(tmp_path, monkeypatch):
    Ruta = tmp_path / "no" / "existe" / "todavía"
    monkeypatch.setattr(instrucciones, "Carpeta", lambda: Ruta)
    assert not Ruta.exists()
    instrucciones.Guardar("clase", "texto")
    assert (Ruta / "clase.txt").is_file()


def test_solo_lista_txt(Carpeta):
    Carpeta.mkdir(parents=True)
    (Carpeta / "nota.md").write_text("no", encoding="utf-8")
    (Carpeta / ".oculto.txt").write_text("no", encoding="utf-8")
    (Carpeta / "buena.txt").write_text("sí", encoding="utf-8")
    assert instrucciones.Listar() == ["buena"]


def test_nombre_sugerido_desde_el_texto():
    assert instrucciones.CrearDesdeTexto("# Revisar código\nresto") == \
        "Revisar código"
    assert instrucciones.CrearDesdeTexto("") == "instrucciones"
