"""El chat web de una IA extra se guarda en su Id real."""
import ia.codigo.proveedores as P


def _Proveedor(Id, Rol="P", Tipo="web", ChatWeb="",
               Sitio="https://gemini.google.com"):
    return P.Proveedor(
        Id=Id, Rol=Rol, Nombre=f"IA {Id}", Tipo=Tipo, ChatWeb=ChatWeb,
        SitioWeb=Sitio, BaseUrl="https://api.example.com",
        ApiKey="x", Modelo="m")


def test_ia_extra_conserva_idconfig(monkeypatch):
    Principal = _Proveedor(4, ChatWeb="3")
    Extra = _Proveedor(5, ChatWeb="chat-extra")
    Otros = [_Proveedor(I, Rol="C", Tipo="api", ChatWeb="")
             for I in (1, 2, 3, 6, 7)]
    monkeypatch.setattr(P, "Ids", list(range(1, 8)))
    monkeypatch.setattr(P, "LeerConfig", lambda I: {
        4: Principal, 5: Extra}.get(I, next(
            (O for O in Otros if O.Id == I), _Proveedor(I, Rol="C"))))

    class DB:
        def LeerAjuste(self, Nombre):
            return "5" if Nombre == "ia_activa" else ""

    monkeypatch.setattr("venus.database.BaseDatos", DB)
    Efectivos = P.CargarTodas(ParaUso=True)
    Efectiva = next(E for E in Efectivos if E.Rol == "P")
    assert Efectiva.Id == 4
    assert Efectiva.IdConfig == 5
    assert Efectiva.ChatWeb == "chat-extra"


def test_pedir_nombre_guarda_en_idconfig(monkeypatch):
    import ia.codigo.proveedores as P
    import venus.ui.chat as ChatUI
    import venus.ui.chats_web as ChatsWeb

    Guardados = []

    class Dialogo:
        def __init__(self, Padre, Sitio):
            self.Sitio = Sitio
        def Mostrar(self):
            return "chat-extra"

    monkeypatch.setattr(ChatsWeb, "DialogoNombreChat", Dialogo)
    monkeypatch.setattr(P, "GuardarConfig",
                        lambda Id, **K: Guardados.append((Id, K)))

    Proveedor = P.Proveedor(
        Id=4, Rol="P", Nombre="IA 2", Tipo="web",
        ChatWeb="", SitioWeb="https://chat.deepseek.com")
    Proveedor.IdConfig = 5
    Falso = type("F", (), {"VentanaMemoriza": None})()
    assert ChatUI.VentanaMemoriza._PedirNombreChat(Falso, Proveedor) is True
    assert Guardados == [(5, {"ChatWeb": "chat-extra"})]
