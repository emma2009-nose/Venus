import re
import time
import tkinter as tk

from .acciones import MenuContexto
from .kit import tokens
from .kit.lienzo import linea, punto, rect_redondeado, texto


class CabeceraConsola(tk.Canvas):
    def __init__(self, Master, Modo, Ingles, Perfil, AlModo=None,
                 AlIngles=None, AlMenu=None, AlPerfil=None, AlCerrar=None,
                 Permitidos=None, Nivel=1, AlIdioma=None, AlMemoria=None,
                 Web=False):
        self.paleta = tokens.Paleta()
        Fondo = self._Fondo()
        super().__init__(Master, height=64, bg=Fondo, highlightthickness=0, bd=0)
        self.Modo = Modo
        self.Ingles = Ingles
        self.Perfil = Perfil
        self.AlModo = AlModo
        self.AlIngles = AlIngles
        self.AlIdioma = AlIdioma
        self.Nivel = max(1, min(4, int(Nivel or 1)))
        self.AlMenu = AlMenu
        self.AlPerfil = AlPerfil
        self.AlCerrar = AlCerrar
        self.AlMemoria = AlMemoria
        self.Web = bool(Web)
        self.Memoria = False
        self.Permitidos = Permitidos or {"normal": True, "generacion": True,
                                       "profesor": True, "venus": True}
        self._UltimoMenu = 0.0
        self.BotonMenu = tk.Label(
            self, text="···", bd=0, cursor="hand2",
            bg=Fondo, fg=self.paleta["medio"], font=tokens.Fuente("cuerpoFuerte"))
        self.BotonMenu.bind("<Button-1>", lambda E: (self._Menu(), "break")[1])
        self.BotonMenu.bind("<Enter>", lambda E: self.BotonMenu.configure(fg=self.paleta["oro"]))
        self.BotonMenu.bind("<Leave>", lambda E: self.BotonMenu.configure(fg=self.paleta["medio"]))
        self.bind("<Configure>", lambda E: self.redibujar())
        self.bind("<Button-1>", self._ClickZonaMenu, add="+")
        self.bind("<ButtonRelease-1>", self._ClickZonaMenu, add="+")
        self.bind("<Motion>", self._MoverZonaMenu, add="+")
        self.redibujar()

    def _Fondo(self):
        return self.paleta["superficie"] if self.paleta.get("tema") == "blueberry" else self.paleta["fondo"]

    def Actualizar(self, Modo, Ingles, Perfil, Permitidos=None, Nivel=None,
                   Memoria=None, Web=None):
        self.Modo = Modo
        self.Ingles = Ingles
        self.Perfil = Perfil
        if Memoria is not None:
            self.Memoria = bool(Memoria)
        if Web is not None:
            self.Web = bool(Web)
        if Nivel is not None:
            self.Nivel = max(1, min(4, int(Nivel or 1)))
        if Permitidos is not None:
            self.Permitidos = Permitidos
        self.redibujar()

    def redibujar(self):
        Pal = tokens.Paleta()
        self.paleta = Pal
        Fondo = self._Fondo()
        self.configure(bg=Fondo)
        self.delete("all")
        Ancho = max(self.winfo_width(), 720)
        linea(self, 0, 63, Ancho, 63, Pal["borde"])
        # Zona de clic generosa para la flecha de cerrar (la flecha sola es
        # demasiado fina para acertar cómodamente).
        self.create_rectangle(12, 18, 42, 48, fill=Fondo, outline="",
                              tags=("cab:cerrar",))
        linea(self, 22, 32, 36, 32, Pal["medio"], 1.3, ("cab:cerrar",))
        linea(self, 22, 32, 28, 26, Pal["medio"], 1.3, ("cab:cerrar",))
        linea(self, 22, 32, 28, 38, Pal["medio"], 1.3, ("cab:cerrar",))
        texto(self, 48, 18, "Consola", "titulo", Pal["texto"],
              Tags=("cab:titulo",))

        Pestañas = [("Normal", "normal"), ("Profesor", "profesor"),
                    ("Venus", "venus")]
        X = 330
        for Etiqueta, Clave in Pestañas:
            AnchoTexto = tokens.AnchoTexto(self, Etiqueta, "pequeno")
            Activo = (self.Modo == Clave or
                      (Clave == "venus" and self.Modo == "generacion"))
            texto(self, X, 32, Etiqueta, "pequeno",
                  Pal["oro"] if Activo else Pal["medio"], "w",
                  Tags=(f"cab:modo:{Clave}",))
            if Activo:
                linea(self, X, 45, X + AnchoTexto, 45, Pal["oro"], 1,
                      (f"cab:modo:{Clave}",))
            X += AnchoTexto + 28

        Perfil = (self.Perfil or "Sin perfil")[:16]
        AnchoPerfil = min(tokens.AnchoTexto(self, Perfil, "pequeno") + 24, 142)
        DerechaPerfil = Ancho - 99
        IzquierdaPerfil = DerechaPerfil - AnchoPerfil

        InglesOk = (self.Modo in ("normal", "profesor", "venus", "generacion")
                    and self.Permitidos.get(self.Modo, False))
        EtiquetaIdioma = ("ES" if not self.Ingles
                          else f"EN · N{self.Nivel}")
        ColorIdioma = Pal["oro"] if self.Ingles else Pal["medio"]

        # Orden del grupo derecho: idiomas · memoria · perfil · menú.
        AnchoES = 99
        AnchoMemoria = 104
        DerechaMemoria = IzquierdaPerfil - 20
        IzquierdaMemoria = DerechaMemoria - AnchoMemoria
        MuestraMemoria = IzquierdaMemoria >= X + 16

        DerechaES = IzquierdaPerfil - 20
        IzquierdaES = DerechaES - AnchoES
        if MuestraMemoria and InglesOk:
            DerechaES = IzquierdaMemoria - 10
            IzquierdaES = DerechaES - AnchoES
            if IzquierdaES < X + 16:
                MuestraMemoria = False
        if not MuestraMemoria:
            DerechaES = IzquierdaPerfil - 20
            IzquierdaES = DerechaES - AnchoES
        MuestraES = bool(InglesOk) and (IzquierdaES >= X + 16)

        if MuestraMemoria:
            self._DibujarMemoria(Pal, IzquierdaMemoria, DerechaMemoria)
        if MuestraES:
            rect_redondeado(
                self, IzquierdaES, 18, DerechaES, 46, 8,
                Pal["superficie"], Pal["borde"], 1, Tags=("cab:idioma",))
            texto(self, (IzquierdaES + DerechaES) / 2, 32, EtiquetaIdioma,
                  "dato", ColorIdioma, "center", Tags=("cab:idioma",))

        rect_redondeado(
            self, IzquierdaPerfil, 18, DerechaPerfil, 46, 9,
            Pal["superficie"], Pal["borde"], 1, Tags=("cab:perfil",))
        self.create_text(
            IzquierdaPerfil + 12, 32, anchor="w", text=Perfil,
            fill=Pal["medio"], font=tokens.Fuente("pequeno"),
            tags=("cab:perfil",))
        self.tag_bind("cab:perfil", "<Enter>",
                      lambda E: self._HoverPerfil(True))
        self.tag_bind("cab:perfil", "<Leave>",
                      lambda E: self._HoverPerfil(False))
        self.BotonMenu.configure(bg=Fondo, fg=Pal["medio"])
        self.BotonMenu.place(x=Ancho - 62, y=12, width=46, height=38)
        self.BotonMenu.lift()

        self._Enlazar("cab:cerrar", self.AlCerrar)
        for _Etiqueta, Clave in Pestañas:
            self._Enlazar(f"cab:modo:{Clave}",
                          (lambda C=Clave: self._Modo(C)) if self.Permitidos.get(Clave, True) else None)
        if InglesOk:
            self.tag_bind(
                "cab:idioma", "<ButtonRelease-1>",
                lambda E: (self._AbrirMenuIdioma(), "break")[1])
            self.tag_bind("cab:idioma", "<Enter>",
                          lambda E: self.configure(cursor="hand2"))
            self.tag_bind("cab:idioma", "<Leave>",
                          lambda E: self.configure(cursor=""))
        self._Enlazar("cab:perfil", self.AlPerfil)

    def _DibujarMemoria(self, Pal, X1, X2):
        """Chip «memoria»; en consola web es «historial» y abre Chats web."""
        if not callable(self.AlMemoria):
            return
        if X2 - X1 < 96:
            return  # ventana estrecha: el chip se omite, no se solapa
        if self.Web:
            rect_redondeado(self, X1, 18, X2, 46, 8, Pal["superficie"],
                            Pal["borde"], 1, ("cab:memoria",))
            texto(self, (X1 + X2) / 2, 32, "historial", "dato",
                  Pal["medio"], "center", Tags=("cab:memoria",))
            self._Enlazar("cab:memoria", self.AlMemoria)
            return
        Activa = bool(self.Memoria)
        Color = Pal["oro"] if Activa else Pal["medio"]
        rect_redondeado(self, X1, 18, X2, 46, 8, Pal["superficie"],
                        Pal["oro"] if Activa else Pal["borde"], 1,
                        ("cab:memoria",))
        self.create_oval(X1 + 10, 29, X1 + 16, 35, outline="", fill=Color,
                         tags=("cab:memoria",))
        texto(self, X1 + 22, 32, "memoria", "dato", Color, "w",
              Tags=("cab:memoria",))
        if Activa:
            texto(self, X2 - 10, 32, "✓", "dato", Pal["oro"], "e",
                  Tags=("cab:memoria",))
        self._Enlazar("cab:memoria", self.AlMemoria)

    def _AbrirMenuIdioma(self):
        Activo = MenuContexto._Activo
        if Activo is not None:
            try:
                Activo.Cerrar()
            except Exception:
                pass
            return
        Items = [("Español", not self.Ingles,
                  lambda: self._ElegirIdioma(False, self.Nivel)), None]
        for Nivel, Detalle in ((1, " conectores (~15%)"),
                               (2, " vocabulario diario (~40%)"),
                               (3, " frases cortas (~50%)"),
                               (4, " frases y slang (~70%, con español)")):
            Activo = bool(self.Ingles and self.Nivel == Nivel)
            Items.append((f"Nivel {Nivel} · {Detalle}", Activo,
                          lambda N=Nivel: self._ElegirIdioma(True, N)))
        try:
            X = self.winfo_rootx() + max(0, self.winfo_width() - 176)
            Y = self.winfo_rooty() + 48
            MenuContexto(self.winfo_toplevel(), Items, X, Y)
        except tk.TclError:
            pass

    def _ElegirIdioma(self, Ingles, Nivel):
        self.Nivel = max(1, min(4, int(Nivel or 1)))
        if callable(self.AlIdioma):
            self.AlIdioma(bool(Ingles), self.Nivel)
        elif callable(self.AlIngles):
            self.AlIngles(bool(Ingles))

    def _Modo(self, Clave):
        if callable(self.AlModo):
            self.AlModo(Clave)

    def _HoverPerfil(self, Activo):
        Pal = tokens.Paleta()
        try:
            for Item in self.find_withtag("cab:perfil"):
                if self.type(Item) == "rectangle":
                    self.itemconfigure(
                        Item, fill=Pal["borde"] if Activo else Pal["superficie"])
                elif self.type(Item) == "text":
                    self.itemconfigure(
                        Item, fill=Pal["oro"] if Activo else Pal["medio"])
            self.configure(cursor="hand2" if Activo else "")
        except tk.TclError:
            pass

    def _ClickZonaMenu(self, Evento):
        if Evento.x >= self.winfo_width() - 64 and Evento.y <= 52:
            Ahora = time.monotonic()
            if Ahora - self._UltimoMenu < 0.35:
                return "break"
            self._UltimoMenu = Ahora
            self._Menu()
            return "break"
        return None

    def _MoverZonaMenu(self, Evento):
        try:
            self.configure(cursor="hand2" if (
                Evento.x >= self.winfo_width() - 64 and Evento.y <= 52) else "")
        except tk.TclError:
            pass

    def _Menu(self):
        if callable(self.AlMenu):
            self.AlMenu(self)

    def _Enlazar(self, Tag, Comando):
        if not callable(Comando):
            return
        self.tag_bind(Tag, "<Button-1>", lambda E, C=Comando: self._Ejecutar(C))
        self.tag_bind(Tag, "<Enter>", lambda E: self.configure(cursor="hand2"))
        self.tag_bind(Tag, "<Leave>", lambda E: self.configure(cursor=""))

    def _Ejecutar(self, Comando):
        Comando()
        return "break"


class PipelineConsola(tk.Canvas):
    """Tira compacta de agentes: sin órbitas ni decoración."""

    Roles = (("C", "Amy"), ("R1", "Lost"), ("R2", "Vape"),
             ("P", "Venus"))

    def __init__(self, Master):
        self.paleta = tokens.Paleta()
        super().__init__(Master, height=48, bg=self.paleta["fondo"],
                         highlightthickness=0, bd=0)
        self.Activo = None
        self.Hechos = set()
        self.Reparto = ""
        self.Estado = "listo"
        self.bind("<Configure>", lambda E: self.redibujar())
        self.redibujar()

    def activar(self, Mensaje):
        Rol = (Mensaje or "").split("·")[0].strip()
        Mapa = {"Amy": "C", "C": "C", "Lost": "R1", "R1": "R1",
                "Vape": "R2", "R2": "R2", "Venus": "P", "P": "P"}
        Rol = Mapa.get(Rol, Rol)
        if Rol in [R for R, _N in self.Roles]:
            if self.Activo and self.Activo != Rol:
                self.Hechos.add(self.Activo)
            self.Activo = Rol
        self.Estado = Mensaje or ""
        self.redibujar()

    def marcar_reparto(self, Texto):
        self.Reparto = (Texto or "").replace("Reparto:", "").strip()
        self.redibujar()

    def completar(self):
        if self.Activo:
            self.Hechos.add(self.Activo)
        self.Activo = None
        self.Estado = "listo"
        self.redibujar()

    def redibujar(self):
        Pal = tokens.Paleta()
        self.paleta = Pal
        self.configure(bg=Pal["fondo"])
        self.delete("all")
        Ancho = max(self.winfo_width(), 700)
        linea(self, 0, 47, Ancho, 47, Pal["borde"])
        X = 18
        for Rol, Nombre in self.Roles:
            Activo = Rol == self.Activo
            Hecho = Rol in self.Hechos
            Color = (Pal["oro"] if (Activo or Hecho)
                     else Pal["medio"])
            if Activo:
                AnchoNombre = tokens.AnchoTexto(self, Nombre, "dato")
                rect_redondeado(self, X - 6, 13, X + 14 + AnchoNombre, 33,
                                10, Pal["superficie"], Pal["oro"], 1)
            self.create_oval(X, 22, X + 5, 27, fill=Color, outline="")
            texto(self, X + 10, 23, Nombre, "dato", Color, "w")
            X += 122
        Nombres = {"P": "Venus", "C": "Amy", "R1": "Lost", "R2": "Vape"}
        Patron = re.compile(r"\b(R1|R2|P|C)\b")
        Estado = self.Estado if self.Activo else "listo"
        Estado = Patron.sub(lambda M: Nombres[M.group(1)], Estado)
        if len(Estado) > 48:
            Estado = Estado[:47].rstrip() + "…"
        texto(self, Ancho - 18, 23, Estado, "dato",
              Pal["medio"] if self.Activo else Pal["bajo"], "e")
        if self.Reparto:
            Reparto = Patron.sub(lambda M: Nombres[M.group(1)], self.Reparto)
            if len(Reparto) > 64:
                Reparto = Reparto[:63].rstrip() + "…"
            texto(self, Ancho - 18, 38, Reparto, "dato",
                  Pal["oro"], "e")


class CompositorConsola(tk.Canvas):
    def __init__(self, Master, AlEnviar=None, AlAdjuntar=None, AlDetener=None,
                 AlTerminal=None, Terminal=False, AlNivelIA=None, NivelIA="medio",
                 AlInternet=None, Internet=True, AlNotas=None, MostrarNotas=False,
                 AlGeneracion=None, GeneracionActiva=False, AlRespaldo=None,
                 RespaldoActivo=False, RespaldoDisponible=False,
                 AlResumir=None, AlExplicar=None,
                 AlRazonamiento=None, RazonamientoActivo=False,
                 EtiquetaIA=None, AlMenuIA=None,
                 AlProfe=None, AlExplicarMenu=None, ModoProfesor=False):
        self.paleta = tokens.Paleta()
        Fondo = self.paleta["fondo"]
        super().__init__(Master, height=128, bg=Fondo, highlightthickness=0, bd=0)
        self.AlEnviar = AlEnviar
        self.AlAdjuntar = AlAdjuntar
        self.AlDetener = AlDetener
        self.AlTerminal = AlTerminal
        self.AlMenuIA = AlMenuIA
        self.AlNivelIA = AlNivelIA
        self.NivelIA = NivelIA if NivelIA in ("alto", "medio", "bajo") else "medio"
        self.AlInternet = AlInternet
        self.InternetActiva = bool(Internet)
        self.AlNotas = AlNotas
        self.MostrarNotas = bool(MostrarNotas)
        self.AlGeneracion = AlGeneracion
        self.GeneracionActiva = bool(GeneracionActiva)
        self.AlRespaldo = AlRespaldo
        self.RespaldoActivo = bool(RespaldoActivo)
        self.RespaldoDisponible = bool(RespaldoDisponible)
        self.AlResumir = AlResumir
        self.AlExplicar = AlExplicar
        # Modo Profesor: «profe» abre un menú y «generar» sustituye al antiguo
        # botón «lectura». «explicar» abre un menú en todos los modos.
        self.AlProfe = AlProfe
        self.AlExplicarMenu = AlExplicarMenu
        self.ModoProfesor = bool(ModoProfesor)
        self._Pos = {}
        self.AlRazonamiento = AlRazonamiento
        self.RazonamientoActivo = bool(RazonamientoActivo)
        self.EtiquetaIA = EtiquetaIA
        self.TerminalActiva = bool(Terminal)
        self.ControlActivo = False
        self.Habilitado = True
        self.Generando = False
        self._AltoCampo = 54
        self.Campo = tk.Text(
            self, height=1, wrap="word", bd=0, highlightthickness=0,
            bg=self.paleta["superficie"], fg=self.paleta["texto"],
            insertbackground=self.paleta["oro"], font=tokens.Fuente("cuerpo"),
            padx=4, pady=4, undo=True, maxundo=-1, autoseparators=True,
        )
        self._Ventana = self.create_window(20, 16, window=self.Campo,
                                            anchor="nw", width=600, height=54)
        # Placeholder real: etiqueta encima del Text, no texto editable.
        self.Placeholder = tk.Label(
            self, text="", anchor="nw", bd=0, padx=4, pady=0,
            bg=self.paleta["superficie"], fg=self.paleta["medio"],
            font=tokens.Fuente("cuerpo"),
        )
        self.Placeholder.bind(
            "<Button-1>", lambda E: (self.Campo.focus_set(), "break")[1])
        for Secuencia, Evento in (("<Control-z>", "<<Undo>>"),
                                  ("<Control-Z>", "<<Undo>>"),
                                  ("<Control-y>", "<<Redo>>"),
                                  ("<Control-Y>", "<<Redo>>")):
            self.Campo.bind(
                Secuencia,
                lambda E, Ev=Evento: (self.Campo.event_generate(Ev), "break")[1])
        self.bind("<Configure>", lambda E: self.redibujar())
        self.tag_bind("comp:enviar", "<Button-1>", self._Enviar)
        self.tag_bind("comp:adjuntar", "<Button-1>", self._Adjuntar)
        self.tag_bind("comp:detener", "<Button-1>", self._Detener)
        self.tag_bind("comp:ia", "<Button-1>", self._IA)
        self.tag_bind("comp:internet", "<Button-1>", self._Internet)
        self.tag_bind("comp:notas", "<Button-1>", self._Notas)
        self.tag_bind("comp:generacion", "<Button-1>", self._Generacion)
        self.tag_bind("comp:respaldo", "<Button-1>", self._Respaldo)
        self.tag_bind("comp:razonamiento", "<Button-1>", self._Razonamiento)
        self.tag_bind("comp:resumir", "<Button-1>", self._Resumir)
        self.tag_bind("comp:explicar", "<Button-1>", self._Explicar)
        self.tag_bind("comp:profe", "<Button-1>", self._Profe)
        self.tag_bind("comp:profe", "<Enter>", lambda E: self.configure(cursor="hand2"))
        self.tag_bind("comp:profe", "<Leave>", lambda E: self.configure(cursor=""))
        for Nivel in ("alto", "medio", "bajo"):
            self.tag_bind(f"comp:nivel:{Nivel}", "<Button-1>",
                          lambda E, N=Nivel: self._Nivel(N))
        self.tag_bind("comp:enviar", "<Enter>", lambda E: self.configure(cursor="hand2"))
        self.tag_bind("comp:enviar", "<Leave>", lambda E: self.configure(cursor=""))
        self.tag_bind("comp:adjuntar", "<Enter>", self._EntrarAdjuntar)
        self.tag_bind("comp:adjuntar", "<Leave>", self._SalirAdjuntar)
        self.tag_bind("comp:detener", "<Enter>", lambda E: self.configure(cursor="hand2"))
        self.tag_bind("comp:detener", "<Leave>", lambda E: self.configure(cursor=""))
        self.tag_bind("comp:ia", "<Enter>", lambda E: self.configure(cursor="hand2"))
        self.tag_bind("comp:ia", "<Leave>", lambda E: self.configure(cursor=""))
        self.tag_bind("comp:internet", "<Enter>", lambda E: self.configure(cursor="hand2"))
        self.tag_bind("comp:internet", "<Leave>", lambda E: self.configure(cursor=""))
        self.tag_bind("comp:notas", "<Enter>", lambda E: self.configure(cursor="hand2"))
        self.tag_bind("comp:notas", "<Leave>", lambda E: self.configure(cursor=""))
        self.tag_bind("comp:generacion", "<Enter>", lambda E: self.configure(cursor="hand2"))
        self.tag_bind("comp:generacion", "<Leave>", lambda E: self.configure(cursor=""))
        self.tag_bind("comp:respaldo", "<Enter>", lambda E: self.configure(cursor="hand2"))
        self.tag_bind("comp:respaldo", "<Leave>", lambda E: self.configure(cursor=""))
        self.tag_bind("comp:razonamiento", "<Enter>", lambda E: self.configure(cursor="hand2"))
        self.tag_bind("comp:razonamiento", "<Leave>", lambda E: self.configure(cursor=""))
        self.tag_bind("comp:resumir", "<Enter>", lambda E: self.configure(cursor="hand2"))
        self.tag_bind("comp:resumir", "<Leave>", lambda E: self.configure(cursor=""))
        self.tag_bind("comp:explicar", "<Enter>", lambda E: self.configure(cursor="hand2"))
        self.tag_bind("comp:explicar", "<Leave>", lambda E: self.configure(cursor=""))
        for Nivel in ("alto", "medio", "bajo"):
            self.tag_bind(f"comp:nivel:{Nivel}", "<Enter>",
                          lambda E: self.configure(cursor="hand2"))
            self.tag_bind(f"comp:nivel:{Nivel}", "<Leave>",
                          lambda E: self.configure(cursor=""))
        self.redibujar()

    def MostrarPlaceholder(self, Texto):
        try:
            self.Placeholder.configure(
                text=Texto or "", bg=self.paleta["superficie"],
                fg=self.paleta["medio"])
            self.Placeholder.place(x=24, y=20)
            self.Placeholder.lift()
        except tk.TclError:
            pass

    def OcultarPlaceholder(self):
        try:
            self.Placeholder.place_forget()
        except tk.TclError:
            pass

    def ajustar_alto(self, Lineas):
        """Crece con el texto hasta 6 líneas; luego el campo hace scroll."""
        try:
            Lineas = max(1, min(6, int(Lineas or 1)))
        except (TypeError, ValueError):
            Lineas = 1
        try:
            AltoLinea = tokens.AltoTexto(self, "cuerpo")
        except Exception:
            AltoLinea = 16
        self._AltoCampo = max(54, Lineas * AltoLinea + 14)
        self.redibujar()

    def habilitar(self, Activo):
        self.Habilitado = bool(Activo)
        self.redibujar()

    def generando(self, Activo):
        self.Generando = bool(Activo)
        self.redibujar()

    def _Detener(self, _Evento=None):
        if callable(self.AlDetener):
            self.AlDetener()
        return "break"

    def _IA(self, _Evento=None):
        """El chip solo avisa; el menú lo dibuja chat, como el de IA 2."""
        if callable(self.AlMenuIA):
            try:
                self.AlMenuIA(self.winfo_rootx() + 410,
                              self.winfo_rooty() + 78)
            except tk.TclError:
                pass
        return "break"

    def control(self, Activo):
        self.ControlActivo = bool(Activo)
        self.redibujar()

    def _Terminal(self, _Evento=None):
        if callable(self.AlTerminal):
            self.AlTerminal()
        return "break"

    def terminal(self, Activa):
        self.TerminalActiva = bool(Activa)
        self.redibujar()

    def _Notas(self, _Evento=None):
        if callable(self.AlNotas):
            self.AlNotas()
        return "break"

    def _Respaldo(self, _Evento=None):
        if callable(self.AlRespaldo):
            self.AlRespaldo()
        return "break"

    def respaldo(self, Activo, Disponible):
        self.RespaldoActivo = bool(Activo)
        self.RespaldoDisponible = bool(Disponible)
        self.redibujar()

    def etiqueta_ia(self, Etiqueta, Activo, Disponible):
        self.EtiquetaIA = Etiqueta
        self.RespaldoActivo = bool(Activo)
        self.RespaldoDisponible = bool(Disponible)
        self.redibujar()

    def _Razonamiento(self, _Evento=None):
        if callable(self.AlRazonamiento):
            self.AlRazonamiento()
        return "break"

    def razonamiento(self, Activo):
        self.RazonamientoActivo = bool(Activo)
        self.redibujar()

    def _Resumir(self, _Evento=None):
        if callable(self.AlResumir):
            self.AlResumir()
        return "break"

    def _Explicar(self, _Evento=None):
        # «explicar» es un menú (analogía / detallado) en todos los modos.
        if callable(self.AlExplicarMenu):
            self.AlExplicarMenu()
        elif callable(self.AlExplicar):
            self.AlExplicar()
        return "break"

    def _Profe(self, _Evento=None):
        if callable(self.AlProfe):
            self.AlProfe()
        return "break"

    def profesor(self, Activo):
        self.ModoProfesor = bool(Activo)
        self.redibujar()

    def posicion(self, Boton, Defecto=0):
        """X (en el lienzo) donde empieza el botón dibujado; sirve para
        colocar los menús desplegables justo encima de su botón."""
        return self._Pos.get(Boton, (Defecto, Defecto))[0]

    def _Generacion(self, _Evento=None):
        if callable(self.AlGeneracion):
            self.AlGeneracion()
        return "break"

    def generacion(self, Activa):
        self.GeneracionActiva = bool(Activa)
        self.redibujar()

    def notas_visible(self, Activa):
        self.MostrarNotas = bool(Activa)
        self.redibujar()

    def _Internet(self, _Evento=None):
        if callable(self.AlInternet):
            self.AlInternet()
        return "break"

    def internet(self, Activa):
        self.InternetActiva = bool(Activa)
        self.redibujar()

    def _Nivel(self, Nivel):
        if callable(self.AlNivelIA):
            self.AlNivelIA(Nivel)
        return "break"

    def nivel_ia(self, Nivel):
        self.NivelIA = Nivel if Nivel in ("alto", "medio", "bajo") else "medio"
        self.redibujar()

    def _Enviar(self, _Evento=None):
        if self.Habilitado and callable(self.AlEnviar):
            self.AlEnviar()
        return "break"

    def _Adjuntar(self, _Evento=None):
        if callable(self.AlAdjuntar):
            self.AlAdjuntar()
        return "break"

    def _EntrarAdjuntar(self, _Evento=None):
        self.configure(cursor="hand2")
        self.itemconfigure("comp:adjuntar:aro", outline=self.paleta["oro"])
        self.itemconfigure("comp:adjuntar:signo", fill=self.paleta["oro"])

    def _SalirAdjuntar(self, _Evento=None):
        self.configure(cursor="")
        self.itemconfigure("comp:adjuntar:aro", outline=self.paleta["medio"])
        self.itemconfigure("comp:adjuntar:signo", fill=self.paleta["medio"])

    def redibujar(self):
        Pal = tokens.Paleta()
        self.paleta = Pal
        self.configure(bg=Pal["fondo"])
        self.Campo.configure(bg=Pal["superficie"], fg=Pal["texto"],
                             insertbackground=Pal["oro"])
        self.delete("comp")
        Ancho = max(self.winfo_width(), 500)
        rect_redondeado(self, 0, 6, Ancho, 108, 9, Pal["superficie"],
                        Pal["borde"], 1, ("comp", "comp:bg"))
        linea(self, 18, 72, Ancho - 18, 72, Pal["borde"], Tags=("comp",))
        self.create_text(18, 118, text="Shift+Enter salto de línea · Enter envía · Enter con Venus ocupada = en cola",
                         anchor="w", fill=Pal["medio"], font=tokens.Fuente("dato"),
                         tags=("comp",))
        if self.Generando:
            self.create_oval(Ancho - 66, 28, Ancho - 26, 68, fill=Pal["rojo"],
                             outline="", tags=("comp", "comp:detener"))
            self.create_rectangle(Ancho - 55, 39, Ancho - 37, 57,
                                  fill=Pal["superficie"], outline="",
                                  tags=("comp", "comp:detener"))
        else:
            ColorEnviar = Pal["oro"] if self.Habilitado else Pal["desactivado"]
            self.create_oval(Ancho - 66, 28, Ancho - 26, 68, fill=ColorEnviar,
                             outline="", tags=("comp", "comp:enviar"))
            ColorFlecha = Pal["oscuro"] if self.Habilitado else Pal["bajo"]
            self.create_line(Ancho - 56, 48, Ancho - 36, 48, fill=ColorFlecha,
                             width=1, tags=("comp", "comp:enviar"))
            self.create_line(Ancho - 43, 41, Ancho - 36, 48, fill=ColorFlecha,
                             width=1, tags=("comp", "comp:enviar"))
            self.create_line(Ancho - 43, 55, Ancho - 36, 48, fill=ColorFlecha,
                             width=1, tags=("comp", "comp:enviar"))
        # «+» adjuntar: un disco invisible más grande que el aro absorbe el
        # clic (antes solo respondía el trazo de 1 px) y el aro/signo crecen
        # para que el botón se vea y se pulse con comodidad.
        self.create_oval(Ancho - 118, 28, Ancho - 78, 68,
                         fill=Pal["superficie"], outline="",
                         tags=("comp", "comp:adjuntar"))
        self.create_oval(Ancho - 113, 33, Ancho - 83, 63, outline=Pal["medio"],
                         width=1,
                         tags=("comp", "comp:adjuntar", "comp:adjuntar:aro"))
        self.create_line(Ancho - 98, 39, Ancho - 98, 57, fill=Pal["medio"],
                         width=2,
                         tags=("comp", "comp:adjuntar", "comp:adjuntar:signo"))
        self.create_line(Ancho - 107, 48, Ancho - 89, 48, fill=Pal["medio"],
                         width=2,
                         tags=("comp", "comp:adjuntar", "comp:adjuntar:signo"))
        rect_redondeado(
            self, 18, 78, 126, 100, 11,
            Pal["oro"] if self.RazonamientoActivo else Pal["superficie"],
            Pal["oro"] if self.RazonamientoActivo else Pal["borde"], 1,
            ("comp", "comp:razonamiento"))
        self.create_text(
            72, 89, text="razonamiento",
            fill=Pal["oscuro"] if self.RazonamientoActivo else Pal["medio"],
            font=tokens.Fuente("dato"), tags=("comp", "comp:razonamiento"))
        TermActiva = self.TerminalActiva
        ColorTerm = Pal["oscuro"] if TermActiva else Pal["bajo"]
        rect_redondeado(
            self, 410, 78, 528, 100, 11,
            Pal["superficie"], Pal["borde"], 1,
            ("comp", "comp:ia"))
        self.create_oval(
            419, 86, 425, 92, outline="",
            fill=Pal["oro"] if TermActiva else Pal["bajo"],
            tags=("comp", "comp:ia"))
        self.create_text(
            430, 89, anchor="w", text="IA", fill=Pal["medio"],
            font=tokens.Fuente("dato"), tags=("comp", "comp:ia"))
        if self.ControlActivo:
            self.create_oval(
                462, 86, 468, 92, outline="", fill=Pal["verde"],
                tags=("comp", "comp:ia"))
        self.create_text(
            510, 89, anchor="e", text="▾", fill=Pal["bajo"],
            font=tokens.Fuente("dato"), tags=("comp", "comp:ia"))
        XNivel = 154
        for Nivel, Etiqueta in (("alto", "alto"), ("medio", "medio"),
                                 ("bajo", "bajo")):
            Activo = self.NivelIA == Nivel
            AnchoNivel = 44 if Nivel != "medio" else 52
            rect_redondeado(
                self, XNivel, 78, XNivel + AnchoNivel, 100, 11,
                Pal["oro"] if Activo else Pal["superficie"],
                Pal["oro"] if Activo else Pal["borde"], 1,
                ("comp", f"comp:nivel:{Nivel}"))
            self.create_text(
                XNivel + AnchoNivel / 2, 89, text=Etiqueta,
                fill=Pal["oscuro"] if Activo else Pal["bajo"],
                font=tokens.Fuente("dato"),
                tags=("comp", f"comp:nivel:{Nivel}"))
            XNivel += AnchoNivel + 4
        InternetActiva = self.InternetActiva
        ColorInternet = Pal["oscuro"] if InternetActiva else Pal["bajo"]
        rect_redondeado(
            self, 306, 78, 406, 100, 11,
            Pal["verde"] if InternetActiva else Pal["superficie"],
            Pal["verde"] if InternetActiva else Pal["borde"], 1,
            ("comp", "comp:internet"))
        self.create_oval(
            315, 86, 321, 92, outline="",
            fill=Pal["oscuro"] if InternetActiva else Pal["bajo"],
            tags=("comp", "comp:internet"))
        self.create_text(
            326, 89, anchor="w", text="internet", fill=ColorInternet,
            font=tokens.Fuente("dato"), tags=("comp", "comp:internet"))
        # Botones de la derecha: (x inicial, x final) de cada uno según el modo.
        # Normal tiene «cuaderno» al principio; Venus no, y su fila empieza
        # 120 px más a la izquierda. Profesor tiene su propia fila.
        if self.ModoProfesor:
            Cajas = {
                "generar": (540, 606), "notas": (610, 684),
                "profe": (688, 752), "respaldo": (756, 840),
                "resumir": (844, 910), "explicar": (914, 994),
            }
        else:
            D = 0 if self.MostrarNotas else 120
            Cajas = {
                "notas": (540, 650), "respaldo": (660 - D, 780 - D),
                "resumir": (786 - D, 852 - D), "explicar": (860 - D, 940 - D),
            }
        self._Pos = Cajas
        if self.ModoProfesor:
            X0, X1 = Cajas["generar"]
            rect_redondeado(
                self, X0, 78, X1, 100, 11,
                Pal["oro"] if self.GeneracionActiva else Pal["superficie"],
                Pal["oro"] if self.GeneracionActiva else Pal["borde"], 1,
                ("comp", "comp:generacion"))
            self.create_text(
                (X0 + X1) / 2, 89,
                text="generar",
                fill=Pal["oscuro"] if self.GeneracionActiva else Pal["medio"],
                font=tokens.Fuente("dato"),
                tags=("comp", "comp:generacion"))
        if self.MostrarNotas:
            X0, X1 = Cajas["notas"]
            rect_redondeado(
                self, X0, 78, X1, 100, 11,
                Pal["superficie"], Pal["borde"], 1,
                ("comp", "comp:notas"))
            self.create_text(
                (X0 + X1) / 2, 89, text="cuaderno", fill=Pal["medio"],
                font=tokens.Fuente("dato"), tags=("comp", "comp:notas"))
        if self.ModoProfesor:
            X0, X1 = Cajas["profe"]
            rect_redondeado(
                self, X0, 78, X1, 100, 11,
                Pal["superficie"], Pal["borde"], 1,
                ("comp", "comp:profe"))
            self.create_text(
                (X0 + X1) / 2, 89, text="profe ▾", fill=Pal["medio"],
                font=tokens.Fuente("dato"), tags=("comp", "comp:profe"))
        ColorResp = (Pal["oro"] if self.RespaldoActivo
                     else (Pal["medio"] if self.RespaldoDisponible
                           else Pal["bajo"]))
        XResp, FinResp = Cajas["respaldo"]
        rect_redondeado(
            self, XResp, 78, FinResp, 100, 11,
            Pal["oro"] if self.RespaldoActivo else Pal["superficie"],
            ColorResp if self.RespaldoDisponible else Pal["borde"], 1,
            ("comp", "comp:respaldo"))
        EtiquetaResp = (self.EtiquetaIA or
                        ("IA 2" if self.RespaldoActivo
                         else ("IA 1" if self.RespaldoDisponible
                               else "IA 1")))
        EtiquetaResp += "  ▾"
        self.create_text(
            (XResp + FinResp) / 2, 89, text=EtiquetaResp,
            fill=Pal["oscuro"] if self.RespaldoActivo else ColorResp,
            font=tokens.Fuente("dato"), tags=("comp", "comp:respaldo"))
        for Nombre in ("resumir", "explicar"):
            Inicio, Fin = Cajas[Nombre]
            Etiqueta = Nombre + " ▾"
            rect_redondeado(
                self, Inicio, 78, Fin, 100, 11,
                Pal["superficie"], Pal["borde"], 1,
                ("comp", f"comp:{Nombre}"))
            self.create_text(
                (Inicio + Fin) / 2, 89, text=Etiqueta,
                fill=Pal["medio"],
                font=tokens.Fuente("dato"), tags=("comp", f"comp:{Nombre}"))
        Dy = max(0, int(self._AltoCampo) - 54)
        AltoNuevo = 128 + Dy
        if int(self.cget("height")) != AltoNuevo:
            self.configure(height=AltoNuevo)
        self.move("comp", 0, Dy)
        self.delete("comp:bg")
        rect_redondeado(self, 0, 6, Ancho, 108 + Dy, 9, Pal["superficie"],
                        Pal["borde"], 1, ("comp", "comp:bg"))
        self.tag_lower("comp:bg")
        self.coords(self._Ventana, 18, 16)
        self.itemconfigure(self._Ventana, width=max(120, Ancho - 138),
                           height=54 + Dy)
        self.tag_raise(self._Ventana)