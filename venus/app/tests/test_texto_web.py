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
