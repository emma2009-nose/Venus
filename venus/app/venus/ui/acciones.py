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

import logging
import tkinter as tk

from .kit import tokens
from .kit.lienzo import linea, rect_redondeado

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


def _Mostrar(Items, Widget, Evento):
    MenuContexto(Widget.winfo_toplevel(), Items,
                 Evento.x_root, Evento.y_root)
    return "break"


def _MenuTexto(Widget, Editable, Leer=None):
    Items = []
    if Editable:
        Items.append(("Cortar", lambda: _Cortar(Widget)))
    Items.append(("Copiar", lambda: _Copiar(Widget)))
    if Editable:
        Items.append(("Pegar", lambda: _Pegar(Widget)))
    Items.append(None)
    Items.append(("Seleccionar todo",
                  lambda: _SeleccionarTodo(Widget)))
    if callable(Leer):
        Items.append(("Leer", lambda: Leer(Widget)))
    return Items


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


def _PresionarIzq(Widget, Evento):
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


def _SoltarIzq(Widget, Evento, Items):
    Estado = _Estado.pop(Widget, None)
    if Estado is not None and Estado.get("timer") is not None:
        try:
            Widget.after_cancel(Estado["timer"])
        except tk.TclError:
            pass
    if Estado is not None and Estado.get("larga"):
        return _Mostrar(Items, Widget, Evento)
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


def _SoltarDer(Widget, Evento, Items):
    Estado = _Estado.pop(Widget, None)
    if Estado is None or Estado.get("arrastrado"):
        return None
    return _Mostrar(Items, Widget, Evento)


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
    Items = _MenuTexto(Widget, Editable, Leer)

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
                lambda E: _SoltarDer(Widget, E, Items), add="+")
    Widget.bind("<ButtonRelease-2>",
                lambda E: _Mostrar(Items, Widget, E), add="+")
    Widget.bind("<Control-ButtonRelease-1>",
                lambda E: _Mostrar(Items, Widget, E), add="+")

    Widget.bind("<Button-1>", lambda E: _PresionarIzq(Widget, E),
                add="+")
    Widget.bind("<B1-Motion>", lambda E: _MoverIzq(Widget, E), add="+")
    Widget.bind("<ButtonRelease-1>",
                lambda E: _SoltarIzq(Widget, E, Items), add="+")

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

    return Items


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
    Items = [("Copiar", lambda: _CopiarLista(Listbox))]
    for Etiqueta, Comando in (Acciones or []):
        Items.append((Etiqueta, Comando))
    Items.append(None)
    Items.append(("Seleccionar todo",
                  lambda: Listbox.selection_set(0, "end")))

    def Mostrar(Evento):
        MenuContexto(Ventana, Items, Evento.x_root, Evento.y_root)
        return "break"

    for Secuencia in ("<ButtonRelease-3>", "<ButtonRelease-2>",
                      "<Control-ButtonRelease-1>"):
        Listbox.bind(Secuencia, Mostrar, add="+")
    return Items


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


# ---------------------------------------------------------------------------
# Menú contextual propio (dibujado dentro de la ventana, sin ventanas nativas)
# ---------------------------------------------------------------------------
class MenuContexto:
    """Menú contextual dibujado en un Canvas dentro de la ventana.

    Evita los problemas de los tk.Menu nativos (posición y cierre en Wayland):
    aparece exactamente en el punto pedido, no se cuelga sobre otras apps y se
    cierra al elegir una opción, con Escape, al hacer clic fuera o al cambiar
    de ventana.
    """

    _Activo = None

    def __init__(self, Ventana, Filas, XRaiz, YRaiz, AnchoMin=150):
        Pal = tokens.Paleta()
        self.Ventana = Ventana
        self.Pal = Pal
        self._Cerrado = False
        self._Binds = []
        Anterior = MenuContexto._Activo
        if Anterior is not None:
            try:
                Anterior.Cerrar()
            except Exception:
                pass
        MenuContexto._Activo = self

        Ancho = AnchoMin
        for Fila in Filas:
            if Fila is None:
                continue
            try:
                Ancho = max(Ancho, tokens.AnchoTexto(
                    Ventana, str(Fila[0]), "pequeno") + 46)
            except tk.TclError:
                pass
        self.Ancho = int(Ancho)
        self.Alto = int(10 + sum(9 if F is None else 30 for F in Filas)
                        + 10)
        try:
            RX = Ventana.winfo_rootx()
            RY = Ventana.winfo_rooty()
            AW = max(Ventana.winfo_width(), 240)
            AH = max(Ventana.winfo_height(), 240)
        except tk.TclError:
            RX = RY = 0
            AW = AH = 1200
        X = int(XRaiz - RX)
        Y = int(YRaiz - RY)
        X = max(4, min(X, AW - self.Ancho - 4))
        Y = max(4, min(Y, AH - self.Alto - 4))

        self.Canvas = tk.Canvas(
            Ventana, bg=Pal["superficie"], bd=0, highlightthickness=1,
            highlightbackground=Pal["borde"])
        self.Canvas.place(x=X, y=Y, width=self.Ancho, height=self.Alto)
        try:
            Ventana.tk.call("raise", self.Canvas._w)
        except tk.TclError:
            pass
        rect_redondeado(self.Canvas, 0, 0, self.Ancho, self.Alto, 8,
                        Pal["superficie"], Pal["borde"], 1)
        Y0 = 10
        for Indice, Fila in enumerate(Filas):
            if Fila is None:
                linea(self.Canvas, 14, Y0 + 4, self.Ancho - 14, Y0 + 4,
                      Pal["borde"])
                Y0 += 9
                continue
            if len(Fila) >= 3:
                Etiqueta, Activo, Comando = Fila[0], bool(Fila[1]), Fila[2]
            else:
                Etiqueta, Comando = Fila
                Activo = False
            Tag = f"menu:{Indice}"
            self.Canvas.create_rectangle(
                4, Y0, self.Ancho - 4, Y0 + 28,
                fill=(Pal["borde"] if Activo else Pal["superficie"]),
                outline="", tags=(Tag,))
            self.Canvas.create_text(
                16, Y0 + 14, anchor="w", text=str(Etiqueta),
                fill=(Pal["oro"] if Activo else Pal["texto"]),
                font=tokens.Fuente("pequeno"), tags=(Tag,))
            if Activo:
                self.Canvas.create_text(
                    self.Ancho - 16, Y0 + 14, anchor="e", text="✓",
                    fill=Pal["oro"], font=tokens.Fuente("pequeno"),
                    tags=(Tag,))
            if callable(Comando):
                self.Canvas.tag_bind(
                    Tag, "<Button-1>",
                    lambda E, Co=Comando: self._Elegir(Co))
                self.Canvas.tag_bind(
                    Tag, "<Enter>", lambda E, T=Tag: self._Hover(T, True))
                self.Canvas.tag_bind(
                    Tag, "<Leave>", lambda E, T=Tag: self._Hover(T, False))
                self.Canvas.tag_bind(
                    Tag, "<Enter>", lambda E: self.Canvas.configure(
                        cursor="hand2"), add="+")
                self.Canvas.tag_bind(
                    Tag, "<Leave>", lambda E: self.Canvas.configure(
                        cursor=""), add="+")
            Y0 += 30
        # Cerrar con clic fuera / Escape / cambio de ventana: se enlaza en idle
        # para no cerrar con el mismo evento que abrió el menú.
        try:
            Ventana.after_idle(self._InstalarCierre)
        except tk.TclError:
            pass

    def _InstalarCierre(self):
        if self._Cerrado:
            return
        for Secuencia in ("<Button-1>", "<ButtonRelease-1>", "<Button-3>",
                          "<ButtonRelease-3>", "<Button-2>",
                          "<ButtonRelease-2>", "<Escape>", "<FocusOut>"):
            try:
                Id = self.Ventana.bind(Secuencia, self._ClicFuera, add="+")
                self._Binds.append((Secuencia, Id))
            except tk.TclError:
                pass

    def _ClicFuera(self, Evento=None):
        if Evento is not None and getattr(Evento, "widget", None) is self.Canvas:
            return None
        self.Cerrar()
        return None

    def _Hover(self, Tag, Activo):
        try:
            for Item in self.Canvas.find_withtag(Tag):
                if self.Canvas.type(Item) == "rectangle":
                    self.Canvas.itemconfigure(
                        Item, fill=self.Pal["borde"] if Activo
                        else self.Pal["superficie"])
        except tk.TclError:
            pass

    def _Elegir(self, Comando):
        self.Cerrar()
        try:
            Comando()
        except Exception:
            logging.exception("Error en una opción del menú contextual")
        return "break"

    def Cerrar(self):
        if self._Cerrado:
            return
        self._Cerrado = True
        for Secuencia, Id in self._Binds:
            try:
                self.Ventana.unbind(Secuencia, Id)
            except tk.TclError:
                pass
        self._Binds = []
        try:
            self.Canvas.destroy()
        except tk.TclError:
            pass
        if MenuContexto._Activo is self:
            MenuContexto._Activo = None


def abrir_menu(Ventana, Filas, X, Y, AnchoMin=150):
    """Abre un menú contextual propio en la ventana indicada."""
    return MenuContexto(Ventana, Filas, X, Y, AnchoMin)


# ---------------------------------------------------------------------------
# Arrastrar-y-soltar archivos del sistema (tkdnd)
# ---------------------------------------------------------------------------
_DnDInterps = set()
_DnDFallidos = set()


def habilitar_dnd(Raiz):
    """Carga el soporte de arrastrar-y-soltar del sistema (tkdnd)."""
    try:
        Clave = Raiz.tk.interpaddr()
    except Exception:
        Clave = id(Raiz)
    if Clave in _DnDInterps:
        return True
    if Clave in _DnDFallidos:
        return False
    try:
        from tkinterdnd2 import TkinterDnD
        TkinterDnD._require(Raiz)
        _DnDInterps.add(Clave)
        return True
    except Exception:
        logging.exception(
            "No se pudo activar el arrastrar-y-soltar de archivos")
        _DnDFallidos.add(Clave)
        return False


def aceptar_archivos(Widget, AlSoltar):
    """Registra Widget como destino de archivos arrastrados desde el sistema.

    AlSoltar recibe la lista de rutas soltadas.
    """
    if not habilitar_dnd(Widget):
        return False
    try:
        from tkinterdnd2 import DND_FILES
        Widget.drop_target_register(DND_FILES)

        def Soltar(Evento):
            try:
                Datos = Widget.tk.splitlist(Evento.data)
            except Exception:
                Datos = [Evento.data]
            Rutas = [str(Dato).strip("{}") for Dato in Datos
                     if str(Dato).strip()]
            if Rutas:
                try:
                    AlSoltar(Rutas)
                except Exception:
                    logging.exception("Error al soltar archivos")
            return "copy"

        Widget.dnd_bind("<<Drop>>", Soltar)
        return True
    except Exception:
        logging.exception("No se pudo registrar el destino de archivos")
        return False


def aceptar_archivos_en_ventana(Ventana, AlSoltar):
    """Hace que toda una ventana (y sus hijos) acepte archivos arrastrados."""
    Registrados = 0

    def Registrar(Widget):
        nonlocal Registrados
        if aceptar_archivos(Widget, AlSoltar):
            Registrados += 1
        try:
            Hijos = Widget.winfo_children()
        except tk.TclError:
            return
        for Hijo in Hijos:
            Registrar(Hijo)

    try:
        Registrar(Ventana)
    except tk.TclError:
        pass
    return Registrados


# ---------------------------------------------------------------------------
# Selección de varios elementos de una lista arrastrando (rubber-band)
# ---------------------------------------------------------------------------
class ArrastreSeleccionCanvas:
    """Selecciona varios elementos de una lista dibujada en un Canvas.

    Se puede arrastrar con el botón izquierdo o con el derecho: al arrastrar
    se marcan/desmarcan las filas por las que pasa el ratón. Un clic normal
    (sin arrastrar) en una fila ejecuta ``AlClick``; con el botón derecho
    abre el menú de ``AlMenuDer`` (si se pasó).

    Filas: callable -> [(clave, y_inicio, alto), ...] en coordenadas del canvas.
    Valor(clave) -> bool; AlMarcar(clave, bool) -> None;
    AlRefrescar() -> redibuja la lista; AlClick(clave, es_check) -> acción;
    AlMenuDer(clave, x_raiz, y_raiz) -> menú contextual de la fila.
    """

    def __init__(self, Canvas, Filas, Valor, AlMarcar, AlRefrescar,
                 AlClick=None, CheckboxX=None, AlMenuDer=None):
        self.Canvas = Canvas
        self.Filas = Filas
        self.Valor = Valor
        self.AlMarcar = AlMarcar
        self.AlRefrescar = AlRefrescar
        self.AlClick = AlClick
        self.AlMenuDer = AlMenuDer
        self.CheckboxX = CheckboxX
        self._Inicio = None
        self._Activo = False
        self._Presionado = False
        self._Snapshot = {}
        self._Punto = (0, 0)
        self._Modo = False
        try:
            Canvas.bind("<Button-1>", self._Presionar, add="+")
            Canvas.bind("<B1-Motion>", self._Mover, add="+")
            Canvas.bind("<ButtonRelease-1>", self._Soltar, add="+")
            # Clic derecho + arrastre: selecciona filas igual que el izquierdo.
            Canvas.bind("<Button-3>", self._Presionar, add="+")
            Canvas.bind("<B3-Motion>", self._Mover, add="+")
            Canvas.bind("<ButtonRelease-3>", self._SoltarDer, add="+")
        except tk.TclError:
            pass

    def _Fila(self, Evento):
        try:
            Y = self.Canvas.canvasy(Evento.y)
            Filas = self.Filas()
        except tk.TclError:
            return None
        for Indice, Fila in enumerate(Filas):
            Clave, Y0, Alto = Fila[0], Fila[1], Fila[2]
            if Y0 <= Y < Y0 + Alto:
                return Indice, Clave
        return None

    def _Presionar(self, Evento):
        self._Presionado = True
        self._Inicio = self._Fila(Evento)
        self._Activo = False
        self._Punto = (Evento.x, Evento.y)
        self._Snapshot = {}
        if self._Inicio is None:
            return None
        try:
            self._Snapshot = {Clave: bool(self.Valor(Clave))
                              for Clave, _Y, _A in self.Filas()}
        except tk.TclError:
            self._Snapshot = {}
        return None

    def _Mover(self, Evento):
        if not self._Presionado or self._Inicio is None:
            return None
        if not self._Activo:
            if (abs(Evento.x - self._Punto[0]) <= 4
                    and abs(Evento.y - self._Punto[1]) <= 4):
                return None
            self._Activo = True
            self._Modo = not self._Snapshot.get(self._Inicio[1], False)
        Fila = self._Fila(Evento)
        if Fila is None:
            return "break"
        Inicio = self._Inicio[0]
        Actual = Fila[0]
        Bajo, Alto = min(Inicio, Actual), max(Inicio, Actual)
        try:
            Filas = self.Filas()
        except tk.TclError:
            return "break"
        Cambio = False
        for Indice, FilaLista in enumerate(Filas):
            Clave = FilaLista[0]
            Quiero = (self._Modo if Bajo <= Indice <= Alto
                      else self._Snapshot.get(Clave, False))
            if bool(self.Valor(Clave)) != Quiero:
                self.AlMarcar(Clave, Quiero)
                Cambio = True
        if Cambio:
            self.AlRefrescar()
        return "break"

    def _Terminar(self, Evento):
        """Cierra el gesto y devuelve (fila, presionado, arrastrado)."""
        Presionado = self._Presionado
        self._Presionado = False
        Fila = self._Fila(Evento) or self._Inicio
        Activo = self._Activo
        self._Inicio = None
        self._Activo = False
        return Fila, Presionado, Activo

    def _Soltar(self, Evento):
        Fila, Presionado, Activo = self._Terminar(Evento)
        if not Presionado:
            # Llegó una liberación sin pulsación previa en esta lista (por
            # ejemplo, el clic que abrió la ventana). No se hace nada: antes
            # se abría la conversación o el manual que hubiera debajo.
            return "break"
        if Activo:
            return "break"
        if Fila is None or not callable(self.AlClick):
            return None
        EsCheck = self.CheckboxX is not None and Evento.x < self.CheckboxX
        return self.AlClick(Fila[1], EsCheck)

    def _SoltarDer(self, Evento):
        Fila, Presionado, Activo = self._Terminar(Evento)
        if not Presionado:
            return "break"
        if Activo:
            # Arrastre con el botón derecho: solo selecciona, no abre el menú.
            return "break"
        if Fila is None or not callable(self.AlMenuDer):
            return None
        return self.AlMenuDer(Fila[1], Evento.x_root, Evento.y_root)
