"""Tests del registro de chats web con nombre."""
import pytest

from ia.codigo.web import chats


@pytest.fixture
def registro(tmp_path, monkeypatch):
    monkeypatch.setattr(chats, "RUTA", tmp_path / "web_chats.json")
    return tmp_path


def test_crear_y_listar(registro):
    chats.Crear("tesis", "claude", "https://claude.ai/chat/abc")
    Lista = chats.Listar("claude")
    assert len(Lista) == 1
    assert Lista[0]["nombre"] == "tesis"


def test_nombre_unico_por_sitio(registro):
    chats.Crear("tesis", "claude")
    with pytest.raises(chats.ErrorChats):
        chats.Crear("tesis", "claude")
    chats.Crear("tesis", "deepseek")  # otro sitio sí puede


def test_nombre_obligatorio(registro):
    with pytest.raises(chats.ErrorChats):
        chats.Crear("   ", "claude")


def test_actualizar_url_y_uso(registro):
    chats.Crear("tesis", "claude")
    chats.ActualizarUrl("tesis", "https://claude.ai/chat/xyz")
    Chat = chats.Obtener("tesis", "claude")
    assert Chat["url"].endswith("/xyz")
    assert Chat["ultimo"]


def test_borrar(registro):
    chats.Crear("tesis", "claude")
    assert chats.Borrar("tesis", "claude") is True
    assert chats.Obtener("tesis", "claude") is None
    assert chats.Borrar("tesis", "claude") is False


def test_renombrar_conserva_url_y_fechas(registro):
    chats.Crear("tesis", "claude", "https://claude.ai/chat/abc")
    Antes = chats.Obtener("tesis", "claude")
    Chat = chats.Renombrar("tesis", "tesis final", "claude")
    assert Chat["nombre"] == "tesis final"
    assert Chat["url"] == Antes["url"]
    assert Chat["creado"] == Antes["creado"]
    assert chats.Obtener("tesis", "claude") is None
    assert chats.Obtener("tesis final", "claude")["url"] == Antes["url"]


def test_renombrar_no_duplica_en_el_mismo_sitio(registro):
    chats.Crear("tesis", "claude")
    chats.Crear("otra", "claude")
    with pytest.raises(chats.ErrorChats):
        chats.Renombrar("tesis", "otra", "claude")


def test_renombrar_permite_mismo_nombre_en_otro_sitio(registro):
    chats.Crear("tesis", "claude")
    chats.Crear("otra", "deepseek")
    Chat = chats.Renombrar("tesis", "otra", "claude")
    assert Chat["nombre"] == "otra"
    assert len(chats.Listar("claude")) == 1
    assert len(chats.Listar("deepseek")) == 1


def test_renombrar_inexistente_o_invalido(registro):
    with pytest.raises(chats.ErrorChats):
        chats.Renombrar("no-existe", "nuevo", "claude")
    chats.Crear("tesis", "claude")
    with pytest.raises(chats.ErrorChats):
        chats.Renombrar("tesis", "   ", "claude")
