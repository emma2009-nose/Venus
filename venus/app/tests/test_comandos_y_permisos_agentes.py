"""Comandos con caracteres especiales y permisos en los agentes reales."""
from types import SimpleNamespace

import pytest

from ia.codigo import agente_terminal as ag
from ia.codigo import agente_venus as AV
from ia.codigo import control
from ia.codigo import flujo as F


@pytest.fixture
def espacio(tmp_path, monkeypatch):
    monkeypatch.setattr(control, "EspacioTrabajo", lambda: tmp_path)
    monkeypatch.setattr(control, "InternetActiva", True)
    return tmp_path


class NodoSecuencia:
    Prompts = []
    Motor = None
    Proveedor = None

    def __init__(self, Respuestas, EsWeb):
        self.EsWeb = EsWeb
        self.Respuestas = list(Respuestas)
        self.Mensajes = []
        self.Llamadas = 0

    def Completar(self, Mensajes, **K):
        self.Mensajes.extend(Mensajes)
        self.Llamadas += 1
        if not self.Respuestas:
            raise AssertionError("El agente pidió más respuestas de las previstas")
        return self.Respuestas.pop(0)


def _Proveedor(EsWeb):
    return SimpleNamespace(
        Rol="P", Tipo="web" if EsWeb else "api", Id=1, Lista=lambda: True,
        SitioWeb="https://chat.deepseek.com" if EsWeb else "",
        BaseUrl="", Modelo="deepseek-flash", Nivel="auto")


def _Agente(monkeypatch, Respuestas, EsWeb=False, Permisos="escritura",
            Confirmar=None):
    Nodo = NodoSecuencia(Respuestas, EsWeb)
    monkeypatch.setattr(ag, "CargarTodas", lambda **K: [_Proveedor(EsWeb)])
    monkeypatch.setattr(ag, "NodoIA", lambda _P: Nodo)
    return ag.AgenteTerminal(
        Confirmar=Confirmar, Permisos=Permisos, SoloPeligrosos=True), Nodo


def _Ejecuciones(monkeypatch):
    Ejecutadas = []

    def Falso(Comando, Autorizado=False):
        Ejecutadas.append((Comando, Autorizado))
        return "hecho"

    monkeypatch.setattr(control, "EjecutarTerminal", Falso)
    return Ejecutadas


def test_agente_terminal_completo_no_confirma_fuera(monkeypatch, espacio):
    Llamadas = []
    Agente, _Nodo = _Agente(
        monkeypatch,
        ['{"accion":"terminal","comando":"rm -rf /home/emmanuel/algo"}',
         '{"accion":"responder","texto":"ok"}'],
        Permisos="completo",
        Confirmar=lambda *A, **K: Llamadas.append(A) or True)
    Ejecutadas = _Ejecuciones(monkeypatch)
    assert Agente.Ejecutar("borra la carpeta") == "ok"
    assert Llamadas == []
    assert Ejecutadas == [("rm -rf /home/emmanuel/algo", True)]


def test_agente_terminal_escritura_dentro_no_confirma(monkeypatch, espacio):
    Llamadas = []
    Agente, _Nodo = _Agente(
        monkeypatch,
        ['{"accion":"terminal","comando":"rm -rf archivo.txt"}',
         '{"accion":"responder","texto":"ok"}'],
        Permisos="escritura",
        Confirmar=lambda *A, **K: Llamadas.append(A) or True)
    Ejecutadas = _Ejecuciones(monkeypatch)
    assert Agente.Ejecutar("borra archivo.txt") == "ok"
    assert Llamadas == []
    assert Ejecutadas == [("rm -rf archivo.txt", True)]


def test_agente_terminal_escritura_fuera_pide_confirmacion(monkeypatch, espacio):
    Llamadas = []
    Agente, _Nodo = _Agente(
        monkeypatch,
        ['{"accion":"terminal","comando":"rm -f /home/emmanuel/fuera.txt"}',
         '{"accion":"responder","texto":"ok"}'],
        Permisos="escritura",
        Confirmar=lambda *A, **K: Llamadas.append(A) or True)
    Ejecutadas = _Ejecuciones(monkeypatch)
    assert Agente.Ejecutar("borra el archivo de fuera") == "ok"
    assert len(Llamadas) == 1
    assert "fuera del espacio de trabajo" in Llamadas[0][0]
    assert Ejecutadas == [("rm -f /home/emmanuel/fuera.txt", True)]


def test_agente_terminal_escritura_fuera_respeta_rechazo(monkeypatch, espacio):
    Agente, _Nodo = _Agente(
        monkeypatch,
        ['{"accion":"terminal","comando":"rm -f /home/emmanuel/fuera.txt"}'],
        Permisos="escritura",
        Confirmar=lambda *A, **K: False)
    Ejecutadas = _Ejecuciones(monkeypatch)
    assert "cancelado" in Agente.Ejecutar("borra el archivo de fuera").lower()
    assert Ejecutadas == []


@pytest.mark.parametrize("EsWeb", [False, True])
def test_agente_terminal_corrige_json_roto_en_web_y_local(
        monkeypatch, espacio, EsWeb):
    Tic = chr(96) * 3
    Comando = ('cd /home/emmanuel/Escritorio/minisearch && '
               'python3 -c "import pathlib; '
               'pathlib.Path(\'minisearch/__init__.py\').write_text('
               '\'__version__ = \\"1.0.0\\"\\n\')" && ls __init__.py')
    Respuestas = [
        ('{"accion":"terminal","comando":"cd /home/emmanuel/Escritorio/'
         'minisearch && python3 -c "import pathlib" && touch __init__.py"}'),
        "(-Venus)\n" + Tic + "bash\n" + Comando + "\n" + Tic + "\n(Venus-)",
        '{"accion":"responder","texto":"ok"}',
    ]
    Agente, Nodo = _Agente(
        monkeypatch, Respuestas, EsWeb=EsWeb, Permisos="completo")
    Ejecutadas = _Ejecuciones(monkeypatch)
    assert Agente.Ejecutar("crea el proyecto") == "ok"
    assert Nodo.Llamadas == 3
    assert Ejecutadas == [(Comando, True)]


def test_agente_terminal_web_no_ejecuta_json_sin_bloque(monkeypatch, espacio):
    Tic = chr(96) * 3
    Comando = "touch minisearch/__init__.py"
    Agente, Nodo = _Agente(
        monkeypatch,
        ['{"accion":"terminal","comando":"touch minisearch/**init**.py"}',
         "(-Venus)\n" + Tic + "bash\n" + Comando + "\n" + Tic + "\n(Venus-)",
         '{"accion":"responder","texto":"ok"}'],
        EsWeb=True, Permisos="completo")
    Ejecutadas = _Ejecuciones(monkeypatch)
    assert Agente.Ejecutar("crea __init__.py") == "ok"
    assert Nodo.Llamadas == 3
    assert Ejecutadas == [(Comando, True)]


def test_agente_terminal_web_no_toca_asteriscos_de_un_bloque(
        monkeypatch, espacio):
    Tic = chr(96) * 3
    Comando = "printf '%s\\n' '**texto**'"
    Agente, _Nodo = _Agente(
        monkeypatch,
        ["(-Venus)\n" + Tic + "bash\n" + Comando + "\n" + Tic + "\n(Venus-)",
         '{"accion":"responder","texto":"ok"}'],
        EsWeb=True, Permisos="completo")
    Ejecutadas = _Ejecuciones(monkeypatch)
    assert Agente.Ejecutar("muestra texto") == "ok"
    assert Ejecutadas == [(Comando, True)]


def test_agente_terminal_local_acepta_marcador_con_bloque(monkeypatch, espacio):
    Tic = chr(96) * 3
    Comando = ('cat > __init__.py <<\'EOF\'\n'
               'from __future__ import annotations\n'
               '__version__ = "1.0.0"\n'
               'EOF')
    Respuestas = [
        "(-Venus)\n" + Tic + "bash\n" + Comando + "\n" + Tic + "\n(Venus-)",
        '{"accion":"responder","texto":"ok"}',
    ]
    Agente, Nodo = _Agente(
        monkeypatch, Respuestas, EsWeb=False, Permisos="completo")
    Ejecutadas = _Ejecuciones(monkeypatch)
    assert Agente.Ejecutar("crea __init__.py") == "ok"
    assert Nodo.Llamadas == 2
    assert Ejecutadas == [(Comando, True)]


@pytest.mark.parametrize("EsWeb", [False, True])
def test_agente_venus_corrige_json_roto_y_ejecuta_marcador(
        monkeypatch, espacio, EsWeb):
    Tic = chr(96) * 3
    Comando = ('cd /home/emmanuel/Escritorio/minisearch && '
               'python3 -c "import pathlib; '
               'pathlib.Path(\'minisearch/__init__.py\').write_text('
               '\'__version__ = \\"1.0.0\\"\\n\')" && ls __init__.py')
    Respuestas = [
        ('{"accion":"terminal","comando":"cd /home/emmanuel/Escritorio/'
         'minisearch && python3 -c "import pathlib" && touch __init__.py"}'),
        "(-Venus)\n" + Tic + "bash\n" + Comando + "\n" + Tic + "\n(Venus-)",
        '{"accion":"responder","texto":"ok"}',
    ]
    Nodo = NodoSecuencia(Respuestas, EsWeb)
    monkeypatch.setattr(AV, "CargarTodas",
                        lambda **K: [_Proveedor(EsWeb)])
    monkeypatch.setattr(AV, "NodoIA", lambda _P: Nodo)
    Vistos = []
    monkeypatch.setattr(
        control, "EjecutarAccion",
        lambda E, C, Autorizado=False: (
            Vistos.append((E.get("comando"), Autorizado)) or "hecho"))
    Agente = AV.AgenteVenus(Terminal=True, Acceso="completo")
    assert Agente._Bucle("crea el proyecto") == "ok"
    assert Vistos == [(Comando, True)]
    assert "ACCIÓN terminal: hecho" in Nodo.Mensajes[-1]["content"][-1]["text"]


def test_agente_venus_web_no_ejecuta_json_sin_bloque(monkeypatch, espacio):
    Tic = chr(96) * 3
    Comando = "touch minisearch/__init__.py"
    Respuestas = [
        '{"accion":"terminal","comando":"touch minisearch/**init**.py"}',
        "(-Venus)\n" + Tic + "bash\n" + Comando + "\n" + Tic + "\n(Venus-)",
        '{"accion":"responder","texto":"ok"}',
    ]
    Nodo = NodoSecuencia(Respuestas, True)
    monkeypatch.setattr(AV, "CargarTodas", lambda **K: [_Proveedor(True)])
    monkeypatch.setattr(AV, "NodoIA", lambda _P: Nodo)
    Vistos = []
    monkeypatch.setattr(
        control, "EjecutarAccion",
        lambda E, C, Autorizado=False: (
            Vistos.append((E.get("comando"), Autorizado)) or "hecho"))
    Agente = AV.AgenteVenus(Terminal=True, Acceso="completo")
    assert Agente._Bucle("crea __init__.py") == "ok"
    assert Vistos == [(Comando, True)]


def test_orquestador_web_completo_ejecuta_danino_sin_confirmar(monkeypatch,
                                                              espacio):
    Llamadas = []
    O = F.Orquestador("normal", Terminal=True, Acceso="completo",
                      Confirmar=lambda *A, **K: Llamadas.append(A) or True)
    Ejecutadas = _Ejecuciones(monkeypatch)
    Texto = ("(-Venus)\n```bash\nrm -rf /home/emmanuel/algo\n```\n(Venus-)")
    Salida = O._ProcesarMarcadoresWeb(Texto)
    assert Llamadas == []
    assert Ejecutadas == [("rm -rf /home/emmanuel/algo", True)]
    assert "VENUS EJECUTÓ" in Salida


def test_orquestador_web_escritura_dentro_ejecuta_sin_confirmar(monkeypatch,
                                                               espacio):
    Llamadas = []
    O = F.Orquestador("normal", Terminal=True, Acceso="escritura",
                      Confirmar=lambda *A, **K: Llamadas.append(A) or True)
    Ejecutadas = _Ejecuciones(monkeypatch)
    Salida = O._ProcesarMarcadoresWeb(
        "(-Venus)\n```bash\nrm -f archivo.txt\n```\n(Venus-)")
    assert Llamadas == []
    assert Ejecutadas == [("rm -f archivo.txt", True)]
    assert "VENUS EJECUTÓ" in Salida


def test_orquestador_web_escritura_fuera_pide_confirmacion(monkeypatch, espacio):
    Llamadas = []
    O = F.Orquestador("normal", Terminal=True, Acceso="escritura",
                      Confirmar=lambda *A, **K: Llamadas.append(A) or True)
    Ejecutadas = _Ejecuciones(monkeypatch)
    O._ProcesarMarcadoresWeb(
        "(-Venus)\n```bash\nrm -f /home/emmanuel/fuera.txt\n```\n(Venus-)")
    assert len(Llamadas) == 1
    assert "fuera del espacio de trabajo" in Llamadas[0][0]
    assert Ejecutadas == [("rm -f /home/emmanuel/fuera.txt", True)]


def test_orquestador_web_escritura_fuera_respeta_rechazo(monkeypatch, espacio):
    O = F.Orquestador("normal", Terminal=True, Acceso="escritura",
                      Confirmar=lambda *A, **K: False)
    Ejecutadas = _Ejecuciones(monkeypatch)
    Salida = O._ProcesarMarcadoresWeb(
        "(-Venus)\n```bash\nrm -f /home/emmanuel/fuera.txt\n```\n(Venus-)")
    assert "CANCELADO" in Salida
    assert Ejecutadas == []


def test_orquestador_web_no_ejecuta_marcador_sin_bloque(monkeypatch, espacio):
    O = F.Orquestador("normal", Terminal=True, Acceso="completo")
    Ejecutadas = _Ejecuciones(monkeypatch)
    Salida = O._ProcesarMarcadoresWeb("(-Venus)rm -rf /tmp/x(Venus-)")
    assert "NO EJECUTADO" in Salida
    assert Ejecutadas == []


def test_orquestador_web_reintenta_comando_sin_bloque(monkeypatch):
    Nodo = NodoSecuencia([], True)
    Nodo.Motor = SimpleNamespace(Directo=False)
    Nodo.Respuestas = ["(-Venus)\n```bash\nls -la\n```\n(Venus-)"]
    O = F.Orquestador("normal", Terminal=True)
    Salida = O._AsegurarBloqueComandosWeb(Nodo, "(-Venus)ls -la(Venus-)", None)
    assert "```bash" in Salida
    assert Nodo.Llamadas == 1
    assert Nodo.Motor.Directo is True
    assert "bloque de código" in Nodo.Mensajes[-1]["content"]
