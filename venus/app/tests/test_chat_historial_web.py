"""Chip «historial»: en chat web abre Chats web del P efectivo."""
import venus.ui.chat as ChatUI
from venus.ui.chat import VentanaMemoriza


def _Inst(**Campos):
    Inst = VentanaMemoriza.__new__(VentanaMemoriza)
    Inst._ChatWeb = False
    Inst._ChatWebId = None
    Inst._VentanaChatsWeb = None
    Inst.CompartirMemoria = False
    for Nombre, Valor in Campos.items():
        setattr(Inst, Nombre, Valor)
    return Inst


class _Proveedor:
    def __init__(self, Tipo="web", Id=4, IdConfig=None):
        self.Rol = "P"
        self.Tipo = Tipo
        self.Id = Id
        if IdConfig is not None:
            self.IdConfig = IdConfig


def test_refrescar_chat_web_usa_ia_efectiva(monkeypatch):
    monkeypatch.setattr(ChatUI, "CargarTodas",
                        lambda ParaUso=False: [_Proveedor(Id=4, IdConfig=5)])
    Inst = _Inst()
    Inst._RefrescarChatWeb()
    assert Inst._ChatWeb is True
    assert Inst._ChatWebId == 5


def test_refrescar_no_web_limpia_id(monkeypatch):
    monkeypatch.setattr(ChatUI, "CargarTodas",
                        lambda ParaUso=False: [_Proveedor(Tipo="api", Id=4)])
    Inst = _Inst()
    Inst._RefrescarChatWeb()
    assert Inst._ChatWeb is False
    assert Inst._ChatWebId is None


def test_en_web_el_chip_abre_historial_y_no_toca_memoria():
    Inst = _Inst(_ChatWeb=True)
    Llamadas = []
    Inst._AbrirChatsWebChat = lambda: Llamadas.append("chats")
    Inst._AlternarMemoria = lambda: Llamadas.append("memoria")
    Inst._PulsarMemoriaCabecera()
    assert Llamadas == ["chats"]
    assert Inst.CompartirMemoria is False


def test_fuera_de_web_el_chip_sigue_siendo_memoria():
    Inst = _Inst(_ChatWeb=False)
    Llamadas = []
    Inst._AbrirChatsWebChat = lambda: Llamadas.append("chats")
    Inst._AlternarMemoria = lambda: Llamadas.append("memoria")
    Inst._PulsarMemoriaCabecera()
    assert Llamadas == ["memoria"]


def test_abrir_chats_web_usa_idconfig(monkeypatch):
    import venus.ui.chats_web as ChatsWeb
    Creadas = []

    class VentanaFalsa:
        def __init__(self, Padre, IdIA, AlCambiar=None):
            Creadas.append((Padre, IdIA, AlCambiar))
            self.Ventana = type("V", (), {
                "winfo_exists": lambda self: True,
                "lift": lambda self: None})()

    monkeypatch.setattr(ChatsWeb, "VentanaChatsWeb", VentanaFalsa)
    Padre = object()
    Inst = _Inst(_ChatWeb=True, _ChatWebId=5, VentanaMemoriza=Padre)
    Inst._AbrirChatsWebChat()
    assert Creadas and Creadas[0][0] is Padre
    assert Creadas[0][1] == 5
    assert callable(Creadas[0][2])


def test_ventana_viva_se_trae_al_frente(monkeypatch):
    import venus.ui.chats_web as ChatsWeb
    Levantadas = []
    Abiertas = []

    class VentanaViva:
        def __init__(self):
            self.Ventana = type("V", (), {
                "winfo_exists": lambda self: True,
                "lift": lambda self: Levantadas.append(True)})()

    monkeypatch.setattr(ChatsWeb, "VentanaChatsWeb",
                        lambda *A, **K: Abiertas.append(True))
    Inst = _Inst(_ChatWeb=True, _ChatWebId=5,
                 _VentanaChatsWeb=VentanaViva())
    Inst._AbrirChatsWebChat()
    assert Levantadas == [True]
    assert Abiertas == []
