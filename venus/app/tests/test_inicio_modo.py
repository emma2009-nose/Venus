"""Chip de modo de conexión de Inicio (api / local / web)."""
import types

from venus.ui import inicio as inicio_mod
from venus.ui.inicio import Inicio


def _perfiles(*tipos):
    Salida = []
    for Indice, Tipo in enumerate(tipos, start=1):
        Url = ("https://sitio.example/app" if Tipo == "web"
               else "https://api.example/v1")
        Salida.append(types.SimpleNamespace(
            Id=Indice, Rol=("C" if Indice == 1 else
                           "R1" if Indice == 2 else
                           "R2" if Indice == 3 else "P"),
            Tipo=Tipo, BaseUrl=Url))
    return Salida


def _modo(*tipos, monkeypatch=None):
    monkeypatch.setattr(inicio_mod, "CargarTodas", lambda: _perfiles(*tipos))
    return Inicio.__new__(Inicio)._ModoConexion()


def test_p_web_muestra_web(monkeypatch):
    assert _modo("api", "api", "api", "web", monkeypatch=monkeypatch) == "web&api"


def test_todas_web(monkeypatch):
    assert _modo("web", "web", "web", "web", monkeypatch=monkeypatch) == "web"


def test_api_normal(monkeypatch):
    assert _modo("api", "api", "api", "api", monkeypatch=monkeypatch) == "api"


def test_local(monkeypatch):
    monkeypatch.setattr(inicio_mod, "CargarTodas", lambda: [
        types.SimpleNamespace(Id=4, Rol="P", Tipo="local",
                              BaseUrl="http://localhost:11434/v1")])
    assert Inicio.__new__(Inicio)._ModoConexion() == "local"
