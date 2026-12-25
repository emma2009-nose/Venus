"""Clasificación de tareas para elegir terminal/visión."""
from ia.codigo.tareas import ClasificarTarea


def test_terminal():
    assert ClasificarTarea("lista los archivos de mi escritorio") == "terminal"
    assert ClasificarTarea("mueve app.zip a descargas") == "terminal"


def test_visual():
    assert ClasificarTarea("mira la pantalla y pulsa el botón") == "visual"


def test_hibrida():
    assert ClasificarTarea(
        "abre Heroic game y usa el mouse para ejecutar Genshin") == "hibrida"


def test_agente_visual_usa_regla_visual(monkeypatch):
    from types import SimpleNamespace
    import ia.codigo.agente_venus as AV

    P = SimpleNamespace(
        Rol="P", Id=4, Tipo="api", Lista=lambda: True, Vision="auto",
        BaseUrl="http://localhost:11434/v1", Modelo="m",
    )
    Nodos = []
    class NodoFalso:
        EsWeb = False
        Prompts = []
        Motor = None
        Proveedor = P
        def __init__(self):
            self.Mensajes = []
        def Completar(self, Mensajes, **K):
            self.Mensajes.extend(Mensajes)
            return '{"accion":"responder","texto":"ok"}'
    def Nodo(_P):
        N = NodoFalso()
        Nodos.append(N)
        return N
    monkeypatch.setattr(AV, "CargarTodas", lambda **K: [P])
    monkeypatch.setattr(AV, "NodoIA", Nodo)
    Agente = AV.AgenteVenus(Terminal=True)
    assert Agente._Bucle("abre Heroic y usa el mouse") == "ok"
    Texto = Nodos[0].Mensajes[0]["content"][0]["text"]
    assert "TAREA VISUAL" in Texto
    assert "pedir_vision" in Texto
    assert "No hagas clics a ciegas" in Texto


def test_hibrida_usa_terminal_y_vision(monkeypatch):
    from types import SimpleNamespace
    import ia.codigo.agente_venus as AV

    P = SimpleNamespace(
        Rol="P", Id=4, Tipo="api", Lista=lambda: True, Vision="auto",
        BaseUrl="http://localhost:11434/v1", Modelo="m",
    )
    Nodos = []
    class NodoFalso:
        EsWeb = False
        Prompts = []
        Motor = None
        Proveedor = P
        def __init__(self):
            self.Mensajes = []
        def Completar(self, Mensajes, **K):
            self.Mensajes.extend(Mensajes)
            return '{"accion":"responder","texto":"ok"}'
    def Nodo(_P):
        N = NodoFalso()
        Nodos.append(N)
        return N
    monkeypatch.setattr(AV, "CargarTodas", lambda **K: [P])
    monkeypatch.setattr(AV, "NodoIA", Nodo)
    Agente = AV.AgenteVenus(Terminal=True)
    assert Agente._Bucle("abre Heroic y ejecuta Genshin con el mouse") == "ok"
    Texto = Nodos[0].Mensajes[0]["content"][0]["text"]
    assert "TAREA HÍBRIDA" in Texto
    assert "terminal para abrir" in Texto.lower()


def test_usa_la_vision_es_visual():
    assert ClasificarTarea("usa la visión") == "visual"
    assert ClasificarTarea("usa la vision") == "visual"


def test_detecta_intencion_de_investigacion():
    from ia.codigo.tareas import EsTareaInvestigacion
    assert EsTareaInvestigacion(
        "Investiga fuentes confiables sobre la energía solar")
    assert EsTareaInvestigacion(
        "Busca información reciente sobre el precio del cobre")
    assert EsTareaInvestigacion(
        "Necesito un informe de mercado con citas y bibliografía")
    assert EsTareaInvestigacion(
        "¿Qué se sabe de los avances recientes en baterías?")


def test_no_confunde_un_busqueda_de_archivos_con_investigacion():
    from ia.codigo.tareas import EsTareaInvestigacion
    assert not EsTareaInvestigacion("Explica la diferencia entre lista y tupla")
    assert not EsTareaInvestigacion("Busca el archivo en mi escritorio")
    assert not EsTareaInvestigacion("Planifica tres sesiones de estudio")
    assert not EsTareaInvestigacion("Escribe un correo pidiendo una prórroga")
    assert not EsTareaInvestigacion("Dame tres ventajas de usar Git")
