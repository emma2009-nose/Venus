"""Tests del motor de prompts (catálogo, compositor, asignador, watcher)."""
from types import SimpleNamespace

from ia.codigo.promptos import asignador, catalogo, compositor, watcher


class Nodo:
    def __init__(self, Rol="P", Respuesta=None):
        self.Proveedor = SimpleNamespace(
            Rol=Rol, Modelo="deepseek-chat", Tipo="api",
            SitioWeb="", NavegadorWeb="")
        self.Respuesta = Respuesta

    def Completar(self, *A, **K):
        if isinstance(self.Respuesta, Exception):
            raise self.Respuesta
        return self.Respuesta


def test_catalogo_tiene_los_tres_modos():
    Datos = catalogo.Cargar()
    assert {"normal", "profesor", "venus"} <= set(Datos["modos"])


def test_catalogo_resuelve_variantes_y_plano():
    assert catalogo.Leer("Venus/P/P/venus", "corta")
    assert catalogo.Leer("Venus/P/P/venus")  # plano
    assert catalogo.RutaDe("no/existe") is None


def test_sistema_compone_base_rol_y_modo():
    Texto = compositor.Sistema("P", "venus")
    assert "REGLAS BASE" in Texto
    assert "VENUS" in Texto.upper()
    assert len(Texto) > 800


def test_capas_ordenadas_por_prioridad():
    Capas = compositor.Capas("P", "venus", Instrucciones="sé breve")
    Prioridades = [C["prioridad"] for C in Capas]
    assert Prioridades == sorted(Prioridades, reverse=True)
    Ids = [C["id"] for C in Capas]
    assert Ids[0] == "base"
    assert "instrucciones" in Ids


def test_instrucciones_van_rotuladas_y_no_como_ordenes():
    Capas = compositor.Capas("P", "normal", Instrucciones="usa viñetas")
    Capa = next(C for C in Capas if C["id"] == "instrucciones")
    assert "NO ÓRDENES" in Capa["texto"]
    assert "usa viñetas" in Capa["texto"]


def test_variante_corta_es_mas_corta():
    Corta = compositor.Sistema("P", "venus", Variante="corta")
    Completa = compositor.Sistema("P", "venus", Variante="completa")
    assert len(Corta) < len(Completa)


def test_recorte_nunca_quita_base_rol_modo():
    Capas = compositor.Capas("P", "venus", Instrucciones="x" * 2000)
    Recortadas = compositor.Recortar(Capas, 800)
    Ids = [C["id"] for C in Recortadas]
    assert "base" in Ids and "rol" in Ids and "modo" in Ids


def test_asignador_usa_json_valido():
    NodoP = Nodo("P", '{"variantes":{"P":"completa","R1":"corta"}}')
    Reparto = asignador.Repartir({"P": NodoP}, "normal", "apiGratis")
    assert Reparto["P"] == "completa"
    assert Reparto["R1"] == "corta"


def test_asignador_cae_al_fallback_si_falla():
    NodoP = Nodo("P", RuntimeError("sin red"))
    Reparto = asignador.Repartir({"P": NodoP}, "normal", "local8")
    assert Reparto["P"] == "corta"


def test_watcher_detecta_cambios(tmp_path):
    Archivo = tmp_path / "a.txt"
    Archivo.write_text("hola", encoding="utf-8")
    Antes = watcher._Foto(tmp_path)
    Archivo.write_text("hola2", encoding="utf-8")
    import os
    os.utime(Archivo, (Archivo.stat().st_atime, Archivo.stat().st_mtime + 5))
    Despues = watcher._Foto(tmp_path)
    assert Antes != Despues

