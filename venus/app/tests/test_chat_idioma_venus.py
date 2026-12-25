"""El menú de inglés/español no se desactiva al cambiar a Venus."""
from venus.ui.chat import VentanaMemoriza


class BaseFalsa:
    def __init__(self):
        self.Ajustes = []

    def GuardarAjuste(self, Clave, Valor):
        self.Ajustes.append((Clave, Valor))


def _Instancia():
    Inst = VentanaMemoriza.__new__(VentanaMemoriza)
    Inst.Modo = "normal"
    Inst.ProfeIngles = True
    Inst.NivelIngles = 2
    Inst.BaseDatos = BaseFalsa()
    Inst._PEnWeb = lambda: False
    Inst._ModosPermitidos = lambda: {
        "normal": True, "profesor": True, "generacion": True, "venus": True}
    Inst._PintarBotonModo = lambda: None
    return Inst


def test_cambiar_a_venus_conserva_el_idioma():
    Inst = _Instancia()
    Inst.AlternarModo("venus")
    assert Inst.Modo == "venus"
    assert Inst.ProfeIngles is True
    assert ("modo_ia", "venus") in Inst.BaseDatos.Ajustes
    assert not any("modo_profesor_ingles" == C for C, _V in Inst.BaseDatos.Ajustes)


def test_texto_de_modo_muestra_ingles_en_venus():
    Inst = _Instancia()
    Inst.Modo = "venus"
    assert "Inglés N2" in Inst._TextoModo()
