"""Tests del presupuesto de tokens (``ia/codigo/limites.py``).

Todo es puro: ni red, ni modelos, ni base de datos. Se prueba justo lo que
decide qué texto ve el modelo cuando no cabe todo, así que un cambio aquí
se nota en todas las llamadas del pipeline.
"""
import pytest

from ia.codigo import limites


class ProveedorFalso:
    """Proveedor mínimo: solo lo que mira ``nivelDeProveedor()``."""

    def __init__(self, Nivel="auto", Tipo="api",
                 BaseUrl="https://api.ejemplo.com"):
        self.Nivel = Nivel
        self.Tipo = Tipo
        self.BaseUrl = BaseUrl


# --------------------------------------------------------------- conteo


def test_texto_vacio_no_cuesta_tokens():
    assert limites.contarTokens("") == 0
    assert limites.contarTokens(None) == 0


def test_texto_no_vacio_cuesta_al_menos_uno():
    assert limites.contarTokens("hola") >= 1
    assert limites.contarTokens("hola mundo") >= 2


def test_respaldo_sin_tiktoken(monkeypatch):
    """Sin tiktoken se cuenta 4 caracteres por token."""
    monkeypatch.setattr(limites, "_Encoder", None)
    monkeypatch.setattr(limites, "_EncoderProbado", True)
    assert limites.contarTokens("a" * 400) == 100


# --------------------------------------------------------------- recorte


def test_texto_corto_no_se_toca():
    Texto = "una frase corta"
    assert limites.recortarATokens(Texto, 100) == Texto


@pytest.mark.parametrize("tokens", [1, 2, 5, 20, 100])
def test_el_recorte_respeta_el_tope(tokens):
    Texto = "palabra " * 500
    Recorte = limites.recortarATokens(Texto, tokens)
    assert limites.contarTokens(Recorte) <= tokens


def test_recorte_conserva_el_inicio():
    Recorte = limites.recortarATokens("INICIO " + "relleno " * 400, 30)
    assert Recorte.startswith("INICIO")
    assert Recorte.endswith("[…recortado…]")


def test_recorte_conserva_el_final():
    Recorte = limites.recortarATokens(
        "relleno " * 400 + " FINAL", 30, conservar="final")
    assert Recorte.startswith("[…recortado…]")
    assert Recorte.endswith("FINAL")


@pytest.mark.parametrize("tokens", [0, -1])
def test_sin_presupuesto_no_hay_texto(tokens):
    assert limites.recortarATokens("algo", tokens) == ""


# --------------------------------------------------------- armarCuerpo


def test_respeta_el_orden_original_de_las_piezas():
    Piezas = [("BAJA", "texto baja", 10), ("ALTA", "texto alta", 90)]
    Salida = limites.armarCuerpo("FIJO", Piezas, "apiPago")
    assert Salida.startswith("FIJO")
    assert Salida.index("[BAJA]") < Salida.index("[ALTA]")


def test_la_prioridad_decide_quien_entra(monkeypatch):
    # Sin espacios finales: armarCuerpo() hace strip() de cada pieza.
    Alta = ("ALTA " + "uno dos tres " * 20).strip()
    Baja = ("BAJA " + "cuatro cinco seis " * 20).strip()
    Necesario = (limites.contarTokens("[ALTA]\n" + Alta)
                 + limites.contarTokens("[BAJA]\n" + Baja))
    # Tope cuatro tokens por debajo de lo que necesitan las dos piezas.
    monkeypatch.setenv("VENUS_TOPE_LOCAL8", str(Necesario + 4))

    Salida = limites.armarCuerpo(
        "", [("ALTA", Alta, 90), ("BAJA", Baja, 10)], "local8")

    assert Alta in Salida
    assert Baja not in Salida


def test_nunca_pasa_del_presupuesto():
    Piezas = [("A", "texto " * 200, 90), ("B", "mas texto " * 200, 50)]
    Salida = limites.armarCuerpo("fijo", Piezas, "apiGratis")
    assert limites.contarTokens(Salida) <= limites.presupuestoDe("apiGratis")


def test_piezas_vacias_no_gastan_presupuesto():
    Salida = limites.armarCuerpo(
        "", [("A", "", 90), ("B", "   ", 90), ("C", "real", 10)], "apiPago")
    assert "[A]" not in Salida and "[B]" not in Salida
    assert "[C]\nreal" in Salida


def test_fijo_demasiado_grande_avisa(monkeypatch):
    monkeypatch.setenv("VENUS_TOPE_LOCAL8", "40")
    with pytest.raises(limites.errorPresupuesto):
        limites.armarCuerpo("palabra " * 100, [], "local8")


def test_nivel_desconocido_usa_el_mas_pequeno():
    assert limites.presupuestoDe("inexistente") == limites.presupuestoDe("local8")


# -------------------------------------------------------------- niveles


def test_variante_por_nivel():
    assert limites.varianteDe("apiPago") == "completa"
    assert limites.varianteDe("apiGratis") == "corta"
    assert limites.varianteDe("local8") == "corta"
    # La web se trata como nivel gratuito: mismo presupuesto y misma variante.
    assert limites.varianteDe("web") == "corta"


def test_es_local():
    assert limites.esLocal("local8")
    assert limites.esLocal("local16")
    assert not limites.esLocal("apiGratis")
    assert not limites.esLocal("web")


def test_turnos_de_historial():
    assert limites.turnosHistorial("local8") < limites.turnosHistorial("apiPago")
    assert limites.turnosHistorial("inexistente") == 4


def test_tope_por_entorno(monkeypatch):
    monkeypatch.setenv("VENUS_TOPE_APIPAGO", "5000")
    assert limites.ajustarTope("apiPago", 32000) == 5000
    monkeypatch.setenv("VENUS_TOPE_APIPAGO", "no-es-un-numero")
    assert limites.ajustarTope("apiPago", 32000) == 32000


# -------------------------------------------------- nivel del proveedor


def test_nivel_explicito_manda():
    assert limites.nivelDeProveedor(ProveedorFalso(Nivel="apiGratis")) == "apiGratis"
    assert limites.nivelDeProveedor(ProveedorFalso(Nivel="local8")) == "local8"


def test_la_web_tiene_su_propio_nivel():
    assert limites.nivelDeProveedor(ProveedorFalso(Tipo="web")) == "web"


def test_host_de_pago_conocido():
    Proveedor = ProveedorFalso(BaseUrl="https://api.deepseek.com/v1")
    assert limites.nivelDeProveedor(Proveedor) == "apiPago"


def test_api_desconocida_es_gratuita():
    Proveedor = ProveedorFalso(BaseUrl="https://api.rara.example/v1")
    assert limites.nivelDeProveedor(Proveedor) == "apiGratis"


@pytest.mark.parametrize("ram,esperado", [(8, "local8"), (32, "local16")])
def test_local_por_ram(monkeypatch, ram, esperado):
    monkeypatch.setattr(limites, "ramGB", lambda: ram)
    Proveedor = ProveedorFalso(Tipo="local", BaseUrl="http://localhost:11434")
    assert limites.nivelDeProveedor(Proveedor) == esperado


def test_nivel_forzado_por_entorno(monkeypatch):
    monkeypatch.setenv("VENUS_NIVEL", "apiPago")
    assert limites.nivelDeProveedor(ProveedorFalso()) == "apiPago"


def test_nivel_local_forzado_por_entorno(monkeypatch):
    monkeypatch.setenv("VENUS_NIVEL_LOCAL", "local8")
    monkeypatch.setattr(limites, "ramGB", lambda: 64)
    Proveedor = ProveedorFalso(Tipo="local", BaseUrl="http://localhost:11434")
    assert limites.nivelDeProveedor(Proveedor) == "local8"
