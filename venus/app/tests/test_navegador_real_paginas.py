"""Reutilizar la pestaña del chat en el navegador real."""
import types

from ia.codigo.web import navegador_real


def _Pagina(Url):
    return types.SimpleNamespace(url=Url, is_closed=lambda: False)


def _Contexto(*Urls):
    return types.SimpleNamespace(pages=[_Pagina(U) for U in Urls])


def test_encuentra_la_pestana_del_chat():
    Chat = "https://chat.deepseek.com/a/chat/s/abc-123"
    Contexto = _Contexto("https://chat.deepseek.com/", Chat + "/#fin",
                         "about:blank")
    Pagina = navegador_real.PaginaParaChat(Contexto, Chat + "/")
    assert Pagina is not None
    assert Pagina.url.endswith("/#fin")


def test_sin_pestana_devuelve_none():
    Contexto = _Contexto("https://chat.deepseek.com/", "about:blank")
    assert navegador_real.PaginaParaChat(
        Contexto, "https://chat.deepseek.com/a/chat/s/otro") is None


def test_contexto_vacio():
    assert navegador_real.PaginaParaChat(
        types.SimpleNamespace(pages=[]), "https://x.test/") is None
