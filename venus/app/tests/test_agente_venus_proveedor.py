"""Separación web (solo P) vs API/local (P + C/R1/R2)."""
from types import SimpleNamespace

import pytest

import ia.codigo.agente_venus as AV
import venus.ui.chat as Chat


@pytest.fixture(autouse=True)
def _LimpiarVision():
    AV._VISION_RECHAZADA.clear()
    yield
    AV._VISION_RECHAZADA.clear()


class NodoFalso:
    EsWeb = False
    Prompts = []
    Motor = None
    Proveedor = None

    def __init__(self, P=None, EsWeb=False, Motor=None):
        self.EsWeb = EsWeb
        self.Motor = Motor
        self.Respuesta = '{"accion":"responder","texto":"ok"}'
        self.Mensajes = []

    def Completar(self, Mensajes, **K):
        self.Mensajes.extend(Mensajes)
        return self.Respuesta


def _Proveedor(Rol, Tipo, Id):
    return SimpleNamespace(
        Rol=Rol, Tipo=Tipo, Id=Id, Lista=lambda: True,
        SitioWeb="https://chat.deepseek.com" if Tipo == "web" else "",
        BaseUrl="", Nivel="apiGratis")


def _Instalar(monkeypatch, P, Otros=()):
    monkeypatch.setattr(AV, "CargarTodas", lambda **K: [P, *Otros])
    monkeypatch.setattr(AV, "NodoIA", lambda Proveedor: NodoFalso(
        Proveedor, EsWeb=getattr(Proveedor, "Tipo", "") == "web",
        Motor=SimpleNamespace(A={"subir": ""})))
    monkeypatch.setattr(AV.control, "CapturarPantalla", lambda *A, **K: {
        "b64": "QUJD", "ancho": 100, "alto": 100,
        "pantalla_ancho": 1920, "pantalla_alto": 1080})


def test_web_no_carga_asesores_y_conserva_terminal(monkeypatch):
    _Instalar(monkeypatch, _Proveedor("P", "web", 1),
              [_Proveedor("C", "api", 2)])
    Agente = AV.AgenteVenus(Terminal=True)
    assert Agente.EsWeb is True
    assert Agente.NodosAyuda == {}
    assert Agente.Terminal is True
    assert Agente._Bucle("mueve app.zip") == "ok"
    assert Agente.Terminal is True


def test_api_local_carga_asesores(monkeypatch):
    _Instalar(monkeypatch, _Proveedor("P", "api", 1),
              [_Proveedor("C", "api", 2), _Proveedor("R1", "local", 3)])
    Agente = AV.AgenteVenus(Terminal=True)
    assert Agente.EsWeb is False
    assert set(Agente.NodosAyuda) == {"C", "R1"}


def test_vision_web_depende_del_adaptador(monkeypatch):
    monkeypatch.setattr(Chat, "CargarTodas",
                        lambda: [_Proveedor("P", "web", 1)])
    monkeypatch.setattr(
        "ia.codigo.web.motor_web.CargarAdaptador", lambda Url: {})
    assert Chat.VentanaMemoriza._VisionDisponible() is False
    monkeypatch.setattr(
        "ia.codigo.web.motor_web.CargarAdaptador",
        lambda Url: {"subir": "input[type=file]"})
    assert Chat.VentanaMemoriza._VisionDisponible() is True


def test_vision_api_local_siempre_disponible(monkeypatch):
    monkeypatch.setattr(Chat, "CargarTodas",
                        lambda: [_Proveedor("P", "api", 1)])
    assert Chat.VentanaMemoriza._VisionDisponible() is True


def test_web_sin_imagen_no_captura_y_conserva_terminal(monkeypatch):
    _Instalar(monkeypatch, _Proveedor("P", "web", 1))
    monkeypatch.setattr(AV.control, "CapturarPantalla",
                        lambda *A, **K: (_ for _ in ()).throw(
                            AssertionError("no debe capturar")))
    Agente = AV.AgenteVenus(Terminal=True)
    assert Agente.AdmiteImagenes is False
    assert Agente._Bucle("lista archivos") == "ok"
    assert Agente.Terminal is True


def test_web_con_imagen_incluye_contrato_de_vision(monkeypatch):
    _Instalar(monkeypatch, _Proveedor("P", "web", 1))
    Nodos = []
    def NodoConImagen(Proveedor):
        N = NodoFalso(Proveedor, EsWeb=True,
                      Motor=SimpleNamespace(A={"subir": "input[type=file]"}))
        Nodos.append(N)
        return N
    monkeypatch.setattr(AV, "NodoIA", NodoConImagen)
    Agente = AV.AgenteVenus(Terminal=True)
    assert Agente.AdmiteImagenes is True
    assert Agente._Bucle("mueve app.zip") == "ok"
    Texto = Nodos[0].Mensajes[0]["content"][0]["text"]
    assert "actuar" in Texto
    assert "terminal" in Texto
    assert "píxeles reales" in Texto


def test_json_robusto_con_razonamiento():
    Texto = ('Thought: el usuario quiere mover un archivo.\n'
             '```json\n{"accion":"terminal","comando":"mv a b"}\n```')
    Datos = AV.AgenteVenus._Json(Texto)
    assert Datos["accion"] == "terminal"
    assert Datos["comando"] == "mv a b"


def test_json_con_salto_de_linea_crudo():
    Texto = '{"accion":"terminal","comando":"mv a\nb"}'
    Datos = AV.AgenteVenus._Json(Texto)
    assert Datos["accion"] == "terminal"


def test_prompt_incluye_orden_terminal_primero(monkeypatch):
    _Instalar(monkeypatch, _Proveedor("P", "api", 1))
    Nodos = []
    def NodoCaptura(Proveedor):
        N = NodoFalso(Proveedor, EsWeb=False)
        Nodos.append(N)
        return N
    monkeypatch.setattr(AV, "NodoIA", NodoCaptura)
    Agente = AV.AgenteVenus(Terminal=True, Vision=True)
    assert Agente._Bucle("mueve app.zip") == "ok"
    Texto = Nodos[0].Mensajes[0]["content"][0]["text"]
    assert "TERMINAL PRIMERO" in Texto


def test_fallback_si_falla_la_vision(monkeypatch):
    _Instalar(monkeypatch, _Proveedor("P", "api", 1))
    Nodos = []
    class NodoQueFalla(NodoFalso):
        def __init__(self, P):
            super().__init__(P, EsWeb=False)
            self.Veces = 0
        def Completar(self, Mensajes, **K):
            self.Veces += 1
            self.Mensajes.extend(Mensajes)
            if self.Veces == 1:
                raise AV.ErrorIA("la API no acepta imágenes")
            return '{"accion":"responder","texto":"ok"}'
    def Nodo(P):
        N = NodoQueFalla(P)
        Nodos.append(N)
        return N
    monkeypatch.setattr(AV, "NodoIA", Nodo)
    Agente = AV.AgenteVenus(Terminal=True, Vision=True)
    assert Agente._Bucle("mueve app.zip") == "ok"
    assert Agente.Vision is False
    assert Agente.AdmiteImagenes is False
    assert Nodos[0].Veces == 2


def test_autorizar_captura_con_timeout(monkeypatch):
    import time
    from ia.codigo import control
    monkeypatch.setattr(control, "CapturarPantalla",
                        lambda *A, **K: time.sleep(2))
    Inicio = time.perf_counter()
    assert control.AutorizarCaptura(Espera=0.2) is False
    assert time.perf_counter() - Inicio < 1.5


def test_api_sin_vision_no_captura(monkeypatch):
    _Instalar(monkeypatch, _Proveedor("P", "api", 1))
    monkeypatch.setattr(AV.control, "CapturarPantalla",
                        lambda *A, **K: (_ for _ in ()).throw(
                            AssertionError("no debe capturar")))
    Agente = AV.AgenteVenus(Terminal=True, Vision=False)
    assert Agente._Bucle("lista archivos") == "ok"
    assert Agente.Vision is False


def _AgenteLazy(monkeypatch, Respuestas, Autoriza):
    _Instalar(monkeypatch, _Proveedor("P", "api", 1))
    Nodos = []
    class NodoSecuencia(NodoFalso):
        def __init__(self, P):
            super().__init__(P, EsWeb=False)
            self.Secuencia = list(Respuestas)
        def Completar(self, Mensajes, **K):
            self.Mensajes.extend(Mensajes)
            return self.Secuencia.pop(0) if self.Secuencia else '{"accion":"responder","texto":"fin"}'
    def Nodo(P):
        N = NodoSecuencia(P)
        Nodos.append(N)
        return N
    monkeypatch.setattr(AV, "NodoIA", Nodo)
    Llamadas = {"Autorizar": 0, "Capturar": 0}
    def Autorizar(*A, **K):
        Llamadas["Autorizar"] += 1
        return Autoriza
    def Capturar(*A, **K):
        Llamadas["Capturar"] += 1
        return {"b64": "QUJD", "ancho": 100, "alto": 100,
                "pantalla_ancho": 1920, "pantalla_alto": 1080}
    monkeypatch.setattr(AV.control, "AutorizarCaptura", Autorizar)
    monkeypatch.setattr(AV.control, "CapturarPantalla", Capturar)
    return AV.AgenteVenus(Terminal=True), Nodos, Llamadas


def test_tarea_visual_pide_pantalla_antes_de_p(monkeypatch):
    Agente, Nodos, Llamadas = _AgenteLazy(
        monkeypatch,
        ['{"accion":"responder","texto":"ok"}'],
        True)
    assert Agente.Vision is False
    assert Agente._Bucle("abre Ajustes") == "ok"
    # Se pidió permiso antes de la primera llamada y se envió la imagen.
    assert Llamadas["Autorizar"] == 1
    assert Llamadas["Capturar"] == 1
    assert Agente.Vision is True
    assert Nodos[0].Mensajes
    Contenido = Nodos[0].Mensajes[0]["content"]
    assert isinstance(Contenido, list)
    assert any(P.get("type") == "image_url" for P in Contenido)


def test_rechazo_pantalla_se_puede_reintentar(monkeypatch):
    Agente, Nodos, Llamadas = _AgenteLazy(
        monkeypatch,
        ['{"accion":"pedir_vision"}',
         '{"accion":"responder","texto":"termine por terminal"}'],
        False)
    assert Agente._Bucle("lista archivos") == "termine por terminal"
    assert Llamadas["Autorizar"] == 1
    assert Llamadas["Capturar"] == 0
    assert Agente.Vision is False
    assert Agente.VisionCapaz is True
    assert Agente._PedirVision() is False
    assert Llamadas["Autorizar"] == 2


def test_accion_terminal_directa_se_ejecuta(monkeypatch):
    _Instalar(monkeypatch, _Proveedor("P", "api", 1))
    Nodos = []
    class NodoTerminal(NodoFalso):
        def __init__(self, P):
            super().__init__(P, EsWeb=False)
            self.Secuencia = [
                '{"accion":"terminal","comando":"ls -la"}',
                '{"accion":"responder","texto":"ok"}',
            ]
        def Completar(self, Mensajes, **K):
            self.Mensajes.extend(Mensajes)
            return self.Secuencia.pop(0)
    def Nodo(P):
        N = NodoTerminal(P)
        Nodos.append(N)
        return N
    monkeypatch.setattr(AV, "NodoIA", Nodo)
    Ejecutados = []
    def Ejecutar(Elemento, Captura, Autorizado=False):
        Ejecutados.append((Elemento, Autorizado))
        return "contenido"
    monkeypatch.setattr(AV.control, "EjecutarAccion", Ejecutar)
    Agente = AV.AgenteVenus(Terminal=True)
    assert Agente._Bucle("lista archivos") == "ok"
    assert Ejecutados
    assert Ejecutados[0][0]["tipo"] == "terminal"
    assert Ejecutados[0][0]["comando"] == "ls -la"
    TextoSegundo = Nodos[0].Mensajes[-1]["content"][0]["text"]
    assert "ACCIÓN terminal" in TextoSegundo
    assert "contenido" in TextoSegundo


def test_rechazo_vision_no_bloquea_agentes_nuevos(monkeypatch):
    _Instalar(monkeypatch, _Proveedor("P", "api", 1))
    LlamadasAutorizar = []
    monkeypatch.setattr(AV.control, "AutorizarCaptura",
                        lambda *A, **K: LlamadasAutorizar.append(True) or False)
    Llamadas = []
    def Nodo(P):
        N = NodoFalso(P, EsWeb=False)
        N.Secuencia = ['{"accion":"pedir_vision"}',
                       '{"accion":"responder","texto":"ok"}']
        def Completar(Mensajes, **K):
            Llamadas.append(Mensajes)
            return N.Secuencia.pop(0)
        N.Completar = Completar
        return N
    monkeypatch.setattr(AV, "NodoIA", Nodo)
    Primero = AV.AgenteVenus(Terminal=True)
    assert Primero._Bucle("abre Ajustes") == "ok"
    assert Primero.VisionCapaz is True
    Segundo = AV.AgenteVenus(Terminal=True)
    assert Segundo.VisionCapaz is True
    assert Segundo._PedirVision() is False
    # Primero: auto-permiso + petición del modelo.
    # Segundo: nuevo intento manual.
    assert len(LlamadasAutorizar) == 3


def test_corta_bucle_de_comando_repetido(monkeypatch):
    _Instalar(monkeypatch, _Proveedor("P", "api", 1))
    class NodoRepite(NodoFalso):
        def __init__(self, P):
            super().__init__(P, EsWeb=False)
        def Completar(self, Mensajes, **K):
            self.Mensajes.extend(Mensajes)
            return '{"accion":"terminal","comando":"ls -la"}'
    monkeypatch.setattr(AV, "NodoIA", lambda P: NodoRepite(P))
    monkeypatch.setattr(AV.control, "EjecutarAccion",
                        lambda *A, **K: "contenido")
    Agente = AV.AgenteVenus(Terminal=True)
    Salida = Agente._Bucle("lista archivos")
    assert "detuvo el bucle" in Salida


def _AgenteConComando(monkeypatch, Acceso):
    _Instalar(monkeypatch, _Proveedor("P", "api", 1))
    class NodoComando(NodoFalso):
        def __init__(self, P):
            super().__init__(P, EsWeb=False)
            self.Secuencia = [
                '{"accion":"terminal","comando":"mv /tmp/a /tmp/b"}',
                '{"accion":"responder","texto":"ok"}',
            ]
        def Completar(self, Mensajes, **K):
            self.Mensajes.extend(Mensajes)
            return self.Secuencia.pop(0)
    monkeypatch.setattr(AV, "NodoIA", lambda P: NodoComando(P))
    Ejecutados = []
    monkeypatch.setattr(AV.control, "EjecutarAccion",
                        lambda E, C, Autorizado=False: (
                            Ejecutados.append((E, Autorizado)) or "hecho"))
    Agente = AV.AgenteVenus(Terminal=True, Acceso=Acceso)
    return Agente, Ejecutados


def test_acceso_completo_ejecuta_sin_confirmar(monkeypatch):
    Agente, Ejecutados = _AgenteConComando(monkeypatch, "completo")
    assert Agente._Bucle("mueve archivo") == "ok"
    assert Ejecutados
    assert Ejecutados[0][0]["comando"] == "mv /tmp/a /tmp/b"


def test_solo_lectura_bloquea_escritura(monkeypatch):
    Agente, Ejecutados = _AgenteConComando(monkeypatch, "lectura")
    assert Agente._Bucle("mueve archivo") == "ok"
    assert Ejecutados == []


def test_escomandodestructivo_no_marca_mv():
    from ia.codigo import control
    assert control.EsComandoDestructivo("mv /tmp/a /tmp/b") is False
    assert control.EsComandoDestructivo("rm -rf /tmp/a") is True


def test_prompt_web_no_incluye_rol_completo(monkeypatch):
    _Instalar(monkeypatch, _Proveedor("P", "web", 1))
    Agente = AV.AgenteVenus()
    assert Agente.EsWeb is True
    assert "REGLAS DE P" not in Agente.InstruccionesPrompt
    assert "VENUS — ROL PRINCIPAL" not in Agente.InstruccionesPrompt
    assert "modo web" in Agente.InstruccionesPrompt.lower()


def test_captura_fallida_permite_volver_a_pedir_permiso(monkeypatch):
    Agente, _Nodos, Llamadas = _AgenteLazy(monkeypatch, [], True)
    assert Agente._PedirVision() is True
    assert Llamadas["Autorizar"] == 1
    Agente._PerderVision()
    assert Agente.Vision is False
    assert Agente.VisionCapaz is True
    assert Agente._PedirVision(Forzar=True) is True
    assert Llamadas["Autorizar"] == 2


def test_pedir_vision_explicito_reautoriza(monkeypatch):
    Agente, _Nodos, Llamadas = _AgenteLazy(monkeypatch, [], True)
    Agente.Vision = True
    assert Agente._PedirVision(Forzar=True) is True
    assert Llamadas["Autorizar"] == 1


def test_web_niega_terminal_y_luego_emite_comando(monkeypatch):
    _Instalar(monkeypatch, _Proveedor("P", "web", 1))
    Ejecutados = []
    class NodoWebNiega(NodoFalso):
        def __init__(self, P):
            super().__init__(P, EsWeb=True,
                             Motor=SimpleNamespace(A={"subir": ""}))
            self.Secuencia = [
                "No tengo acceso a tu terminal desde este chat.",
                '(-Venus)ls -lah ~/Escritorio(Venus-)',
                '{"accion":"responder","texto":"listo"}',
            ]
        def Completar(self, Mensajes, **K):
            self.Mensajes.extend(Mensajes)
            return self.Secuencia.pop(0)
    monkeypatch.setattr(AV, "NodoIA", lambda P: NodoWebNiega(P))
    monkeypatch.setattr(AV.control, "EjecutarAccion",
                        lambda Elemento, Captura, Autorizado=False:
                        (Ejecutados.append(Elemento.get("comando", ""))
                         or "archivo.txt"))
    Agente = AV.AgenteVenus(Terminal=True)
    assert Agente._Bucle("q hay en mi escritorio") == "listo"
    assert Ejecutados == ["ls -lah ~/Escritorio"]


def test_web_visual_pide_pantalla_cuando_la_ia_lo_pide(monkeypatch):
    _Instalar(monkeypatch, _Proveedor("P", "web", 1))
    Vistos = {"autorizar": 0, "capturar": 0, "imagen": False, "llamadas": 0}
    class NodoWebVisual(NodoFalso):
        def __init__(self, P):
            super().__init__(P, EsWeb=True,
                             Motor=SimpleNamespace(A={"sitio": "gemini",
                                                      "subir": "input[type=file]"}))
        def Completar(self, Mensajes, **K):
            self.Mensajes.extend(Mensajes)
            Vistos["llamadas"] += 1
            Contenido = Mensajes[-1].get("content")
            if isinstance(Contenido, list):
                Vistos["imagen"] = any(
                    isinstance(P, dict) and P.get("type") == "image_url"
                    for P in Contenido)
            if Vistos["llamadas"] == 1:
                return '{"accion":"pedir_vision"}'
            return '{"accion":"responder","texto":"ok"}'
    monkeypatch.setattr(AV, "NodoIA", lambda P: NodoWebVisual(P))
    monkeypatch.setattr(AV.control, "AutorizarCaptura",
                        lambda *A, **K: (Vistos.__setitem__(
                            "autorizar", Vistos["autorizar"] + 1) or True))
    monkeypatch.setattr(AV.control, "CapturarPantalla",
                        lambda *A, **K: (Vistos.__setitem__(
                            "capturar", Vistos["capturar"] + 1) or {
                            "b64": "QUJD", "ancho": 1920, "alto": 1080,
                            "pantalla_ancho": 1920, "pantalla_alto": 1080}))
    Agente = AV.AgenteVenus(Terminal=True)
    assert Agente._Bucle("abre Heroic y usa el mouse") == "ok"
    assert Vistos["autorizar"] == 1
    assert Vistos["capturar"] >= 1
    assert Vistos["imagen"] is True


def test_gemini_recibe_vision_tras_negarse(monkeypatch):
    """Gemini no obedece "pedir_vision": Venus pide la pantalla por su cuenta."""
    _Instalar(monkeypatch, _Proveedor("P", "web", 1))
    Vistos = {"autorizar": 0, "llamadas": 0, "imagen": False, "eventos": []}
    class NodoGemini(NodoFalso):
        def __init__(self, P):
            super().__init__(P, EsWeb=True,
                             Motor=SimpleNamespace(A={
                                 "sitio": "gemini",
                                 "subir": "input[type=file]"}))
        def Completar(self, Mensajes, **K):
            self.Mensajes.extend(Mensajes)
            Vistos["llamadas"] += 1
            Vistos["eventos"].append("ia")
            Contenido = Mensajes[-1].get("content")
            if isinstance(Contenido, list):
                Vistos["imagen"] = Vistos["imagen"] or any(
                    isinstance(P, dict) and P.get("type") == "image_url"
                    for P in Contenido)
            if Vistos["llamadas"] <= 2:
                return ('{"accion":"responder","texto":'
                        '"No tengo control de ratón."}')
            return '{"accion":"responder","texto":"ok"}'
    monkeypatch.setattr(AV, "NodoIA", lambda P: NodoGemini(P))

    def Autorizar(*A, **K):
        Vistos["autorizar"] += 1
        Vistos["eventos"].append("permiso")
        return True
    monkeypatch.setattr(AV.control, "AutorizarCaptura", Autorizar)
    monkeypatch.setattr(AV.control, "CapturarPantalla",
                        lambda *A, **K: {
                            "b64": "QUJD", "ancho": 1920, "alto": 1080,
                            "pantalla_ancho": 1920, "pantalla_alto": 1080})
    Agente = AV.AgenteVenus(Terminal=True)
    Salida = Agente._Bucle("abre Heroic y usa el mouse")
    assert Salida == "ok"
    assert Agente.SitioWeb == "gemini"
    assert Vistos["eventos"][0] == "ia"  # no se pide pantalla antes de la IA
    assert Vistos["autorizar"] == 1
    assert Vistos["imagen"] is True


def test_web_visual_pide_pantalla_tras_la_negativa(monkeypatch):
    _Instalar(monkeypatch, _Proveedor("P", "web", 1))
    Vistos = {"autorizar": 0, "llamadas": 0, "eventos": []}
    class NodoProsa(NodoFalso):
        def __init__(self, P):
            super().__init__(P, EsWeb=True,
                             Motor=SimpleNamespace(A={"sitio": "gemini",
                                                      "subir": "input[type=file]"}))
        def Completar(self, Mensajes, **K):
            self.Mensajes.extend(Mensajes)
            Vistos["llamadas"] += 1
            Vistos["eventos"].append("ia")
            if Vistos["llamadas"] <= 2:
                return "Necesito ver la pantalla para continuar."
            return '{"accion":"responder","texto":"ok"}'
    monkeypatch.setattr(AV, "NodoIA", lambda P: NodoProsa(P))

    def Autorizar(*A, **K):
        Vistos["autorizar"] += 1
        Vistos["eventos"].append("permiso")
        return True
    monkeypatch.setattr(AV.control, "AutorizarCaptura", Autorizar)
    monkeypatch.setattr(AV.control, "CapturarPantalla",
                        lambda *A, **K: {
                            "b64": "QUJD", "ancho": 1920, "alto": 1080,
                            "pantalla_ancho": 1920, "pantalla_alto": 1080})
    Agente = AV.AgenteVenus(Terminal=True)
    Salida = Agente._Bucle("abre Heroic y usa el mouse")
    assert Salida == "ok"
    assert Vistos["eventos"][:2] == ["ia", "ia"]
    assert "permiso" in Vistos["eventos"]
    assert Vistos["autorizar"] == 1


def test_web_visual_sin_permiso_no_captura(monkeypatch):
    _Instalar(monkeypatch, _Proveedor("P", "web", 1))
    Vistos = {"autorizar": 0, "capturar": 0, "llamadas": 0}
    class NodoProsa(NodoFalso):
        def __init__(self, P):
            super().__init__(P, EsWeb=True,
                             Motor=SimpleNamespace(A={"sitio": "gemini",
                                                      "subir": "input[type=file]"}))
        def Completar(self, Mensajes, **K):
            self.Mensajes.extend(Mensajes)
            Vistos["llamadas"] += 1
            return "No tengo control de ratón."
    monkeypatch.setattr(AV, "NodoIA", lambda P: NodoProsa(P))

    def Autorizar(*A, **K):
        Vistos["autorizar"] += 1
        return False
    monkeypatch.setattr(AV.control, "AutorizarCaptura", Autorizar)
    monkeypatch.setattr(AV.control, "CapturarPantalla",
                        lambda *A, **K: (Vistos.__setitem__(
                            "capturar", Vistos["capturar"] + 1) or {
                            "b64": "QUJD", "ancho": 1920, "alto": 1080,
                            "pantalla_ancho": 1920, "pantalla_alto": 1080}))
    Agente = AV.AgenteVenus(Terminal=True)
    Salida = Agente._Bucle("abre Heroic y usa el mouse")
    assert "no pidió la captura" in Salida
    assert Vistos["autorizar"] == 1
    assert Vistos["capturar"] == 0
    assert Vistos["llamadas"] == 2


def test_contrato_gemini_incluye_actuar():
    from ia.codigo.agente_venus import CONTRATO_WEB_GEMINI
    assert '"accion":"actuar"' in CONTRATO_WEB_GEMINI
    assert "RATÓN" in CONTRATO_WEB_GEMINI
    assert "no tienes ratón" in CONTRATO_WEB_GEMINI


def test_web_nudge_cuando_niega_raton(monkeypatch):
    _Instalar(monkeypatch, _Proveedor("P", "web", 1))
    Ejecutados = []
    class NodoNiegaRaton(NodoFalso):
        def __init__(self, P):
            super().__init__(P, EsWeb=True,
                             Motor=SimpleNamespace(A={"sitio": "gemini",
                                                      "subir": "input[type=file]"}))
            self.Secuencia = [
                '{"accion":"responder","texto":"No dispongo de una acción '
                'de ratón o teclado."}',
                '{"accion":"actuar","resumen":"mover","acciones":'
                '[{"tipo":"mover","x":100,"y":200}]}',
                '{"accion":"responder","texto":"ok"}',
            ]
        def Completar(self, Mensajes, **K):
            self.Mensajes.extend(Mensajes)
            return self.Secuencia.pop(0)
    monkeypatch.setattr(AV, "NodoIA", lambda P: NodoNiegaRaton(P))
    monkeypatch.setattr(AV.control, "CapturarPantalla",
                        lambda *A, **K: {
                            "b64": "QUJD", "ancho": 1920, "alto": 1080,
                            "pantalla_ancho": 1920, "pantalla_alto": 1080})
    monkeypatch.setattr(AV.control, "EjecutarAccion",
                        lambda Accion, Captura, Autorizado=False:
                        (Ejecutados.append(Accion) or "OK"))
    Agente = AV.AgenteVenus(Terminal=True, Vision=True)
    assert Agente._Bucle("mueve el mouse") == "ok"
    assert Ejecutados
    assert Ejecutados[0]["tipo"] == "mover"


def test_permiso_tardio_no_cierra_servicio_antes_de_tiempo(monkeypatch):
    import time
    from ia.codigo import control
    Cerrados = []
    monkeypatch.setattr(control, "CapturarPantalla",
                        lambda *A, **K: time.sleep(1.3))
    monkeypatch.setattr(control, "_CerrarServicio",
                        lambda: Cerrados.append(True))
    assert control.AutorizarCaptura(Espera=0.1) is False
    assert Cerrados == []
    time.sleep(0.5)
    assert Cerrados
