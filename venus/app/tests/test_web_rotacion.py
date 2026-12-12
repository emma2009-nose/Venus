"""Rotación cuando el chat está lleno y verificación de que el mensaje salió."""
import web_bridge


class Elemento:
    def __init__(self, visible=True):
        self.visible = visible

    @property
    def first(self):
        return self

    def is_visible(self):
        return self.visible


class PaginaVisible:
    """Locator falso: visible según el selector pedido."""

    def __init__(self, visibles=None):
        self.visibles = visibles or {}

    def locator(self, selector):
        return Elemento(self.visibles.get(selector, False))


def test_chat_lleno_por_cualquiera_de_los_selectores():
    A = {"contexto_lleno": ["text=uno", "text=dos"]}
    assert web_bridge._ChatLleno(PaginaVisible({"text=dos": True}), A) is True
    assert web_bridge._ChatLleno(PaginaVisible({}), A) is False


def test_chat_lleno_admite_un_selector_suelto_y_sin_clave():
    assert web_bridge._ChatLleno(
        PaginaVisible({"text=uno": True}), {"contexto_lleno": "text=uno"})
    assert web_bridge._ChatLleno(PaginaVisible({}), {}) is False


class Cuenta:
    def __init__(self, total):
        self.total = total

    def count(self):
        return self.total

    @property
    def first(self):
        return Elemento()


class Compositor:
    def __init__(self, texto):
        self.texto = texto

    @property
    def first(self):
        return self

    def input_value(self):
        return self.texto

    def inner_text(self):
        return self.texto


class PaginaEnvio:
    def __init__(self, respuestas, texto):
        self.respuestas = respuestas
        self.texto = texto

    def locator(self, selector):
        if selector == "R":
            return Cuenta(self.respuestas)
        return Compositor(self.texto)

    def wait_for_timeout(self, _ms):
        pass


def test_mensaje_salio_si_hay_respuesta_nueva():
    assert web_bridge._MensajeSalio(
        PaginaEnvio(2, "hola"), {"respuesta": "R", "entrada": "E"}, 1) is True


def test_mensaje_salio_si_el_compositor_quedo_vacio():
    assert web_bridge._MensajeSalio(
        PaginaEnvio(0, ""), {"respuesta": "R", "entrada": "E"}, 0) is True


def test_mensaje_no_salio_si_el_texto_sigue_en_el_compositor():
    assert web_bridge._MensajeSalio(
        PaginaEnvio(1, "texto pegado"),
        {"respuesta": "R", "entrada": "E"}, 1, Espera=0.01) is False
