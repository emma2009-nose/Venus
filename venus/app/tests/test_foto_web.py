"""Foto de pantalla bajo demanda en Modo Venus web."""
from types import SimpleNamespace

import ia.codigo.flujo as F


class NodoFalso:
    def __init__(self, Respuesta='{"accion":"responder","texto":"final"}'):
        self.Respuesta = Respuesta
        self.Llamadas = []

    def Completar(self, Mensajes, **Argumentos):
        self.Llamadas.append(Mensajes)
        return self.Respuesta


def _Orquestador():
    O = F.Orquestador("venus", Ingles=False)
    O._VenusWeb = True
    O._Niveles = {"P": "apiGratis"}
    O._Reparto = {"P": "corta"}
    return O


def test_protocolo_foto_en_prompt_venus_web():
    O = _Orquestador()
    Texto = O._SistemaExtra("P", Paso="BORRADOR") or ""
    assert "[FOTO DE PANTALLA]" in Texto
    assert '"foto": true' in Texto


def test_sin_foto_no_captura():
    O = _Orquestador()
    Nodo = NodoFalso()
    Salida = O._AtenderFotoWeb(
        Nodo, "sistema", "mensaje", '{"accion":"responder","texto":"sin foto"}',
        None, None)
    assert Salida == "sin foto"
    assert Nodo.Llamadas == []


def test_foto_pedida_captura_y_adjunta(monkeypatch):
    O = _Orquestador()
    Nodo = NodoFalso()
    monkeypatch.setattr(
        F.control, "CapturarPantalla",
        lambda *A, **K: {"b64": "QUJD", "ancho": 1400, "alto": 788,
                         "pantalla_ancho": 1920, "pantalla_alto": 1080})
    Salida = O._AtenderFotoWeb(
        Nodo, "sistema", "mueve app.zip",
        '{"foto": true, "accion":"responder","texto":"necesito ver"}',
        None, None)
    assert Salida == "final"
    assert len(Nodo.Llamadas) == 1
    Contenido = Nodo.Llamadas[0][0]["content"]
    assert isinstance(Contenido, list)
    assert any(P.get("type") == "image_url" for P in Contenido)
    Texto = "\n".join(P.get("text") or "" for P in Contenido
                       if P.get("type") == "text")
    assert "mueve app.zip" in Texto
    assert "1920x1080" in Texto
    assert "x_real = x_imagen" in Texto
    assert "coordenadas en píxeles reales" in Texto


def test_json_con_bloque_de_codigo():
    Datos = F.Orquestador._JsonWeb(
        '```json\n{"foto": true, "texto": "x"}\n```')
    assert Datos["foto"] is True
    assert Datos["texto"] == "x"
