"""Interacciones comunes a todas las ventanas de Venus.

Aporta, para cualquier widget de texto y listas:
- menú contextual (botón derecho, botón central, Ctrl+clic);
- selección arrastrando con el botón izquierdo (y con el botón derecho);
- pulsación larga (táctil) para seleccionar y abrir el menú;
- arrastrar-y-soltar interno de texto entre widgets.

Uso típico:
    from .acciones import instalar_texto
    instalar_texto(mi_texto, Editable=False)
    instalar_texto(mi_entrada, Editable=True)
"""

import tkinter as tk

from .kit import tokens

# ---------------------------------------------------------------------------
# Estado del arrastre interno de texto (un solo arrastre a la vez).
# ---------------------------------------------------------------------------
_Arrastre = {
    "activo": False,
    "texto": "",
    "origen": None,
    "candidato": False,
    "x": 0,
    "y": 0,
}

# Widgets que aceptan texto soltado (Text/Entry editables).
_Destinos = set()

# Estado de la pulsación larga, por widget.
_Estado = {}


def _Menu(Padre):
    Pal = tokens.Paleta()
    Menu = tk.Menu(
        Padre, tearoff=0, bd=0, relief="flat",
        bg=Pal["superficie"], fg=Pal["texto"],
        activebackground=Pal["oro"], activeforeground=Pal["oscuro"],
    )
    return Menu


def _Copiar(Widget):
    try:
        Widget.event_generate("<<Copy>>")
    except tk.TclError:
        pass


def _Cortar(Widget):
    try:
        Widget.event_generate("<<Cut>>")
    except tk.TclError:
        pass


def _Pegar(Widget):
    try:
        Widget.event_generate("<<Paste>>")
    except tk.TclError:
        pass


def _SeleccionarTodo(Widget):
    try:
        if isinstance(Widget, tk.Entry):
            Widget.selection_range(0, tk.END)
        else:
            Widget.event_generate("<<SelectAll>>")
    except tk.TclError:
        pass


def _Seleccion(Widget):
    """Texto seleccionado actualmente ('' si no hay)."""
    if isinstance(Widget, tk.Text):
        try:
            if Widget.tag_ranges("sel"):
                return Widget.get("sel.first", "sel.last")
        except tk.TclError:
            pass
        return ""
    try:
        if Widget.select_present():
            return Widget.selection_get()
    except tk.TclError:
        pass
    return ""


def _Mostrar(Menu, Evento):
    try:
        Menu.tk_popup(Evento.x_root, Evento.y_root)
    finally:
        try:
            Menu.grab_release()
        except tk.TclError:
            pass
    return "break"


def _MenuTexto(Widget, Editable, Leer=None):
    Menu = _Menu(Widget.winfo_toplevel())
    if Editable:
        Menu.add_command(label="Cortar", command=lambda: _Cortar(Widget))
    Menu.add_command(label="Copiar", command=lambda: _Copiar(Widget))
    if Editable:
        Menu.add_command(label="Pegar", command=lambda: _Pegar(Widget))
    Menu.add_separator()
    Menu.add_command(label="Seleccionar todo",
                     command=lambda: _SeleccionarTodo(Widget))
    if callable(Leer):
        Menu.add_command(label="Leer", command=lambda: Leer(Widget))
    return Menu


# ---------------------------------------------------------------------------
# Pulsación larga (mantener pulsado) y clic derecho + arrastre en Text.
# ---------------------------------------------------------------------------
def _CancelarLarga(Widget):
    Estado = _Estado.get(Widget)
    if not Estado:
        return
    Timer = Estado.get("timer")
    if Timer is not None:
        try:
            Widget.after_cancel(Timer)
        except tk.TclError:
            pass
    _Estado.pop(Widget, None)


def _PresionarIzq(Widget, Evento, Menu):
    _CancelarLarga(Widget)
    _Estado[Widget] = {"x": Evento.x, "y": Evento.y, "larga": False,
                       "timer": None}
    _Estado[Widget]["timer"] = Widget.after(
        600, lambda: _Larga(Widget, Evento))


def _Larga(Widget, Evento):
    Estado = _Estado.get(Widget)
    if Estado is None:
        return
    Estado["larga"] = True
    Estado["timer"] = None
    try:
        if isinstance(Widget, tk.Text):
            Inicio = Widget.index(f"@{Evento.x},{Evento.y} wordstart")
            Fin = Widget.index(f"@{Evento.x},{Evento.y} wordend")
            Widget.tag_remove("sel", "1.0", "end")
            Widget.tag_add("sel", Inicio, Fin)
        else:
            _SeleccionarTodo(Widget)
    except tk.TclError:
        pass


def _MoverIzq(Widget, Evento):
    Estado = _Estado.get(Widget)
    if Estado is None or Estado.get("larga"):
        return None
    if (abs(Evento.x - Estado["x"]) > 6
            or abs(Evento.y - Estado["y"]) > 6):
        _CancelarLarga(Widget)
    return None


def _SoltarIzq(Widget, Evento, Menu):
    Estado = _Estado.pop(Widget, None)
    if Estado is not None and Estado.get("timer") is not None:
        try:
            Widget.after_cancel(Estado["timer"])
        except tk.TclError:
            pass
    if Estado is not None and Estado.get("larga"):
        return _Mostrar(Menu, Evento)
    return None


def _IniciarDer(Widget, Evento):
    _Estado[Widget] = {"x": Evento.x, "y": Evento.y, "arrastrado": False,
                       "inicio": None}
    if isinstance(Widget, tk.Text):
        try:
            _Estado[Widget]["inicio"] = Widget.index(f"@{Evento.x},{Evento.y}")
        except tk.TclError:
            pass
    return None


def _MoverDer(Widget, Evento):
    Estado = _Estado.get(Widget)
    if Estado is None:
        return None
    if (abs(Evento.x - Estado["x"]) > 4
            or abs(Evento.y - Estado["y"]) > 4):
        Estado["arrastrado"] = True
    if Estado["arrastrado"] and isinstance(Widget, tk.Text):
        try:
            Fin = Widget.index(f"@{Evento.x},{Evento.y}")
            Widget.tag_remove("sel", "1.0", "end")
            Widget.tag_add("sel", Estado["inicio"], Fin)
        except tk.TclError:
            pass
    return "break"


def _SoltarDer(Widget, Evento, Menu):
    Estado = _Estado.pop(Widget, None)
    if Estado is None or Estado.get("arrastrado"):
        return None
    return _Mostrar(Menu, Evento)


# ---------------------------------------------------------------------------
# Arrastrar-y-soltar interno de texto.
# ---------------------------------------------------------------------------
def _RegistrarDestino(Widget):
    _Destinos.add(Widget)
    Widget.bind("<Destroy>", lambda E, W=Widget: _Destinos.discard(W),
                add="+")


def _InicioArrastreOrigen(Widget, Evento):
    if not isinstance(Widget, tk.Text):
        return None
    try:
        if not Widget.tag_ranges("sel"):
            return None
        Inicio = Widget.index("sel.first")
        Fin = Widget.index("sel.last")
        Cur = Widget.index(f"@{Evento.x},{Evento.y}")
        if (Widget.compare(Cur, ">=", Inicio)
                and Widget.compare(Cur, "<=", Fin)):
            _Arrastre["candidato"] = Widget
            _Arrastre["texto"] = Widget.get("sel.first", "sel.last")
            _Arrastre["x"] = Evento.x
            _Arrastre["y"] = Evento.y
            _Arrastre["activo"] = False
        else:
            _Arrastre["candidato"] = None
    except tk.TclError:
        pass
    return None


def _MoverArrastre(Widget, Evento):
    if (_Arrastre.get("candidato") is Widget
            and not _Arrastre.get("activo")):
        if (abs(Evento.x - _Arrastre["x"]) > 5
                or abs(Evento.y - _Arrastre["y"]) > 5):
            _Arrastre["activo"] = True
            _Arrastre["origen"] = Widget
            try:
                Widget.configure(cursor="fleur")
            except tk.TclError:
                pass
    if _Arrastre.get("activo"):
        return "break"
    return None


def _DestinoBajo(XRaiz, YRaiz):
    """Widget de destino bajo el punto (por geometría, sin depender del X)."""
    for Widget in list(_Destinos):
        try:
            if not Widget.winfo_exists() or not Widget.winfo_viewable():
                continue
            X0 = Widget.winfo_rootx()
            Y0 = Widget.winfo_rooty()
            if (X0 <= XRaiz <= X0 + Widget.winfo_width()
                    and Y0 <= YRaiz <= Y0 + Widget.winfo_height()):
                return Widget
        except tk.TclError:
            continue
    return None


def _Insertar(Destino, Evento, Texto):
    try:
        if isinstance(Destino, tk.Text):
            try:
                X = Evento.x_root - Destino.winfo_rootx()
                Y = Evento.y_root - Destino.winfo_rooty()
                Indice = Destino.index(f"@{X},{Y}")
            except tk.TclError:
                Indice = "insert"
            Destino.insert(Indice, Texto)
        else:
            Destino.insert("insert", Texto)
    except tk.TclError:
        pass


def _SoltarArrastre(Widget, Evento):
    if _Arrastre.get("activo") and _Arrastre.get("origen") is Widget:
        Texto = _Arrastre.get("texto", "")
        Destino = _DestinoBajo(Evento.x_root, Evento.y_root)
        if Destino is not None and Destino is not Widget and Texto:
            _Insertar(Destino, Evento, Texto)
        try:
            Widget.configure(cursor="")
        except tk.TclError:
            pass
        _Arrastre.update({"activo": False, "texto": "", "origen": None,
                          "candidato": None, "x": 0, "y": 0})
        return "break"
    _Arrastre["candidato"] = None
    return None


# ---------------------------------------------------------------------------
# API pública
# ---------------------------------------------------------------------------
def instalar_texto(Widget, Editable=True, Leer=None):
    """Instala menú contextual, atajos, pulsación larga, clic derecho +
    arrastre y (según el caso) arrastrar-y-soltar en un Text o Entry."""
    Menu = _MenuTexto(Widget, Editable, Leer)

    if isinstance(Widget, tk.Text):
        # En algunos textos hay tags con fondo propio; la selección debe
        # quedar por encima para que se vea.
        Pal = tokens.Paleta()
        Widget.tag_configure("sel", background=Pal["oro"],
                             foreground=Pal["oscuro"])
        Widget.tag_raise("sel")

    Widget.bind("<Button-3>", lambda E: _IniciarDer(Widget, E), add="+")
    Widget.bind("<B3-Motion>", lambda E: _MoverDer(Widget, E), add="+")
    Widget.bind("<ButtonRelease-3>",
                lambda E: _SoltarDer(Widget, E, Menu), add="+")
    Widget.bind("<Button-2>", lambda E: _Mostrar(Menu, E), add="+")
    Widget.bind("<Control-Button-1>", lambda E: _Mostrar(Menu, E), add="+")

    Widget.bind("<Button-1>", lambda E: _PresionarIzq(Widget, E, Menu),
                add="+")
    Widget.bind("<B1-Motion>", lambda E: _MoverIzq(Widget, E), add="+")
    Widget.bind("<ButtonRelease-1>",
                lambda E: _SoltarIzq(Widget, E, Menu), add="+")

    Widget.bind("<Control-a>",
                lambda E: (_SeleccionarTodo(Widget), "break")[1], add="+")
    Widget.bind("<Control-c>", lambda E: (_Copiar(Widget), "break")[1],
                add="+")
    if Editable:
        Widget.bind("<Control-x>", lambda E: (_Cortar(Widget), "break")[1],
                    add="+")
        Widget.bind("<Control-v>", lambda E: (_Pegar(Widget), "break")[1],
                    add="+")

    if Editable:
        _RegistrarDestino(Widget)
    else:
        Widget.bind("<Button-1>",
                    lambda E: _InicioArrastreOrigen(Widget, E), add="+")
        Widget.bind("<B1-Motion>",
                    lambda E: _MoverArrastre(Widget, E), add="+")
        Widget.bind("<ButtonRelease-1>",
                    lambda E: _SoltarArrastre(Widget, E), add="+")

    return Menu


def instalar_destino(Widget):
    """Registra un Text/Entry editable como destino de arrastrar-y-soltar."""
    _RegistrarDestino(Widget)


def instalar_arrastre_origen(Widget):
    """Hace que un Text/Entry permita arrastrar su selección (origen)."""
    Widget.bind("<Button-1>",
                lambda E: _InicioArrastreOrigen(Widget, E), add="+")
    Widget.bind("<B1-Motion>",
                lambda E: _MoverArrastre(Widget, E), add="+")
    Widget.bind("<ButtonRelease-1>",
                lambda E: _SoltarArrastre(Widget, E), add="+")


def instalar_listbox(Listbox, Acciones=None, Ventana=None):
    """Menú contextual para un Listbox. Acciones = lista de (etiqueta, callable
    sin argumentos); además se añade «Copiar» y «Seleccionar todo»."""
    Ventana = Ventana or Listbox.winfo_toplevel()
    Menu = _Menu(Ventana)
    Menu.add_command(label="Copiar", command=lambda: _CopiarLista(Listbox))
    for Etiqueta, Comando in (Acciones or []):
        Menu.add_command(label=Etiqueta, command=Comando)
    Menu.add_separator()
    Menu.add_command(label="Seleccionar todo",
                     command=lambda: Listbox.selection_set(0, "end"))

    def Mostrar(Evento):
        try:
            Menu.tk_popup(Evento.x_root, Evento.y_root)
        finally:
            try:
                Menu.grab_release()
            except tk.TclError:
                pass
        return "break"

    for Secuencia in ("<Button-3>", "<Button-2>", "<Control-Button-1>"):
        Listbox.bind(Secuencia, Mostrar, add="+")
    return Menu


def _CopiarLista(Listbox):
    try:
        Indices = Listbox.curselection()
        Texto = "\n".join(Listbox.get(I) for I in Indices)
    except tk.TclError:
        return
    if Texto:
        try:
            Listbox.clipboard_clear()
            Listbox.clipboard_append(Texto)
        except tk.TclError:
            pass
