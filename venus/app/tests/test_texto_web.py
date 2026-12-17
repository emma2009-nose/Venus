"""TextoDe conserva los saltos de párrafo al leer una respuesta web."""
import pytest


def test_texto_de_conserva_parrafos():
    sync_api = pytest.importorskip("playwright.sync_api")
    import web_bridge

    with sync_api.sync_playwright() as P:
        try:
            Navegador = P.chromium.launch(headless=True)
        except Exception as Error:
            pytest.skip(f"Sin Chromium para la prueba web: {Error}")
        try:
            Pagina = Navegador.new_page()
            Pagina.set_content(
                "<div id='r'><p>Uno.</p><p>Dos.</p>"
                "<p class='pagado'>oculto</p></div>")
            Texto = web_bridge.TextoDe(Pagina.locator("#r"), ".pagado")
        finally:
            Navegador.close()
    assert "Uno." in Texto and "Dos." in Texto
    assert "\n" in Texto
    assert "oculto" not in Texto


def test_texto_de_convierte_listas_y_negritas():
    sync_api = pytest.importorskip("playwright.sync_api")
    import web_bridge

    with sync_api.sync_playwright() as P:
        try:
            Navegador = P.chromium.launch(headless=True)
        except Exception as Error:
            pytest.skip(f"Sin Chromium para la prueba web: {Error}")
        try:
            Pagina = Navegador.new_page()
            Pagina.set_content(
                "<div id='r'><p><strong>IDEA CENTRAL:</strong> Uno.</p>"
                "<ol><li><p>Se elige.</p></li><li><p>Se asocia.</p></li></ol>"
                "<p class='pagado'>oculto</p></div>")
            Texto = web_bridge.TextoDe(Pagina.locator("#r"), ".pagado")
        finally:
            Navegador.close()
    assert "**IDEA CENTRAL:** Uno." in Texto
    assert "1. Se elige." in Texto
    assert "2. Se asocia." in Texto
    assert "Se elige.\n2." in Texto
    assert "oculto" not in Texto


def test_texto_de_deepseek_lee_solo_la_respuesta_final():
    sync_api = pytest.importorskip("playwright.sync_api")
    import web_bridge
    from ia.codigo import contrato
    from ia.codigo.web.motor_web import CargarAdaptador

    with sync_api.sync_playwright() as P:
        try:
            Navegador = P.chromium.launch(headless=True)
        except Exception as Error:
            pytest.skip(f"Sin Chromium para la prueba web: {Error}")
        try:
            Pagina = Navegador.new_page()
            Pagina.set_content(
                "<div class='ds-think-content'><div class='ds-markdown'>"
                "The user wants to continue building MiniSearch.</div></div>"
                "<div class='ds-markdown ds-assistant-message-main-content'>"
                "<p>(-Venus)</p><pre>ls -la /tmp</pre>"
                "<p>(Venus-)</p></div>")
            A = CargarAdaptador("deepseek")
            Nodos = Pagina.locator(A["respuesta"])
            assert Nodos.count() == 1
            Texto = web_bridge.TextoDe(Nodos.last, web_bridge.EXCLUIR_TEXTO)
        finally:
            Navegador.close()
    assert "The user wants" not in Texto
    assert "```" in Texto
    assert contrato.ComandoDeMarcador(Texto).strip() == "ls -la /tmp"
