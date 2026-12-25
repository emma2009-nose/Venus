"""Tests del cableado del flujo: modo efectivo y sufijo de idioma."""
from types import SimpleNamespace

import ia.codigo.flujo as F
from ia.codigo import flujo


def _Prov(Rol="P", Tipo="api"):
    return SimpleNamespace(Rol=Rol, Tipo=Tipo, Id=4, Modelo="m",
                           ChatWeb="", SitioWeb="", Lista=lambda: True)


def _Preparar(monkeypatch, Tipo="api", Modo="profesor"):
    monkeypatch.setattr(F, "Completa", lambda Ids: tuple(Ids) == (4,))
    monkeypatch.setattr(F, "NodoIA",
                        lambda P: SimpleNamespace(Proveedor=P, Prompts=[]))
    monkeypatch.setattr(F, "CargarTodas",
                        lambda **K: [_Prov("P", Tipo)])
    O = F.Orquestador(Modo)
    O._Verificar()
    return O


def test_profesor_sin_c_y_r1_degrada_a_normal(monkeypatch):
    O = _Preparar(monkeypatch, "api", "profesor")
    assert O._SoloP is True
    assert O.ModoEfectivo == "normal"
    assert "faltan C, R1" in O.MotivoEfectivo


def test_normal_no_tiene_motivo(monkeypatch):
    O = _Preparar(monkeypatch, "api", "normal")
    assert O.ModoEfectivo == "normal"
    assert O.MotivoEfectivo == ""


def test_venus_web_avisa_que_va_solo_p(monkeypatch):
    O = _Preparar(monkeypatch, "web", "venus")
    assert O._VenusWeb is True
    assert O.MotivoEfectivo


def test_sufijo_de_idioma(monkeypatch):
    O = F.Orquestador("normal", Ingles=True, PromptIngles=True)
    assert "INGLÉS" in O._SufijoIdioma()
    O2 = F.Orquestador("normal", Ingles=False, PromptIngles=False)
    assert O2._SufijoIdioma() == ""


def test_sufijo_instrucciones_solo_en_web():
    O = F.Orquestador("normal", Instrucciones="usa viñetas")
    NodoWeb = SimpleNamespace(Proveedor=SimpleNamespace(Tipo="web"))
    NodoApi = SimpleNamespace(Proveedor=SimpleNamespace(Tipo="api"))
    assert "usa viñetas" in O._SufijoInstrucciones(NodoWeb)
    assert O._SufijoInstrucciones(NodoApi) == ""



def test_reparto_web_no_llama_a_la_ia(monkeypatch):
    """El reparto interno no debe viajar al chat web del usuario."""
    import venus.database as DB

    O = F.Orquestador("normal")
    O._Avisar = lambda M: None
    O._Niveles = {"P": "apiGratis"}
    O._Nodos = {"P": SimpleNamespace(
        Proveedor=SimpleNamespace(Tipo="web"),
        ModeloActivo="m")}
    monkeypatch.setattr(F, "CargarTodas",
                        lambda **K: [SimpleNamespace(Rol="P", Tipo="web")])
    Llamadas = []
    monkeypatch.setattr(F.asignador, "Repartir",
                        lambda *A: Llamadas.append(True) or {})

    class BaseFalsa:
        def LeerAjuste(self, Clave):
            return None

        def GuardarAjuste(self, Clave, Valor):
            pass

    monkeypatch.setattr(DB, "BaseDatos", lambda: BaseFalsa())
    O._PrepararReparto()
    assert not Llamadas
    assert O._Reparto


def test_llamada_web_lleva_el_prompt_de_ingles(monkeypatch):
    """La llamada real (no el reparto) sí lleva inglés en sistema y al final."""
    O = F.Orquestador("normal", Ingles=True, PromptIngles=True)
    O._Avisar = lambda M: None
    O._Niveles = {"P": "apiGratis"}
    O._Reparto = {"P": "corta"}
    O._Familia = None
    O.TextoActual = "hola"
    Capturado = {}

    class NodoFalso:
        Proveedor = SimpleNamespace(Id=4, Tipo="web", ChatWeb="chat")
        ModeloActivo = "modelo"

        def Completar(self, Mensajes, MaxTokens=None, SistemaExtra=None,
                      IgnorarPrompts=True, AlFragmento=None, Adjuntos=None):
            Capturado["mensaje"] = Mensajes[-1]["content"]
            Capturado["sistema"] = SistemaExtra or ""
            return "respuesta"

    O._Nodos = {"P": NodoFalso()}
    monkeypatch.setattr(F.metricas, "registrar", lambda *A, **K: None)
    monkeypatch.setattr(F, "Anotar", lambda *A, **K: None)
    O._Llamar("P", "NORMAL_RESPUESTA",
              {"prefijo": ["PREFIJO"], "piezas": [("PEDIDO", "hola")]})

    assert "PROMPT DE INGLÉS ACTIVO" in Capturado["mensaje"]
    assert "[PREGUNTA]" in Capturado["mensaje"]
    assert "hola" in Capturado["mensaje"]
    assert "REGLAS DEL SISTEMA — MODO WEB" not in Capturado["mensaje"]


def test_mensaje_web_cuatro_bloques():
    O = F.Orquestador("normal", Instrucciones="usa viñetas")
    O.TextoActual = "hola"
    Texto = O._MensajeWeb("P")
    assert "[CONTEXTO" in Texto
    assert "[HABILIDADES]" in Texto
    assert "[PROMPTS ACTIVOS]" in Texto
    assert "[PREGUNTA]" in Texto
    assert "hola" in Texto
    assert "[PASO:" not in Texto
    assert "REGLAS DEL SISTEMA — MODO WEB" not in Texto


def test_instantaneo_web_manda_solo_el_prompt(monkeypatch):
    class NodoFalso:
        Proveedor = SimpleNamespace(Id=4, Tipo="web", ChatWeb="chat")
        ModeloActivo = "modelo"
        Motor = SimpleNamespace(Directo=False)

        def Completar(self, Mensajes, MaxTokens=None, SistemaExtra=None,
                      IgnorarPrompts=True, AlFragmento=None, Adjuntos=None):
            self.Visto = Mensajes[-1]["content"]
            return "ok"

    O = F.Orquestador("normal", Instantaneo=True)
    O._Avisar = lambda M: None
    O._Niveles = {"P": "apiGratis"}
    O._Reparto = {"P": "corta"}
    O._Familia = None
    O._Nodos = {"P": NodoFalso()}
    O.TextoActual = ("# ROL\nResume.\n\n[MENSAJE DEL USUARIO]\nresumir")
    monkeypatch.setattr(F.metricas, "registrar", lambda *A, **K: None)
    monkeypatch.setattr(F, "Anotar", lambda *A, **K: None)
    O._Llamar("P", "NORMAL_RESPUESTA", {})
    assert O._Nodos["P"].Visto == "# ROL\nResume."


def test_habilidades_web_incluye_harness_bash_y_permisos():
    O = F.Orquestador("normal", Terminal=True, Autorizacion=False,
                      Internet=True, Control=True)
    Habilidades = O._HabilidadesWeb("P")
    assert "harness" in Habilidades
    assert "Shell válido: bash" in Habilidades
    assert "Terminal: activada" in Habilidades
    assert "internet=sí" in Habilidades
    assert "autorización previa=no" in Habilidades
    assert "control de ratón/teclado=sí" in Habilidades


def test_habilidades_web_sin_terminal():
    O = F.Orquestador("normal", Terminal=False)
    Habilidades = O._HabilidadesWeb("P")
    assert "Terminal: desactivada" in Habilidades
    assert "ejecutar comandos=no" in Habilidades


def test_habilidades_web_incluye_modo_de_acceso():
    O = F.Orquestador("normal", Terminal=True, Acceso="completo")
    H = O._HabilidadesWeb("P")
    assert "Modo de acceso de terminal: acceso completo" in H
    O2 = F.Orquestador("normal", Terminal=True, Acceso="lectura")
    H2 = O2._HabilidadesWeb("P")
    assert "solo lectura" in H2
    O3 = F.Orquestador("normal", Terminal=True, Acceso="escritura")
    assert "escritura en el espacio de trabajo" in O3._HabilidadesWeb("P")


def test_habilidades_web_detecta_shell(monkeypatch):
    from ia.codigo import terminal_guia
    linux = F.Orquestador("normal")
    assert "bash" in linux._HabilidadesWeb("P")
    monkeypatch.setattr(terminal_guia.sys, "platform", "win32")
    win = F.Orquestador("normal")
    H = win._HabilidadesWeb("P")
    assert "PowerShell" in H
    assert "Sistema operativo: Windows PowerShell" in H


def test_marcador_venus_ejecuta_y_reemplaza(monkeypatch):
    from ia.codigo import control
    Visto = {}

    def Falso(Comando, Autorizado=False):
        Visto["comando"] = Comando
        return "salida-de-prueba"

    monkeypatch.setattr(control, "EjecutarTerminal", Falso)
    O = F.Orquestador("normal", Terminal=True, Acceso="completo")
    Texto = ("Mira:\n(-Venus)\n```bash\nls -la\n```\n(Venus-)\nListo.")
    Salida = O._ProcesarMarcadoresWeb(Texto)
    assert Visto["comando"] == "ls -la"
    assert "salida-de-prueba" in Salida
    assert "(-Venus)" not in Salida


def test_marcador_venus_terminal_apagada():
    O = F.Orquestador("normal", Terminal=False)
    Salida = O._ProcesarMarcadoresWeb("(-Venus)ls(Venus-)")
    assert "TERMINAL DESACTIVADA" in Salida
    assert "(-Venus)" not in Salida


def test_marcador_venus_bloquea_si_es_lectura(monkeypatch):
    from ia.codigo import control
    monkeypatch.setattr(control, "EjecutarTerminal",
                        lambda *A, **K: (_ for _ in ()).throw(
                            AssertionError("no debía ejecutar")))
    O = F.Orquestador("normal", Terminal=True, Acceso="lectura")
    Salida = O._ProcesarMarcadoresWeb(
        "(-Venus)\n```bash\nrm -rf /tmp/x\n```\n(Venus-)")
    assert "BLOQUEADO" in Salida
    assert "solo lectura" in Salida


def test_habilidades_web_explican_el_marcador():
    O = F.Orquestador("normal", Terminal=True)
    H = O._HabilidadesWeb("P")
    assert "(-Venus)" in H
    assert "```bash" in H
    assert "bloque de código" in H
    assert "texto plano" in H


class _NodoWebNormal:
    Proveedor = SimpleNamespace(Id=4, Tipo="web", ChatWeb="",
                                ChatUrlWeb="")
    ModeloActivo = "modelo"

    def __init__(self, Respuestas):
        self.Motor = SimpleNamespace(Directo=False)
        self.Respuestas = list(Respuestas)
        self.Llamadas = []

    def Completar(self, Mensajes, MaxTokens=None, SistemaExtra=None,
                  IgnorarPrompts=True, AlFragmento=None, Adjuntos=None):
        self.Llamadas.append(Mensajes[-1]["content"])
        return self.Respuestas.pop(0)


def _LlamarNormalWeb(monkeypatch, Nodo):
    monkeypatch.setattr(F.metricas, "registrar", lambda *A, **K: None)
    monkeypatch.setattr(F, "Anotar", lambda *A, **K: None)
    O = F.Orquestador("normal", Terminal=True, Acceso="completo")
    O._Avisar = lambda M: None
    O._Niveles = {"P": "apiGratis"}
    O._Reparto = {"P": "corta"}
    O._Familia = None
    O.TextoActual = "hola"
    O._Nodos = {"P": Nodo}
    return O, O._Llamar("P", "NORMAL_RESPUESTA",
                        {"prefijo": ["PREFIJO"],
                         "piezas": [("PEDIDO", "hola")]})


def test_web_normal_reintenta_comando_sin_bloque(monkeypatch):
    from ia.codigo import control
    Ejecutados = []
    monkeypatch.setattr(
        control, "EjecutarTerminal",
        lambda Comando, Autorizado=False: (
            Ejecutados.append((Comando, Autorizado)) or "ok"))
    Nodo = _NodoWebNormal([
        "(-Venus)rm -rf /tmp/x(Venus-)",
        "(-Venus)\n```bash\nls\n```\n(Venus-)",
    ])
    _O, Salida = _LlamarNormalWeb(monkeypatch, Nodo)
    assert Ejecutados == [("ls", True)]
    assert "VENUS EJECUTÓ" in Salida
    assert len(Nodo.Llamadas) == 2
    assert "bloque de código" in Nodo.Llamadas[-1]


def test_web_normal_ignora_cabecera_de_bloque(monkeypatch):
    from ia.codigo import control
    Ejecutados = []
    monkeypatch.setattr(
        control, "EjecutarTerminal",
        lambda Comando, Autorizado=False: (
            Ejecutados.append((Comando, Autorizado)) or "ok"))
    Nodo = _NodoWebNormal([
        "(-Venus)\n\nbash\nCopy\nDownload\n```bash\n"
        "cd /tmp && echo __init__\n```\n(Venus-)",
    ])
    _O, Salida = _LlamarNormalWeb(monkeypatch, Nodo)
    assert Ejecutados == [("cd /tmp && echo __init__", True)]
    assert "VENUS EJECUTÓ" in Salida
    assert len(Nodo.Llamadas) == 1


def test_web_normal_bloquea_si_siguen_sin_bloque(monkeypatch):
    from ia.codigo import control
    Ejecutados = []
    monkeypatch.setattr(
        control, "EjecutarTerminal",
        lambda Comando, Autorizado=False: Ejecutados.append(Comando) or "ok")
    Nodo = _NodoWebNormal([
        "(-Venus)ls(Venus-)",
        "(-Venus)ls(Venus-)",
        "(-Venus)ls(Venus-)",
    ])
    _O, Salida = _LlamarNormalWeb(monkeypatch, Nodo)
    assert Ejecutados == []
    assert "NO EJECUTADO" in Salida
    assert len(Nodo.Llamadas) == 3


def test_sufijo_idioma_respeta_nivel():
    for Nivel in (1, 2, 3, 4):
        O = F.Orquestador("normal", Ingles=True, PromptIngles=True,
                          NivelIngles=Nivel)
        Texto = O._SufijoIdioma()
        assert f"NIVEL {Nivel}" in Texto
        assert "No respondas todo en inglés" in Texto
    O1 = F.Orquestador("normal", Ingles=True, PromptIngles=True, NivelIngles=1)
    assert "solo conectores" in O1._SufijoIdioma()
    O2 = F.Orquestador("normal", Ingles=True, PromptIngles=True, NivelIngles=2)
    assert "palabras cotidianas" in O2._SufijoIdioma()
    O3 = F.Orquestador("normal", Ingles=True, PromptIngles=True, NivelIngles=3)
    assert "algunas frases cortas" in O3._SufijoIdioma()
    O4 = F.Orquestador("normal", Ingles=True, PromptIngles=True, NivelIngles=4)
    assert "frases/slang" in O4._SufijoIdioma()


def test_prompt_ingles_sin_ordenes_contrarias():
    O = F.Orquestador("normal", Ingles=True, PromptIngles=True, NivelIngles=2)
    O._Niveles = {"P": "apiGratis"}
    O._Reparto = {"P": "corta"}
    Sistema = (O._SistemaExtra("P", Paso="NORMAL_RESPUESTA") or "").lower()
    assert "usa español" not in Sistema
    assert "responde en español" not in Sistema
    assert "nivel 2" in Sistema


def test_negritas_de_ingles_sobreviven_al_texto_plano():
    from ia.codigo.prompt_especial import TextoEspecial
    for Nombre in ("resumir", "explicar", "random"):
        Texto = TextoEspecial(Nombre, "texto de prueba").lower()
        assert "prompt de inglés activo" in Texto or "negrita" in Texto
    O = F.Orquestador("normal", Ingles=True, PromptIngles=True, NivelIngles=2)
    assert "si el usuario pide texto plano" in O._SufijoIdioma().lower()


def test_reglas_sistema_van_en_el_sistema_solo_para_p(monkeypatch):
    O = F.Orquestador("normal", ReglasSistema="REGLA-CALENDARIO")
    monkeypatch.setattr(F.compositor, "Sistema", lambda *A, **K: "BASE")
    Sistema = O._SistemaExtra("P", Nivel="apiGratis")
    assert "REGLA-CALENDARIO" in Sistema
    assert "REGLA-CALENDARIO" not in O._SistemaExtra("C", Nivel="apiGratis")


def test_normal_carga_buscarinfo_solo_para_investigacion():
    O = F.Orquestador("normal")
    O._NivelDe = lambda Rol: "apiPago"
    O.TextoActual = "Explica la diferencia entre lista y tupla"
    Sin = O._SistemaExtra("P", Nivel="apiPago", ForzarVariante="completa")
    assert "analista senior de investigación" not in Sin
    O.TextoActual = "Investiga fuentes confiables sobre energía solar"
    Con = O._SistemaExtra("P", Nivel="apiPago", ForzarVariante="completa")
    assert "analista senior de investigación" in Con


def test_el_ingles_se_aplica_tambien_en_venus_y_generacion():
    for Modo in ("venus", "generacion"):
        O = F.Orquestador(Modo, Ingles=True, PromptIngles=True,
                          NivelIngles=2)
        O._NivelDe = lambda Rol: "apiPago"
        Texto = O._SistemaExtra(
            "P", Nivel="apiPago", ForzarVariante="completa")
        assert "PROMPT DE INGLÉS ACTIVO" in Texto
        assert "NIVEL ACTIVO: 2" in Texto


def test_sufijo_de_niveles_3_y_4_conservan_espanol():
    O3 = F.Orquestador("normal", Ingles=True, PromptIngles=True, NivelIngles=3)
    assert "algunas frases cortas" in O3._SufijoIdioma()
    O4 = F.Orquestador("normal", Ingles=True, PromptIngles=True, NivelIngles=4)
    Texto = O4._SufijoIdioma()
    assert "siempre mezclados con español" in Texto
    assert "No respondas todo en inglés" in Texto
