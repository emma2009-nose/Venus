"""Tests de las guardas de visión (sin navegador)."""
import json

import pytest

from ia.codigo import vision


@pytest.fixture
def entorno(tmp_path, monkeypatch):
    monkeypatch.setattr(vision, "RUTA_CONFIG", tmp_path / "vision.json")
    monkeypatch.setattr(vision, "RUTA_PARAR", tmp_path / "vision_parar")
    monkeypatch.setattr(vision, "RUTA_AVISOS", tmp_path / "avisos.log")
    monkeypatch.setattr(vision, "RUTA_CAPTURAS", tmp_path / "capturas")
    monkeypatch.setattr(vision, "_RutaBd", lambda: tmp_path / "vision.db")
    return tmp_path


def _Config(Entorno, Datos):
    (Entorno / "vision.json").write_text(json.dumps(Datos), encoding="utf-8")


def test_config_por_defecto(entorno):
    Cfg = vision.Config()
    assert Cfg["habilitado"] is True
    assert Cfg["captcha_espera"] == 300
    assert Cfg["sitios"] == []


def test_lista_blanca(entorno):
    _Config(entorno, {"sitios": ["claude.ai"]})
    assert vision.Permitido("https://claude.ai/new") == (True, "")
    Permitido, Motivo = vision.Permitido("https://chat.deepseek.com/")
    assert Permitido is False
    assert "deepseek" in Motivo


def test_deshabilitado_bloquea(entorno):
    _Config(entorno, {"habilitado": False})
    Permitido, Motivo = vision.Permitido("https://claude.ai/new")
    assert Permitido is False
    assert "desactivado" in Motivo


def test_kill_switch(entorno):
    assert vision.Parado() is False
    vision.Parar("prueba")
    assert vision.Parado() is True
    with pytest.raises(vision.Detenido):
        vision.Comprobar()
    vision.Reanudar()
    assert vision.Parado() is False


def test_auditoria_escribe_tabla(entorno):
    import sqlite3
    vision.Auditar("claude.ai", "enviar", "hola", "ok")
    vision.Auditar("claude.ai", "captcha", "iframe", "timeout")
    Con = sqlite3.connect(str(entorno / "vision.db"))
    try:
        Filas = Con.execute(
            "SELECT sitio, accion, resultado FROM vision_acciones").fetchall()
    finally:
        Con.close()
    assert ("claude.ai", "enviar", "ok") in Filas
    assert ("claude.ai", "captcha", "timeout") in Filas


def test_notificar_sin_notify_send(entorno, monkeypatch):
    monkeypatch.setattr(vision.shutil, "which", lambda C: None)
    assert vision.Notificar("Título", "Texto de prueba") is False
    Contenido = (entorno / "avisos.log").read_text(encoding="utf-8")
    assert "Texto de prueba" in Contenido


class _Loc:
    def __init__(self, Visible):
        self.Visible = Visible

    @property
    def first(self):
        return self

    def count(self):
        return 1 if self.Visible else 0

    def is_visible(self):
        return self.Visible


class _Pagina:
    def __init__(self, Visibles):
        self.Visibles = set(Visibles)

    def locator(self, Selector):
        return _Loc(Selector in self.Visibles)


def test_detectar_desafio():
    assert vision.DetectarDesafio(_Pagina([])) == ""
    assert vision.DetectarDesafio(_Pagina([vision.DESAFIOS[0]])) == vision.DESAFIOS[0]


def test_esperar_desafio_resuelto(entorno, monkeypatch):
    Valores = iter(["sel", ""])
    monkeypatch.setattr(vision, "DetectarDesafio", lambda P: next(Valores, ""))
    monkeypatch.setattr(vision.time, "sleep", lambda S: None)
    Avisos = []
    monkeypatch.setattr(vision, "Notificar", lambda T, X: Avisos.append(X))
    monkeypatch.setattr(vision, "Auditar", lambda *A, **K: None)
    assert vision.EsperarDesafio(_Pagina([]), "claude.ai", 5) == "sel"
    assert Avisos and "verificación humana" in Avisos[0]


def test_esperar_desafio_timeout(entorno, monkeypatch):
    monkeypatch.setattr(vision, "DetectarDesafio", lambda P: "sel")
    monkeypatch.setattr(vision.time, "sleep", lambda S: None)
    monkeypatch.setattr(vision, "Notificar", lambda T, X: None)
    monkeypatch.setattr(vision, "Auditar", lambda *A, **K: None)
    with pytest.raises(vision.DesafioPendiente):
        vision.EsperarDesafio(_Pagina([]), "claude.ai", 0)


def test_esperar_desafio_kill_switch(entorno, monkeypatch):
    monkeypatch.setattr(vision, "DetectarDesafio", lambda P: "sel")
    monkeypatch.setattr(vision.time, "sleep", lambda S: None)
    monkeypatch.setattr(vision, "Notificar", lambda T, X: None)
    monkeypatch.setattr(vision, "Auditar", lambda *A, **K: None)
    vision.Parar("prueba")
    with pytest.raises(vision.Detenido):
        vision.EsperarDesafio(_Pagina([]), "claude.ai", 10)
