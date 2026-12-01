import tkinter as tk

from ..config import Apagado, LargoMaxNombre, NombrePredeterminado
from ..text import LimpiarNombre
from .acciones import instalar_texto
from .kit import BotonCanvas, Enlace, Lienzo, tokens
from .kit.lienzo import rect_redondeado, texto


def _Dialogo(Padre, Titulo, Pregunta, Inicial, LargoMaximo,
             TextoAceptar, TextoCancelar, EsNombre=False):
    Resultado = {"valor": None}
    V = tk.Toplevel(Padre)
    V.title(Titulo)
    V.resizable(False, False)
    V.configure(bg=tokens.Paleta()["fondo"])
    C = Lienzo(V, width=480, height=250)
    C.pack(fill=tk.BOTH, expand=True)
    Pal = tokens.Paleta()

    texto(C, 24, 20, Titulo, "titulo", Pal["texto"])
    texto(C, 24, 56, Pregunta, "cuerpo", Pal["medio"], Ancho=430)
    rect_redondeado(C, 24, 88, 456, 128, 7, Pal["superficie"],
                    Pal["bordeFuerte"], 1)
    Campo = tk.Entry(C, font=tokens.Fuente("cuerpo"), bd=0,
                     highlightthickness=0, bg=Pal["superficie"],
                     fg=Pal["texto"], insertbackground=Pal["oro"])
    C.create_window(32, 94, window=Campo, anchor="nw", width=416, height=28)
    Campo.insert(0, Inicial or "")
    Campo.select_range(0, tk.END)
    instalar_texto(Campo, Editable=True)
    if EsNombre:
        texto(C, 24, 140, f"máx. {LargoMaxNombre} letras · vacío = {NombrePredeterminado}",
              "dato", Apagado)
    else:
        texto(C, 24, 140, f"máx. {LargoMaximo} caracteres", "dato", Apagado)

    def Aceptar(_Evento=None):
        Valor = Campo.get().strip()
        if EsNombre:
            Resultado["valor"] = LimpiarNombre(Valor)
        else:
            if not Valor:
                return "break"
            Resultado["valor"] = Valor[:LargoMaximo]
        V.destroy()
        return "break"

    def Cancelar(_Evento=None):
        V.destroy()
        return "break"

    BotonCanvas(C, TextoAceptar, 318, 174, 138, 38, Aceptar,
                Variante="primario", ConFlecha=True)
    Enlace(C, TextoCancelar, 222, 188, Cancelar, Rol="pequeno",
           Color=Pal["medio"], ColorHover=Pal["texto"], ColorLinea=Pal["oro"])
    Campo.bind("<Return>", Aceptar)
    V.bind("<Escape>", Cancelar)
    V.protocol("WM_DELETE_WINDOW", Cancelar)
    try:
        if Padre.winfo_viewable():
            V.transient(Padre)
    except tk.TclError:
        pass
    C.focus_set()
    try:
        V.grab_set()
    except tk.TclError:
        pass
    V.update_idletasks()
    V.deiconify()
    V.lift()
    Campo.focus_force()
    V.update()
    X = (V.winfo_screenwidth() - V.winfo_reqwidth()) // 2
    Y = (V.winfo_screenheight() - V.winfo_reqheight()) // 3
    V.geometry(f"+{max(X, 0)}+{max(Y, 0)}")
    Padre.wait_window(V)
    return Resultado["valor"]


def PedirNombreDialogo(VentanaPadre, Titulo, Pregunta, Inicial="",
                       TextoAceptar="[ Entrar ]", TextoCancelar="[ Omitir ]"):
    return _Dialogo(VentanaPadre, Titulo, Pregunta, Inicial, LargoMaxNombre,
                    TextoAceptar, TextoCancelar, EsNombre=True)


def PedirTextoDialogo(VentanaPadre, Titulo, Pregunta, Inicial="", LargoMaximo=60,
                      TextoAceptar="Guardar", TextoCancelar="Cancelar"):
    return _Dialogo(VentanaPadre, Titulo, Pregunta, Inicial, LargoMaximo,
                    TextoAceptar, TextoCancelar, EsNombre=False)
