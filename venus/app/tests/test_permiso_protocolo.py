"""Protocolo exacto pedir:permiso, sin palabras clave."""
from ia.codigo import contrato


def test_pedir_permiso_exacto():
    assert contrato.AccionDeTexto("pedir:permiso") == {
        "accion": "solicitar_permiso"}


def test_pedir_permiso_con_texto_no_dispara():
    assert contrato.AccionDeTexto(
        "Si quieres, escribe pedir:permiso") is None
    assert not contrato.EsPermiso(
        "El comando pedir:permiso aparece como ejemplo.")


def test_pedir_permiso_json_tambien():
    assert contrato.EsPermiso(
        '{"accion":"solicitar_permiso","recurso":"pantalla"}')
