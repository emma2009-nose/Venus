"""Ventana «Chats web»: seleccionar todo, renombrar y borrar varios."""
import gc
import os
import tkinter as tk
from types import SimpleNamespace

import pytest

from ia.codigo.web import chats
from venus.ui import chats_web as ChatsWeb
from venus.ui.kit import tokens

pytestmark = pytest.mark.skipif(
    not os.environ.get("DISPLAY"), reason="necesita un servidor gráfico")


class Config:
    def __init__(self):
        self.ChatWeb = "dos"
        self.SitioWeb = "https://chat.deepseek.com"
        self.BaseUrl = ""


@pytest.fixture
def Entorno(tmp_path, monkeypatch):
    monkeypatch.setattr(chats, "RUTA", tmp_path / "web_chats.json")
    Config_ = Config()

    def Leer(Id):
        return SimpleNamespace(ChatWeb=Config_.ChatWeb,
                               SitioWeb=Config_.SitioWeb,
                               BaseUrl=Config_.BaseUrl)

    def Guardar(Id, **Cambios):
        for Nombre, Valor in Cambios.items():
            setattr(Config_, Nombre, Valor)

    monkeypatch.setattr(ChatsWeb, "LeerConfig", Leer)
    monkeypatch.setattr(ChatsWeb, "GuardarConfig", Guardar)
    Raiz = tk.Tk()
    Raiz.geometry("+2000+2000")
    yield Raiz, Config_
    try:
        Raiz.destroy()
    except tk.TclError:
        pass
    gc.collect()


def _Hijos(Widget):
    for Hijo in Widget.winfo_children():
        yield Hijo
        yield from _Hijos(Hijo)


def _Textos(Widget):
    return [Texto for W in _Hijos(Widget) if isinstance(W, tk.Canvas)
            for Item in W.find_all()
            if W.type(Item) == "text"
            for Texto in [W.itemcget(Item, "text")]]


def _Ventana(Raiz):
    return next(W for W in _Hijos(Raiz)
                if isinstance(W, tk.Toplevel) and W.title() == "Chats web")


def _Lista(Ventana):
    return next(W for W in _Hijos(Ventana)
                if isinstance(W, tk.Canvas) and not hasattr(W, "paleta"))


def _Lienzo(Ventana):
    return next(W for W in _Hijos(Ventana) if hasattr(W, "paleta"))


def _Filas(Lista):
    Filas = []
    for Item in Lista.find_all():
        if Lista.type(Item) != "rectangle":
            continue
        Tags = Lista.itemcget(Item, "tags").split()
        if len(Tags) == 1 and Tags[0].startswith("chatweb:") \
                and ":chk" not in Tags[0]:
            Filas.append(Item)
    return Filas


def _Clic(Widget, X, Y):
    Widget.event_generate("<Button-1>", x=X, y=Y)
    Widget.event_generate("<ButtonRelease-1>", x=X, y=Y)


def _Abrir(Raiz, monkeypatch):
    for Nombre in ("uno", "dos"):
        chats.Crear(Nombre, "deepseek",
                    f"https://chat.deepseek.com/a/chat/s/{Nombre}")
    Ventana = ChatsWeb.VentanaChatsWeb(Raiz, 4)
    Raiz.update()
    return Ventana, _Ventana(Raiz)


def test_seleccionar_todo_marca_todas_las_filas(Entorno):
    Raiz, _Config = Entorno
    Ventana, Toplevel = _Abrir(Raiz, None)
    assert "Seleccionar todo" in _Textos(Toplevel)
    Lista = _Lista(Toplevel)
    Lienzo = _Lienzo(Toplevel)
    Oro = tokens.Paleta()["oro"]
    assert all(Lista.itemcget(F, "outline") != Oro for F in _Filas(Lista))
    _Clic(Lienzo, 33, 110)
    Raiz.update()
    Filas = _Filas(Lista)
    assert len(Filas) == 2
    assert all(Lista.itemcget(F, "outline") == Oro for F in Filas)


def test_renombrar_actualiza_chat_activo(Entorno, monkeypatch):
    Raiz, Config_ = Entorno
    Llamadas = []
    monkeypatch.setattr(ChatsWeb, "PedirTextoDialogo",
                        lambda *A, **K: "dos renombrado")
    for Nombre in ("uno", "dos"):
        chats.Crear(Nombre, "deepseek")
    Ventana = ChatsWeb.VentanaChatsWeb(
        Raiz, 4, AlCambiar=lambda: Llamadas.append(True))
    Raiz.update()
    Toplevel = _Ventana(Raiz)
    Lista = _Lista(Toplevel)
    Lienzo = _Lienzo(Toplevel)
    # La primera fila es «dos» (orden alfabético) y es el chat activo.
    _Clic(Lista, 20, 20)
    Raiz.update()
    _Clic(Lienzo, 395, 550)
    Raiz.update()
    Nombres = [Chat["nombre"] for Chat in chats.Listar("deepseek")]
    assert "dos renombrado" in Nombres
    assert "dos" not in Nombres
    assert Config_.ChatWeb == "dos renombrado"
    assert "dos renombrado" in _Textos(Toplevel)
    assert "Chat activo: dos renombrado" in _Textos(Toplevel)
    assert Llamadas


def test_eliminar_varios_marcados(Entorno, monkeypatch):
    Raiz, Config_ = Entorno
    monkeypatch.setattr(ChatsWeb.messagebox, "askyesno",
                        lambda *A, **K: True)
    _Ventana_, Toplevel = _Abrir(Raiz, monkeypatch)
    Lienzo = _Lienzo(Toplevel)
    Lista = _Lista(Toplevel)
    _Clic(Lienzo, 33, 110)
    Raiz.update()
    assert len(_Filas(Lista)) == 2
    _Clic(Lienzo, 500, 550)
    Raiz.update()
    assert chats.Listar("deepseek") == []
    assert Config_.ChatWeb == ""
    assert "Todavía no hay chats web guardados." in _Textos(Toplevel)
