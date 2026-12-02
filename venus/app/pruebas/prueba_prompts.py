"""Pruebas de la biblioteca de prompts y del pipeline Venus.

No tocan la red ni la configuración real: usan un directorio de datos
temporal (VENUS_DIR_DATOS) y nodos de IA falsos.

    cd venus/app && python -m pruebas.prueba_prompts
"""
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

_TMP = tempfile.mkdtemp(prefix="venus_pruebas_")
os.environ["VENUS_DIR_DATOS"] = _TMP
os.environ["VENUS_DIR_IAS"] = str(Path(_TMP) / "ias")
os.environ["VENUS_METRICAS"] = str(Path(_TMP) / "metricas.jsonl")

from ia.codigo import biblioteca  # noqa: E402
from ia.codigo import flujo  # noqa: E402
from ia.codigo import limites, metricas, ai as moduloAi  # noqa: E402
from venus import config  # noqa: E402

# Aislar: sin cuadernos en disco ni en el prompt.
config.CompartirCuadernos = False
flujo.Anotar = lambda *a, **k: None

RAIZ = Path(__file__).resolve().parent.parent / "ia" / "prompts"

OBLIGATORIOS = [
    "LEEME.txt",
    "comun/reglas_base.txt",
    "roles/P.txt", "roles/R1.txt", "roles/R2.txt", "roles/C.txt",
    "roles/P.corta.txt", "roles/R1.corta.txt", "roles/R2.corta.txt",
    "roles/C.corta.txt",
    "modos/normal.txt", "modos/profesor.txt", "modos/generar.txt",
    "modos/venus.txt",
    "herramientas/agente.txt", "herramientas/habilidades.txt",
    "herramientas/vision.txt", "herramientas/mouse.txt",
    "herramientas/pedirAyuda.txt",
    "terminal/bash.txt", "terminal/powershell.txt",
    "ingles.txt", "resumir.txt", "explicar.txt", "random.txt",
    "razonamiento2.txt",
    "manuales/universal.corta.txt", "manuales/universal.completa.txt",
    "manuales/selector.txt", "manuales/selector.corta.txt",
    "manuales/nucleo.corta.txt", "manuales/nucleo.completa.txt",
    "manuales/redTeam.corta.txt", "manuales/redTeam.completa.txt",
    "manuales/blueTeam.corta.txt", "manuales/blueTeam.completa.txt",
    "manuales/auditor_red.corta.txt", "manuales/auditor_red.completa.txt",
    "manuales/auditor_blue.corta.txt", "manuales/auditor_blue.completa.txt",
]


class NodoFalso:
    """Nodo de IA que responde según el [PASO: ...] del mensaje."""

    def __init__(self, Rol, IdIA, Respuestas, Prompts=None, Vacio=False):
        self.Rol = Rol
        self.Vacio = Vacio
        self.Proveedor = SimpleNamespace(Id=IdIA)
        self.Prompts = list(Prompts or [])
        self.Respuestas = Respuestas
        self.Llamadas = []

    def Completar(self, Mensajes, SistemaExtra=None, **_):
        Cuerpo = Mensajes[0]["content"]
        self.Llamadas.append((Cuerpo, SistemaExtra))
        for Paso, Respuesta in self.Respuestas.items():
            if f"[PASO: {Paso}]" in Cuerpo:
                return Respuesta
        return "" if self.Vacio else "(respuesta genérica)"


def _OrquestadorVenus():
    Obj = flujo.Orquestador("venus")
    Obj._Nodos = {
        "P": NodoFalso("P", 4, {
            "PLAN": "OBJETIVO: X\nCRITERIOS: Y\nENTREGABLE: Z\n"
                    "DUDA_C: ninguna\nENCARGO_R: revisa todo",
            "BORRADOR": "borrador v1",
            "AMPLIAR": "ampliado v2",
            "ENTREGAR": "entrega final",
        }),
        "R1": NodoFalso("R1", 2, {
            "REVISION_1": "[R-1] ...\n- Clase: ERROR\n- Severidad: alta"}),
        "R2": NodoFalso("R2", 3, {
            "REVISION_1": "[R-1] ...\n- Clase: RIESGO\n- Severidad: media"}),
        "C": NodoFalso("C", 1, {
            "VERIFICAR_1": "VEREDICTOS\n[R-1] CONFIRMADO\nVERSIÓN FILTRADA\n1. ..."}),
    }
    Obj._SoloP = False
    return Obj


class PruebasBiblioteca(unittest.TestCase):
    def test_archivos_obligatorios(self):
        for Relativo in OBLIGATORIOS:
            Ruta = RAIZ / Relativo
            self.assertTrue(Ruta.is_file(), f"falta {Relativo}")
            self.assertGreater(len(Ruta.read_text(encoding="utf-8").strip()),
                               20, f"vacío {Relativo}")

    def test_sistema_compone(self):
        for Modo in ("normal", "profesor", "generar", "venus"):
            for Rol in ("P", "R1", "R2", "C"):
                Texto = biblioteca.Sistema(Rol, Modo)
                self.assertIn("REGLAS BASE", Texto)
                Esperado = "VENUS" if Rol == "P" else "ROL " + Rol
                self.assertIn(Esperado, Texto)
                self.assertGreater(len(Texto), 300)

    def test_familia(self):
        self.assertEqual(biblioteca.FamiliaDe("manual de nmap para pentesting"), "red")
        self.assertEqual(biblioteca.FamiliaDe("despliegue de wazuh y detección siem"), "blue")
        self.assertEqual(biblioteca.FamiliaDe("una calculadora en tkinter"), "universal")

    def test_manual_por_variante(self):
        self.assertIn("NÚCLEO RED/BLUE", biblioteca.Manual("red", "corta"))
        self.assertIn("ETIQUETAS", biblioteca.Manual("red", "completa"))
        self.assertNotIn("NÚCLEO RED/BLUE", biblioteca.Manual("universal", "corta"))

    def test_selector_no_legisla(self):
        Selector = biblioteca.Leer("manuales", "selector.txt")
        self.assertIn("no redacta ni impone reglas de estilo", Selector.lower())

    def test_agente(self):
        Texto = biblioteca.SistemaAgente()
        self.assertIn("pedir_ayuda", Texto)
        self.assertIn("JSON", Texto)
        self.assertIn("esperar_ayuda", Texto)


class PruebasFlujoVenus(unittest.TestCase):
    def test_pipeline_orden_y_entregable(self):
        Obj = _OrquestadorVenus()
        Final = Obj._ModoVenus("haz un manual de nmap", "")
        self.assertEqual(Final, "entrega final")
        Orden = Obj._Nodos["P"].Llamadas
        Pasos = [C for C, _ in Orden]
        self.assertTrue(any("[PASO: PLAN]" in C for C in Pasos))
        self.assertTrue(any("[PASO: BORRADOR]" in C for C in Pasos))
        self.assertTrue(any("[PASO: AMPLIAR]" in C for C in Pasos))
        self.assertTrue(any("[PASO: ENTREGAR]" in C for C in Pasos))

    def test_r_recibe_pregunta_plan_y_artefacto(self):
        Obj = _OrquestadorVenus()
        Obj._ModoVenus("haz un manual de nmap", "")
        Cuerpo, _ = Obj._Nodos["R1"].Llamadas[0]
        self.assertIn("[PETICIÓN DEL USUARIO]", Cuerpo)
        self.assertIn("haz un manual de nmap", Cuerpo)
        self.assertIn("[PLAN]", Cuerpo)
        self.assertIn("[ARTEFACTO: BORRADOR v1]", Cuerpo)

    def test_c_recibe_ambas_versiones(self):
        Obj = _OrquestadorVenus()
        Obj._ModoVenus("haz un manual de nmap", "")
        Cuerpo, _ = Obj._Nodos["C"].Llamadas[0]
        self.assertIn("[ARTEFACTO: AMPLIADO v2]", Cuerpo)
        self.assertIn("[ARTEFACTO: BORRADOR v1]", Cuerpo)
        self.assertIn("[REVISION_R1]", Cuerpo)
        self.assertIn("[REVISION_R2]", Cuerpo)

    def test_sin_revision_avisa(self):
        Obj = _OrquestadorVenus()
        for Rol in ("R1", "R2", "C"):
            Obj._Nodos[Rol].Respuestas = {}
            Obj._Nodos[Rol].Vacio = True
        Final = Obj._ModoVenus("haz algo", "")
        self.assertEqual(Final, "entrega final")
        self.assertTrue(any("Sin revisión" in C for C in Obj.Cambios))

    def test_consulta_a_c_solo_si_hay_duda(self):
        Obj = _OrquestadorVenus()
        Obj._Nodos["P"].Respuestas["PLAN"] = (
            "OBJETIVO: X\nDUDA_C: ¿mejor tabla o lista?\nENCARGO_R: todo")
        Obj._Nodos["C"].Respuestas["CONSULTA"] = "tabla"
        Obj._ModoVenus("haz algo", "")
        Cuerpos = [C for C, _ in Obj._Nodos["C"].Llamadas]
        self.assertTrue(any("[PASO: CONSULTA]" in C for C in Cuerpos))

    def test_capa_de_modo_con_prompt_instalado(self):
        Obj = _OrquestadorVenus()
        Obj._Nodos["P"].Prompts = [biblioteca.PromptRol("P")]
        Extra = Obj._SistemaExtra("P")
        self.assertIn("MODO VENUS", Extra)
        self.assertNotIn("ROL P", Extra)

    def test_biblioteca_solo_si_no_hay_prompt_propio(self):
        Obj = _OrquestadorVenus()
        Obj._Nodos["P"].Prompts = ["mi prompt propio"]
        Extra = Obj._SistemaExtra("P")
        self.assertIsNone(Extra)
        Obj._Nodos["P"].Prompts = []
        Extra = Obj._SistemaExtra("P")
        self.assertIn("Venus — respondes", Extra)


class PruebasOtrosModos(unittest.TestCase):
    def _Objeto(self, Modo, **Extra):
        Obj = flujo.Orquestador(Modo, **Extra)
        Obj._Nodos = {
            "P": NodoFalso("P", 4, {
                "PROFE_BASE": "clase base", "PROFE_ENTREGAR": "clase final",
                "BORRADOR": "manual v1", "APLICAR": "manual v2",
                "ENTREGAR": "manual final"}),
            "R1": NodoFalso("R1", 2, {
                "PROFE_REVISION": "informe", "REVISION_1": "informe 1",
                "REVISION_2": "informe 2"}),
            "R2": NodoFalso("R2", 3, {
                "PROFE_REVISION": "informe", "REVISION_1": "informe 1",
                "REVISION_2": "informe 2"}),
            "C": NodoFalso("C", 1, {
                "PROFE_REVISAR": "filtrado", "VERIFICAR_1": "filtrado 1",
                "VERIFICAR_2": "filtrado 2"}),
        }
        Obj._SoloP = False
        return Obj

    def test_profesor_propaga_idioma(self):
        Obj = self._Objeto("profesor", Ingles=True)
        Final = Obj._ModoProfesor("explica algo", "")
        self.assertEqual(Final, "clase final")
        Cuerpo, _ = Obj._Nodos["R1"].Llamadas[0]
        self.assertIn("[IDIOMA: INGLÉS]", Cuerpo)

    def test_generacion_una_sola_vuelta(self):
        Obj = self._Objeto("generacion")
        Obj.Familia = biblioteca.FamiliaDe("manual de nmap")
        Final = Obj._ModoGeneracion("manual de nmap", "")
        self.assertEqual(Final, "manual final")
        Cuerpo, Extra = Obj._Nodos["P"].Llamadas[0]
        self.assertIn("[FAMILIA DEL MANUAL: red]", Cuerpo)
        self.assertIn("RED TEAM", Extra)
        PasosP = [C for C, _ in Obj._Nodos["P"].Llamadas]
        PasosR = [C for C, _ in Obj._Nodos["R1"].Llamadas]
        self.assertEqual(sum("[PASO: BORRADOR]" in C for C in PasosP), 1)
        self.assertEqual(sum("[PASO: ENTREGAR]" in C for C in PasosP), 1)
        self.assertFalse(any("[PASO: APLICAR]" in C for C in PasosP))
        self.assertTrue(any("[PASO: REVISION_1]" in C for C in PasosR))
        self.assertFalse(any("[PASO: REVISION_2]" in C for C in PasosR))
        self.assertEqual(sum("[PASO: VERIFICAR_1]" in C
                             for C, _ in Obj._Nodos["C"].Llamadas), 1)
        self.assertFalse(any("[PASO: VERIFICAR_2]" in C
                             for C, _ in Obj._Nodos["C"].Llamadas))

    def test_limite_de_salida_y_streaming_por_paso(self):
        class NodoCaptura(NodoFalso):
            def __init__(self, Rol, IdIA, Respuestas, Prompts=None):
                super().__init__(Rol, IdIA, Respuestas, Prompts)
                self.Tokens = []
                self.Fragmentos = []

            def Completar(self, Mensajes, **Claves):
                self.Tokens.append(Claves.get("MaxTokens"))
                self.Fragmentos.append(Claves.get("AlFragmento"))
                return super().Completar(Mensajes, **Claves)

        Recibidos = []
        Obj = flujo.Orquestador("generacion", AlFragmento=Recibidos.append)
        Obj._Nodos = {
            "P": NodoCaptura("P", 4, {"BORRADOR": "v1", "ENTREGAR": "final"}),
            "R1": NodoCaptura("R1", 2, {"REVISION_1": "informe"}),
            "R2": NodoCaptura("R2", 3, {"REVISION_1": "informe"}),
            "C": NodoCaptura("C", 1, {"VERIFICAR_1": "filtrado"}),
        }
        Obj._SoloP = False
        Obj.Familia = "universal"
        Obj._ModoGeneracion("manual", "")
        self.assertEqual(Obj._Nodos["R1"].Tokens, [600])
        self.assertEqual(Obj._Nodos["C"].Tokens, [600])
        self.assertEqual(Obj._Nodos["P"].Tokens, [None, None])
        self.assertEqual(Obj._Nodos["R1"].Fragmentos, [None])
        self.assertIsNotNone(Obj._Nodos["P"].Fragmentos[-1])

    def test_ingles_no_se_duplica_y_es_capa(self):
        Obj = flujo.Orquestador("normal", Ingles=True, PromptIngles=True)
        Obj._Nodos = {"P": NodoFalso("P", 4, {})}
        Cuerpo = Obj._Cuerpo("P", "NORMAL_RESPUESTA", "hola", [])
        self.assertNotIn("[PROMPT DE INGLÉS ACTIVO]",
                         "\n".join(Cuerpo["prefijo"]))
        Extra = Obj._SistemaExtra("P")
        self.assertIn("CAPA DE INGLÉS", Extra)

    def test_pide_terminal_explicita(self):
        from venus.ui.chat import VentanaMemoriza
        self.assertTrue(VentanaMemoriza._PideTerminalExplicita(
            "usa la terminal para cerrar los puertos"))
        self.assertTrue(VentanaMemoriza._PideTerminalExplicita(
            "tengo puertos abiertos, usa la terminar plis"))
        self.assertFalse(VentanaMemoriza._PideTerminalExplicita(
            "como hacer pan"))

    def test_normal_limpia_marcas_internas(self):
        Obj = flujo.Orquestador("normal")
        Obj._Nodos = {"P": NodoFalso("P", 4, {
            "NORMAL_RESPUESTA": '---\nP\n\n"Hola" [SIN REVISIÓN]'})}
        Obj._SoloP = True
        self.assertEqual(Obj._ModoNormal("hola", ""), '"Hola"')

    def test_normal_usa_biblioteca(self):
        Obj = flujo.Orquestador("normal")
        Obj._Nodos = {"P": NodoFalso("P", 4, {"NORMAL_RESPUESTA": "hola"})}
        Obj._SoloP = True
        self.assertEqual(Obj._ModoNormal("hola", ""), "hola")
        _, Extra = Obj._Nodos["P"].Llamadas[0]
        self.assertIn("MODO NORMAL", Extra)


class NodoRegistro(NodoFalso):
    def Completar(self, Mensajes, SistemaExtra=None, IgnorarPrompts=False, **_):
        self.Ignorar = IgnorarPrompts
        self.Sistema = SistemaExtra
        self.Cuerpo = Mensajes[0]["content"]
        return "ok"


class PruebasPromptPropio(unittest.TestCase):
    def _objeto(self):
        Obj = flujo.Orquestador("generacion")
        Obj._Nodos = {
            "P": NodoRegistro("P", 4, {}),
            "R1": NodoRegistro("R1", 2, {}),
            "C": NodoRegistro("C", 1, {}),
        }
        Obj._SoloP = False
        return Obj

    def test_prompt_de_fabrica_se_ignora(self):
        Obj = self._objeto()
        Obj._Nodos["P"].Prompts = [biblioteca.PromptRol("P")]
        Obj._Llamar("P", "BORRADOR", Obj._Cuerpo("P", "BORRADOR", "hola", []))
        self.assertTrue(Obj._Nodos["P"].Ignorar)
        self.assertIn("REGLAS", Obj._Nodos["P"].Sistema)

    def test_prompt_editado_se_respeta(self):
        Obj = self._objeto()
        Obj._Nodos["P"].Prompts = ["MI PROMPT PROPIO" + chr(10) + "x " * 10]
        Obj._Llamar("P", "BORRADOR", Obj._Cuerpo("P", "BORRADOR", "hola", []))
        self.assertFalse(Obj._Nodos["P"].Ignorar)
        self.assertIn("MI PROMPT", Obj._Nodos["P"].Prompts[0])

    def test_prompt_propio_gigante_avisa(self):
        Obj = self._objeto()
        Obj._Nodos["P"].Prompts = ["PROMPT GIGANTE" + chr(10) + "palabra " * 8000]
        Obj._Llamar("P", "BORRADOR", Obj._Cuerpo("P", "BORRADOR", "hola", []))
        self.assertTrue(any("prompt propio" in C for C in Obj.Cambios))


class PruebasComposicion(unittest.TestCase):
    def test_ningun_nivel_se_pasa(self):
        Obj = _OrquestadorVenus()
        Grande = "palabra " * 5000
        Casos = [
            ("P", "BORRADOR", []),
            ("R1", "REVISION_1", [("ARTEFACTO: BORRADOR v1", Grande)]),
            ("C", "VERIFICAR_1", [("ARTEFACTO: BORRADOR v1", Grande),
                                  ("REVISION_R1", "y " * 4000)]),
        ]
        for Nivel in limites.niveles:
            for Rol, Paso, Piezas in Casos:
                Sistema = Obj._SistemaExtra(Rol, Nivel) or ""
                Cuerpo = Obj._Cuerpo(Rol, Paso, "petición " * 200, [], Piezas)
                Mensaje = Obj._Componer(Sistema, Cuerpo, Nivel)
                Total = (limites.contarTokens(Sistema)
                         + limites.contarTokens(Mensaje))
                self.assertLessEqual(
                    Total, limites.presupuestoDe(Nivel),
                    f"{Nivel}/{Rol}/{Paso}: {Total} tokens")


class PruebasNivelAutomatico(unittest.TestCase):
    """El nivel se deduce por proveedor y RAM, sin variables obligatorias."""

    def setUp(self):
        self._Env = {C: os.environ.pop(C, None) for C in
                     ("VENUS_NIVEL", "VENUS_NIVEL_LOCAL", "VENUS_NIVEL_API")}
        self._Ram = limites._RamGB

    def tearDown(self):
        limites._RamGB = self._Ram
        for Clave, Valor in self._Env.items():
            if Valor is not None:
                os.environ[Clave] = Valor

    @staticmethod
    def _Proveedor(BaseUrl, Tipo="api", Nivel="auto"):
        return SimpleNamespace(BaseUrl=BaseUrl, Tipo=Tipo, Nivel=Nivel)

    def test_api_de_pago_por_host(self):
        self.assertEqual(limites.nivelDeProveedor(
            self._Proveedor("https://api.deepseek.com/v1")), "apiPago")
        self.assertEqual(limites.nivelDeProveedor(
            self._Proveedor("https://api.openai.com/v1")), "apiPago")

    def test_api_gratuita_por_host(self):
        self.assertEqual(limites.nivelDeProveedor(
            self._Proveedor("https://api.groq.com/openai/v1")), "apiGratis")

    def test_local_por_ram(self):
        limites._RamGB = 8
        self.assertEqual(limites.nivelDeProveedor(
            self._Proveedor("http://localhost:11434/v1", "local")), "local8")
        limites._RamGB = 16
        self.assertEqual(limites.nivelDeProveedor(
            self._Proveedor("http://localhost:11434/v1", "local")), "local16")

    def test_nivel_explicito_manda(self):
        limites._RamGB = 16
        self.assertEqual(limites.nivelDeProveedor(
            self._Proveedor("https://api.groq.com/openai/v1", "api",
                            "apiPago")), "apiPago")
        self.assertEqual(limites.nivelDeProveedor(
            self._Proveedor("http://localhost:11434/v1", "local",
                            "local8")), "local8")

    def test_guardar_y_leer_nivel(self):
        from ia.codigo import proveedores
        proveedores.GuardarConfig(4, Nivel="apiPago")
        self.assertEqual(proveedores.LeerConfig(4).Nivel, "apiPago")
        proveedores.GuardarConfig(4, Nivel="auto")
        self.assertEqual(proveedores.LeerConfig(4).Nivel, "auto")

    def test_serie_si_un_rol_es_local(self):
        Orden = []

        class NodoSerie(NodoFalso):
            def Completar(self, *A, **K):
                Orden.append("in-" + self.Rol)
                import time as _t
                _t.sleep(0.01)
                Orden.append("out-" + self.Rol)
                return "ok"

        Obj = flujo.Orquestador("venus")
        Obj._Nodos = {"P": NodoSerie("P", 4, {}),
                      "R1": NodoSerie("R1", 2, {})}
        Obj._Nodos["P"].Proveedor = SimpleNamespace(
            Id=4, BaseUrl="https://api.deepseek.com/v1", Tipo="api",
            Nivel="auto")
        Obj._Nodos["R1"].Proveedor = SimpleNamespace(
            Id=2, BaseUrl="http://localhost:11434/v1", Tipo="local",
            Nivel="auto")
        limites._RamGB = 16
        Obj._ParaleloPasos([("P", "AMPLIAR", []),
                            ("R1", "REVISION_1", [])], "texto", "")
        self.assertEqual(Orden, ["in-P", "out-P", "in-R1", "out-R1"])


class PruebasStreaming(unittest.TestCase):
    def _nodo(self):
        from ia.codigo import ai, proveedores
        Proveedor = proveedores.Proveedor(
            Id=4, Rol="P", Nombre="Venus",
            BaseUrl="https://api.deepseek.com/v1", ApiKey="k",
            Modelo="deepseek-flash")
        Nodo = ai.NodoIA(Proveedor)
        Nodo.Prompts = []
        return Nodo

    def test_orden_de_prompts_estable(self):
        Nodo = self._nodo()
        Nodo.Prompts = ["A", "B"]
        Nodo.Turno = 0
        self.assertEqual([M["content"] for M in Nodo.MensajesSistema()],
                         ["A", "B"])
        Nodo.Turno = 1
        self.assertEqual([M["content"] for M in Nodo.MensajesSistema()],
                         ["A", "B"])

    def test_streaming_filtra_think(self):
        Nodo = self._nodo()

        class Delta:
            def __init__(self, Texto):
                self.content = Texto
                self.reasoning_content = "no debe verse"

        class Eleccion:
            def __init__(self, Texto, Fin=None):
                self.delta = Delta(Texto)
                self.finish_reason = Fin

        class Trozo:
            def __init__(self, Texto, Fin=None):
                self.choices = [Eleccion(Texto, Fin)]

        class Completions:
            def create(self, **Opciones):
                self.Opciones = Opciones
                return iter([Trozo("Hola"), Trozo(" <thi"),
                             Trozo("nk>oculto</think>mun"),
                             Trozo("do", "stop")])

        class Cliente:
            chat = SimpleNamespace(completions=Completions())

        Nodo.ClienteActivo = Cliente()
        Fragmentos = []
        Texto = Nodo.Completar(
            [{"role": "user", "content": "hola"}], IgnorarPrompts=True,
            AlFragmento=Fragmentos.append)
        self.assertEqual("".join(Fragmentos), "Hola mundo")
        self.assertIn("oculto", Texto)

    def test_retry_after(self):
        from ia.codigo import ai

        class Error:
            response = SimpleNamespace(headers={"retry-after": "7"})

        self.assertEqual(ai.NodoIA._EsperaRetryAfter(Error()), 7.0)
        Error.response.headers = {"retry-after": "999"}
        self.assertEqual(ai.NodoIA._EsperaRetryAfter(Error()), 60.0)
        Error.response.headers = {}
        self.assertIsNone(ai.NodoIA._EsperaRetryAfter(Error()))


class PruebasPrecalentado(unittest.TestCase):
    def test_precalienta_solo_si_es_local(self):
        from ia.codigo import precalentar, proveedores, ai

        class Nodo:
            Llamadas = 0

            def __init__(self, Proveedor):
                pass

            def Completar(self, *A, **K):
                Nodo.Llamadas += 1
                return "ok"

        Originales = (proveedores.CargarTodas, ai.NodoIA)
        proveedores.CargarTodas = lambda ParaUso=False: [
            SimpleNamespace(Rol="P", Tipo="local", Modelo="m",
                            Lista=lambda: True)]
        ai.NodoIA = Nodo
        try:
            self.assertTrue(precalentar.PrecalentarP())
        finally:
            proveedores.CargarTodas, ai.NodoIA = Originales
        self.assertEqual(Nodo.Llamadas, 1)

    def test_no_precalienta_una_api(self):
        from ia.codigo import precalentar, proveedores

        Original = proveedores.CargarTodas
        proveedores.CargarTodas = lambda ParaUso=False: [
            SimpleNamespace(Rol="P", Tipo="api", Modelo="m",
                            Lista=lambda: True)]
        try:
            self.assertFalse(precalentar.PrecalentarP())
        finally:
            proveedores.CargarTodas = Original

    def test_presupuesto_local16(self):
        self.assertEqual(limites.presupuestoDe("local16"), 600)


class PruebasInterfaz(unittest.TestCase):
    """Comprobaciones estáticas de la UI (sin abrir ventanas)."""

    def test_chip_ia_y_control(self):
        import inspect
        from venus.ui.consola_cabecera import CompositorConsola
        Firma = inspect.signature(CompositorConsola.__init__)
        self.assertIn("AlMenuIA", Firma.parameters)
        self.assertTrue(hasattr(CompositorConsola, "_IA"))
        self.assertTrue(hasattr(CompositorConsola, "control"))

    def test_ajustes_separa_config_y_perfiles(self):
        from venus.ui.settings import VentanaAjustes

        class Falso:
            pass

        Ajustes = VentanaAjustes(Falso(), Falso(), Falso(),
                                 AbrirConfig="config",
                                 AbrirPerfiles="perfiles")
        self.assertEqual(Ajustes.AbrirConfig, "config")
        self.assertEqual(Ajustes.AbrirPerfiles, "perfiles")

    def test_chat_tiene_pedir_control(self):
        from venus.ui.chat import VentanaMemoriza
        self.assertTrue(hasattr(VentanaMemoriza, "_PedirControl"))
        self.assertTrue(hasattr(VentanaMemoriza, "_AbrirMenuChipIA"))
        self.assertTrue(hasattr(VentanaMemoriza, "_MostrarMenuIA"))


class PruebasAgentes(unittest.TestCase):
    """Regresión: los agentes deben poder instanciarse sin claves reales."""

    class NodoFalso:
        def __init__(self, Proveedor):
            self.Proveedor = Proveedor
            self.Prompts = []

    def _proveedores(self):
        return [SimpleNamespace(Rol="P", Id=4, BaseUrl="http://localhost:11434/v1",
                                Tipo="local", Lista=lambda: True)]

    def test_agente_venus_inicia(self):
        from ia.codigo import agente_venus
        Originales = (agente_venus.CargarTodas, agente_venus.NodoIA)
        agente_venus.CargarTodas = lambda ParaUso=False: self._proveedores()
        agente_venus.NodoIA = self.NodoFalso
        try:
            Agente = agente_venus.AgenteVenus()
        finally:
            agente_venus.CargarTodas, agente_venus.NodoIA = Originales
        self.assertIsNotNone(Agente.NodoP)
        self.assertIn(Agente.Nivel, ("local8", "local16"))
        self.assertTrue(Agente.InstruccionesPrompt)
        self.assertFalse(Agente.IgnorarPropio)

    def test_agente_venus_responde(self):
        from ia.codigo import agente_venus
        Originales = (agente_venus.CargarTodas, agente_venus.NodoIA,
                      agente_venus.control.CapturarPantalla)

        class NodoJson(self.NodoFalso):
            def Completar(self, Mensajes, SistemaExtra=None,
                          IgnorarPrompts=False, **_):
                return '{"accion":"responder","texto":"hola"}'

        agente_venus.CargarTodas = lambda ParaUso=False: self._proveedores()
        agente_venus.NodoIA = NodoJson
        agente_venus.control.CapturarPantalla = lambda Padre=None: {
            "b64": "", "ancho": 100, "alto": 100,
            "pantalla_ancho": 100, "pantalla_alto": 100}
        try:
            Agente = agente_venus.AgenteVenus()
            Salida = Agente.Ejecutar("di hola")
        finally:
            (agente_venus.CargarTodas, agente_venus.NodoIA,
             agente_venus.control.CapturarPantalla) = Originales
        self.assertEqual(Salida, "hola")

    def test_terminal_sin_confirmacion_en_venus(self):
        from ia.codigo import agente_venus
        Originales = (agente_venus.CargarTodas, agente_venus.NodoIA,
                      agente_venus.control.CapturarPantalla,
                      agente_venus.control.EjecutarAccion)
        Acciones = []
        Confirmaciones = []

        class NodoSecuencia(self.NodoFalso):
            def __init__(self, Proveedor):
                super().__init__(Proveedor)
                self.Paso = 0

            def Completar(self, *Args, **Claves):
                self.Paso += 1
                if self.Paso == 1:
                    return ('{"accion":"actuar","resumen":"echo",'
                            '"acciones":[{"tipo":"terminal","comando":"echo hola"}]}')
                return '{"accion":"responder","texto":"hecho"}'

        agente_venus.CargarTodas = lambda ParaUso=False: self._proveedores()
        agente_venus.NodoIA = NodoSecuencia
        agente_venus.control.CapturarPantalla = lambda Padre=None: {
            "b64": "", "ancho": 100, "alto": 100,
            "pantalla_ancho": 100, "pantalla_alto": 100}
        agente_venus.control.EjecutarAccion = (
            lambda Accion, Captura: Acciones.append(Accion) or "OK")
        try:
            Agente = agente_venus.AgenteVenus(
                Terminal=True,
                Confirmar=lambda *A: Confirmaciones.append(A) or True)
            Salida = Agente.Ejecutar("ejecuta echo")
        finally:
            (agente_venus.CargarTodas, agente_venus.NodoIA,
             agente_venus.control.CapturarPantalla,
             agente_venus.control.EjecutarAccion) = Originales
        self.assertEqual(Salida, "hecho")
        self.assertEqual(Acciones[0]["tipo"], "terminal")
        self.assertEqual(Confirmaciones, [])

    def test_mover_usa_absoluto_en_wayland(self):
        from ia.codigo import control
        Registro = []
        Dispositivo = control.Dispositivo.__new__(control.Dispositivo)
        Dispositivo.FdAbs = 1
        Dispositivo.X = Dispositivo.Y = None
        Dispositivo.EventoAbs = lambda Tipo, Codigo, Valor: Registro.append(
            (Tipo, Codigo, Valor))
        Dispositivo.Mover(960, 540, 1920, 1080)
        self.assertEqual(Registro[0][:2], (control.EV_ABS, control.ABS_X))
        self.assertAlmostEqual(Registro[0][2] * 1920 / control.ABS_MAXIMO,
                               960, delta=2)

    def test_agente_deja_resumen_para_el_chat(self):
        from ia.codigo import agente_venus
        Originales = (agente_venus.CargarTodas, agente_venus.NodoIA,
                      agente_venus.control.CapturarPantalla)

        class NodoResponde(self.NodoFalso):
            def Completar(self, *A, **K):
                return '{"accion":"responder","texto":"listo"}'

        agente_venus.CargarTodas = lambda ParaUso=False: self._proveedores()
        agente_venus.NodoIA = NodoResponde
        agente_venus.control.CapturarPantalla = lambda Padre=None: {
            "b64": "", "ancho": 800, "alto": 600,
            "pantalla_ancho": 800, "pantalla_alto": 600}
        try:
            Agente = agente_venus.AgenteVenus()
            Salida = Agente.Ejecutar("abre el navegador")
        finally:
            (agente_venus.CargarTodas, agente_venus.NodoIA,
             agente_venus.control.CapturarPantalla) = Originales
        self.assertEqual(Salida, "listo")
        self.assertIn("Objetivo: abre el navegador", Agente.Resumen)
        self.assertIn("Acciones:", Agente.Resumen)
        self.assertIn("Resultado: listo", Agente.Resumen)

    def test_reclama_accion_si_solo_anuncia(self):
        from ia.codigo import agente_venus
        Originales = (agente_venus.CargarTodas, agente_venus.NodoIA,
                      agente_venus.control.CapturarPantalla)

        class NodoAnuncia(self.NodoFalso):
            def __init__(self, Proveedor):
                super().__init__(Proveedor)
                self.N = 0

            def Completar(self, *A, **K):
                self.N += 1
                if self.N == 1:
                    return ('{"accion":"responder","texto":'
                            '"Abriendo el navegador para acceder al editor."}')
                return '{"accion":"responder","texto":"No puedo."}'

        agente_venus.CargarTodas = lambda ParaUso=False: self._proveedores()
        agente_venus.NodoIA = NodoAnuncia
        agente_venus.control.CapturarPantalla = lambda Padre=None: {
            "b64": "", "ancho": 800, "alto": 600,
            "pantalla_ancho": 800, "pantalla_alto": 600}
        try:
            Agente = agente_venus.AgenteVenus()
            Salida = Agente.Ejecutar("abre python online")
        finally:
            (agente_venus.CargarTodas, agente_venus.NodoIA,
             agente_venus.control.CapturarPantalla) = Originales
        self.assertEqual(Salida, "No puedo.")
        self.assertGreaterEqual(Agente.NodoP.N, 2)

    def test_prompt_corto_obliga_a_actuar(self):
        Texto = biblioteca.SistemaAgente("corta")
        self.assertIn("Si te piden abrir", Texto)
        self.assertIn("responder", Texto)

    def test_agente_venus_no_lleva_la_guia_de_terminal(self):
        from ia.codigo import agente_venus
        Originales = (agente_venus.CargarTodas, agente_venus.NodoIA,
                      agente_venus.control.CapturarPantalla)
        Capturado = {}

        class NodoTexto(self.NodoFalso):
            def Completar(self, Mensajes, **Claves):
                Capturado["texto"] = Mensajes[0]["content"][0]["text"]
                return '{"accion":"responder","texto":"ok"}'

        agente_venus.CargarTodas = lambda ParaUso=False: self._proveedores()
        agente_venus.NodoIA = NodoTexto
        agente_venus.control.CapturarPantalla = lambda Padre=None: {
            "b64": "", "ancho": 800, "alto": 600,
            "pantalla_ancho": 800, "pantalla_alto": 600}
        try:
            Agente = agente_venus.AgenteVenus(Terminal=True)
            Agente.Ejecutar("abre visual studio code")
        finally:
            (agente_venus.CargarTodas, agente_venus.NodoIA,
             agente_venus.control.CapturarPantalla) = Originales
        Texto = Capturado["texto"]
        self.assertIn("[SISTEMA OPERATIVO", Texto)
        self.assertNotIn("MANEJO DE ARCHIVOS EN LINUX", Texto)
        self.assertLess(limites.contarTokens(Texto), 1600)

    def test_navegador_sin_confirmacion(self):
        from ia.codigo import agente_venus
        Originales = (agente_venus.CargarTodas, agente_venus.NodoIA,
                      agente_venus.webbrowser.open, agente_venus.time.sleep)
        Abiertas, Confirmaciones = [], []
        agente_venus.CargarTodas = lambda ParaUso=False: self._proveedores()
        agente_venus.NodoIA = self.NodoFalso
        agente_venus.webbrowser.open = lambda Url: Abiertas.append(Url)
        agente_venus.time.sleep = lambda *A: None
        try:
            Agente = agente_venus.AgenteVenus(
                Confirmar=lambda *A: Confirmaciones.append(A))
            Resultado = Agente._AbrirNavegador("https://gemini.google.com/app")
            Rechazo = Agente._AbrirNavegador("file:///etc/passwd")
        finally:
            (agente_venus.CargarTodas, agente_venus.NodoIA,
             agente_venus.webbrowser.open, agente_venus.time.sleep) = Originales
        self.assertEqual(Abiertas, ["https://gemini.google.com/app"])
        self.assertEqual(Confirmaciones, [])
        self.assertIn("Navegador abierto", Resultado)
        self.assertIn("URL no válida", Rechazo)

    def test_mover_sobre_venus_permitido(self):
        from ia.codigo import control

        class DispositivoFalso:
            def Mover(self, *Argumentos):
                self.Movido = Argumentos

            def Click(self, *Argumentos):
                self.Clickado = True

        Original = control.Dispositivo
        control.Dispositivo = type(
            "Falso", (), {"Obtener": classmethod(lambda Cls: DispositivoFalso())})
        control.ZonasProtegidas = [(0, 0, 200, 200)]
        Captura = {"ancho": 800, "alto": 600,
                   "pantalla_ancho": 800, "pantalla_alto": 600}
        try:
            self.assertTrue(control.EjecutarAccion(
                {"tipo": "mover", "x": 50, "y": 50}, Captura).startswith("OK"))
            self.assertTrue(control.EjecutarAccion(
                {"tipo": "click", "x": 50, "y": 50}, Captura).startswith("BLOQUEADO"))
            self.assertTrue(control.EjecutarAccion(
                {"tipo": "click", "x": 500, "y": 500}, Captura).startswith("OK"))
        finally:
            control.Dispositivo = Original
            control.ZonasProtegidas = []

    def test_terminal_actua_y_convierte_sudo(self):
        from ia.codigo import agente_terminal
        Originales = (agente_terminal.CargarTodas, agente_terminal.NodoIA,
                      agente_terminal.control.EjecutarTerminal)
        Ejecutados = []

        class NodoSecuencia(self.NodoFalso):
            def __init__(self, Proveedor):
                super().__init__(Proveedor)
                self.Paso = 0

            def Completar(self, *A, **K):
                self.Paso += 1
                if self.Paso == 1:
                    return ('{"accion":"responder","texto":"Puedes usar '
                            'sudo ufw status y luego ejecuta el comando."}')
                if self.Paso == 2:
                    return '{"accion":"terminal","comando":"sudo ufw status"}'
                return '{"accion":"responder","texto":"Listo."}'

        agente_terminal.CargarTodas = lambda ParaUso=False: self._proveedores()
        agente_terminal.NodoIA = NodoSecuencia
        agente_terminal.control.EjecutarTerminal = (
            lambda Comando: Ejecutados.append(Comando) or "ok")
        try:
            Agente = agente_terminal.AgenteTerminal(
                Confirmar=lambda *A: True)
            Agente.Ejecutar("cierra los puertos")
        finally:
            (agente_terminal.CargarTodas, agente_terminal.NodoIA,
             agente_terminal.control.EjecutarTerminal) = Originales
        self.assertTrue(agente_terminal.PROMPT.count("pkexec") >= 1)
        self.assertIn("ss -tuln", agente_terminal.PROMPT)
        self.assertEqual(Ejecutados, ["pkexec ufw status"])

    def test_agente_terminal_inicia(self):
        from ia.codigo import agente_terminal
        Originales = (agente_terminal.CargarTodas, agente_terminal.NodoIA)
        agente_terminal.CargarTodas = lambda ParaUso=False: self._proveedores()
        agente_terminal.NodoIA = self.NodoFalso
        try:
            Agente = agente_terminal.AgenteTerminal()
        finally:
            agente_terminal.CargarTodas, agente_terminal.NodoIA = Originales
        self.assertIsNotNone(Agente.Nodo)
        self.assertIn(Agente.Nivel, ("local8", "local16"))


class PruebasPresupuesto(unittest.TestCase):
    def test_recorta_al_tope(self):
        Piezas = [("ARTEFACTO", "palabra " * 4000, 100),
                  ("HISTORIAL", "turno " * 4000, 40)]
        for Nivel in limites.niveles:
            Texto = limites.armarCuerpo("instrucción fija", Piezas, Nivel)
            self.assertLessEqual(
                limites.contarTokens(Texto) + limites.contarTokens("sistema"),
                limites.presupuestoDe(Nivel),
                f"{Nivel} se pasó del tope")

    def test_error_si_el_fijo_no_cabe(self):
        with self.assertRaises(limites.errorPresupuesto):
            limites.armarCuerpo("x " * 3000, [], "local8")

    def test_variante_por_nivel(self):
        self.assertEqual(limites.varianteDe("local8"), "corta")
        self.assertEqual(limites.varianteDe("apiGratis"), "corta")
        self.assertEqual(limites.varianteDe("apiPago"), "completa")
        Corta = biblioteca.PromptRol("P", "corta")
        Completa = biblioteca.PromptRol("P", "completa")
        self.assertLess(limites.contarTokens(Corta), limites.contarTokens(Completa))

    def test_nivel_del_proveedor(self):
        Local = SimpleNamespace(BaseUrl="http://localhost:11434/v1", Tipo="local")
        Remoto = SimpleNamespace(BaseUrl="https://api.deepseek.com/v1", Tipo="api")
        self.assertIn(limites.nivelDeProveedor(Local), ("local8", "local16"))
        self.assertIn(limites.nivelDeProveedor(Remoto), ("apiGratis", "apiPago"))

    def test_cache_de_respuestas(self):
        moduloAi._GuardarCache("clave-prueba", "respuesta")
        self.assertEqual(moduloAi._LeerCache("clave-prueba"), "respuesta")
        self.assertIsNone(moduloAi._LeerCache("no-existe"))

    def test_metricas(self):
        metricas.registrar("R1", "REVISION_1", "local8", "prompt", 
                           "[R-1] ... Clase: ERROR Severidad: alta Ubicación: x", 120)
        Resumen = metricas.resumen()
        self.assertIn("local8", Resumen)
        self.assertGreater(Resumen["local8"]["llamadas"], 0)

    def test_secuencial_en_local(self):
        Orden = []

        class NodoLocal(NodoFalso):
            def Completar(self, Mensajes, SistemaExtra=None, **_):
                Orden.append("in-" + self.Rol)
                import time as _t
                _t.sleep(0.02)
                Orden.append("out-" + self.Rol)
                return "ok"

        Obj = flujo.Orquestador("venus")
        Obj._Nodos = {
            "P": NodoLocal("P", 4, {}),
            "R1": NodoLocal("R1", 2, {}),
            "R2": NodoLocal("R2", 3, {}),
        }
        for Nodo in Obj._Nodos.values():
            Nodo.Proveedor = SimpleNamespace(Id=1, BaseUrl="http://localhost:11434/v1", Tipo="local")
        Obj._ParaleloPasos([("P", "AMPLIAR", []), ("R1", "REVISION_1", [])],
                           "texto", "")
        self.assertEqual(Orden, ["in-P", "out-P", "in-R1", "out-R1"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
