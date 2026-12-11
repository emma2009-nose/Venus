"""Persistencia del botón «memoria» por conversación."""
from venus.ui.chat import VentanaMemoriza


class _BdFalsa:
    def __init__(self):
        self.Datos = {}

    def GuardarAjuste(self, Clave, Valor):
        self.Datos[Clave] = Valor

    def LeerAjuste(self, Clave):
        return self.Datos.get(Clave)


def test_persistir_memoria_por_conversacion():
    Inst = VentanaMemoriza.__new__(VentanaMemoriza)
    Inst.BaseDatos = _BdFalsa()
    Inst._IdConversacion = 9
    Inst.CompartirMemoria = True
    Inst._PersistirMemoria()
    assert Inst.BaseDatos.Datos["memoria_chat:9"] == "1"
    Inst.CompartirMemoria = False
    Inst._PersistirMemoria()
    assert Inst.BaseDatos.Datos["memoria_chat:9"] == "0"


def test_sin_conversacion_no_guarda():
    Inst = VentanaMemoriza.__new__(VentanaMemoriza)
    Inst.BaseDatos = _BdFalsa()
    Inst._IdConversacion = None
    Inst.CompartirMemoria = True
    Inst._PersistirMemoria()
    assert Inst.BaseDatos.Datos == {}
