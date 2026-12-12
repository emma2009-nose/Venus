"""Ventana para configurar las 4 IAs de Venus (proveedor, clave y modelo).

Se abre antes de la ventana principal. Cada slot corresponde a un nodo fijo:

    1  C   Amy  (Contexto / memoria / unificadora)
    2  R1  Lost (Revisora 1)
    3  R2  Vape (Revisora 2)
    4  P   Venus (Principal; la que responde al usuario)

No hay ninguna API ni modelo precargado: el usuario los pone aquí.
"""
import logging
import os
import ssl
import sys
import threading
import tkinter as tk
from tkinter import messagebox

import certifi

from ia.codigo.proveedores import (
    Ids, Roles, CargarTodas, Completa, CrearEstructura,
    GuardarConfig, LeerConfig, TextoFaltantes,
    CarpetaBase, CambiarPerfil, LeerPerfilActivo, PerfilesDisponibles,
    BorrarIAsPerfil, CrearPerfil,
)
from ia.codigo import capacidades
from ia.codigo.web.navegadores import Etiquetas as EtiquetasNavegador
from ..config import (
    Apagado, Borde, ColorError, ColorExito, ColorTexto, Fondo,
    FuenteLectura, FuenteMono, Lila, Oscuro, Panel,
)
from ..system import AbrirConSistema
from ..theme import Cabecera
from .acciones import instalar_listbox, instalar_texto
from .dialogs import PedirTextoDialogo


# En Windows el almacén de certificados puede no tener la CA del proveedor.
# certifi viaja dentro del .exe y se suma a las CAs del sistema.
_CONTEXTO_SSL = ssl.create_default_context()
_CONTEXTO_SSL.load_verify_locations(cafile=certifi.where())


def _GetJson(Url, Token=None):
    """GET a una URL y devuelve el JSON (con la librería estándar)."""
    import json
    import urllib.request

    import urllib.error

    # Sin User-Agent propio, urllib manda "Python-urllib/3.x" y Cloudflare
    # (que protege a Groq y otros) responde 403 Forbidden (error 1010).
    Cabeceras = {
        "Accept": "application/json",
        "User-Agent": "Venus/1.0 (+python-urllib)",
    }
    if Token:
        Cabeceras["Authorization"] = f"Bearer {Token}"
    Peticion = urllib.request.Request(Url, headers=Cabeceras)
    try:
        with urllib.request.urlopen(
                Peticion, timeout=25, context=_CONTEXTO_SSL) as Respuesta:
            return json.loads(Respuesta.read().decode("utf-8"))
    except urllib.error.HTTPError as E:
        try:
            Cuerpo = E.read().decode("utf-8", "replace")[:200]
        except Exception:
            Cuerpo = ""
        raise RuntimeError(f"HTTP {E.code} {E.reason} {Cuerpo}".strip()) from E


def _NombresModelos(Datos):
    """Saca los nombres de modelo de /v1/models o de /api/tags de Ollama."""
    Nombres = []

    def Agregar(Elemento):
        if isinstance(Elemento, dict):
            Nombre = (Elemento.get("id") or Elemento.get("name")
                      or Elemento.get("model"))
        else:
            Nombre = str(Elemento)
        if Nombre:
            Nombres.append(str(Nombre))

    if isinstance(Datos, dict):
        for Clave in ("data", "models"):
            Elementos = Datos.get(Clave)
            if isinstance(Elementos, list):
                for Elemento in Elementos:
                    Agregar(Elemento)
    elif isinstance(Datos, list):
        for Elemento in Datos:
            Agregar(Elemento)
    return sorted(set(Nombres))


UrlLocal = "http://localhost:11434/v1"


def _EsUrlLocal(Base):
    Base = (Base or "").lower()
    return ("localhost" in Base or "127.0.0.1" in Base
            or "0.0.0.0" in Base or "11434" in Base)


def ListarModelos(BaseUrl, Clave, Tipo="api"):
    """Lista los modelos de una API o de una IA local.

    Para IA local intenta primero /api/tags (Ollama) y luego /v1/models; así
    funciona también con LM Studio, llama.cpp, LocalAI, etc.
    """
    Base = (BaseUrl or "").strip().rstrip("/")
    Intentos = []
    if Tipo in ("ollama", "local"):
        Origen = Base[:-3] if Base.endswith("/v1") else Base
        Intentos.append((Origen + "/api/tags", None))
    Intentos.append((Base + "/models", Clave or "ollama"))

    Errores = []
    for Url, Token in Intentos:
        try:
            Modelos = _NombresModelos(_GetJson(Url, Token))
            if Modelos:
                return Modelos
        except Exception as E:
            Errores.append(E)
    if Errores:
        raise Errores[-1]
    return []


class VentanaConfigIA:
    def __init__(self, VentanaPadre, BaseDatos, AlGuardar=None, Obligatoria=False,
                 SoloId=None):
        self.VentanaPadre = VentanaPadre
        self.SoloId = SoloId
        self.BaseDatos = BaseDatos
        self.AlGuardar = AlGuardar
        self.Obligatoria = Obligatoria
        self.Continuar = False
        self._Campos = {}
        self._Estados = {}
        self._Razonamiento = {}
        self._Vision = {}
        self._MenuVision = {}
        self._Modo = {}
        self._ConductorVar = {}
        self._MarcoConductor = {}
        self._SitioWebVar = {}
        self._CampoSitioWeb = {}
        self._MarcoSitioWeb = {}
        self._NavegadorWebVar = {}
        self._NavegadorWebMapa = {}
        self._MarcoNavegador = {}
        self._ChatWebEtiqueta = {}
        self._Capacidades = {}
        self._Nivel = {}
        self._ModoAnterior = {}
        self._CheckRazonamiento = {}
        self._Editor = None
        self.PerfilActual = LeerPerfilActivo()
        self._PerfilVar = None
        self._VarAlias = None
        self._EtiquetasPerfil = {}
        self._EtiquetaPorNombre = {}

        self.VentanaConfig = tk.Toplevel(VentanaPadre)
        self.VentanaConfig.title(
            (f"{Roles[SoloId]['nombre']} · IA adicional"
             if SoloId else "Venus · IAs"))
        self.VentanaConfig.resizable(False, False)
        self.VentanaConfig.configure(bg=Fondo)
        # Con grab_set, si la ventana se quedara detrás del padre, la app
        # entera parecería bloqueada. transient la mantiene delante.
        try:
            if VentanaPadre.winfo_viewable():
                self.VentanaConfig.transient(VentanaPadre)
        except tk.TclError:
            pass

        self.MostrarAlIniciar = tk.BooleanVar(
            master=self.VentanaConfig,
            value=(self.BaseDatos.LeerAjuste("mostrar_config_ias") != "0"),
        )
        self.VerClaves = tk.BooleanVar(master=self.VentanaConfig, value=False)

        self._Construir()
        self._Cargar()
        self._PintarPerfiles()
        self.VentanaConfig.protocol("WM_DELETE_WINDOW", self._Cerrar)
        self._Centrar()
        try:
            self.VentanaConfig.grab_set()
        except tk.TclError:
            pass
        self.VentanaConfig.focus_set()

    def _Construir(self):
        Cabecera(self.VentanaConfig, "ias").pack(anchor="w", padx=14, pady=(10, 0))
        tk.Label(
            self.VentanaConfig,
            text=("Venus 2 · IA de respaldo" if self.SoloId
                  else "Configura tus IAs"),
            font=(FuenteLectura, 17, "bold"), fg=Lila, bg=Fondo,
        ).pack(pady=(2, 0))
        tk.Label(
            self.VentanaConfig,
            text=("Proveedor independiente. No aparece en el mapa ni en el "
                  "menú de editar IAs.\n"
                  "Puede ser API o IA local; Venus lo usará cuando lo elijas."
                  if self.SoloId else
                  "El usuario solo habla con Venus (P); Amy (C), Lost (R1) y "
                  "Vape (R2) trabajan por detrás (Vape es opcional).\n"
                  "URL de ejemplo: https://api.deepseek.com/v1 "
                  "(la base compatible con OpenAI, suele terminar en /v1).\n"
                  "Cada slot puede ser API o IA local; puedes mezclarlos."),
            font=(FuenteLectura, 9), fg=Apagado, bg=Fondo,
            wraplength=940, justify=tk.LEFT,
        ).pack(pady=(2, 8))

        if self.SoloId:
            FilaAlias = tk.Frame(self.VentanaConfig, bg=Fondo)
            FilaAlias.pack(pady=(0, 6))
            tk.Label(
                FilaAlias, text="Nombre visible:", font=(FuenteLectura, 9, "bold"),
                fg=ColorTexto, bg=Fondo,
            ).pack(side=tk.LEFT, padx=(0, 8))
            self._VarAlias = tk.StringVar(
                master=self.VentanaConfig,
                value=Roles[self.SoloId]["nombre"])
            self._CampoAlias = tk.Entry(
                FilaAlias, textvariable=self._VarAlias,
                font=(FuenteMono, 9), width=28,
            )
            self._CampoAlias.pack(side=tk.LEFT)
            instalar_texto(self._CampoAlias, Editable=True)

        if not self.SoloId:
            self._MarcoPerfiles = tk.Frame(self.VentanaConfig, bg=Fondo)
            self._MarcoPerfiles.pack(pady=(0, 6))
            self._ConstruirPerfiles()

        MarcoNivel = tk.Frame(self.VentanaConfig, bg=Fondo)
        if not self.SoloId:
            MarcoNivel.pack(pady=(0, 8))
        tk.Label(
            MarcoNivel, text="Modo de IA:", font=(FuenteLectura, 9, "bold"),
            fg=ColorTexto, bg=Fondo,
        ).pack(side=tk.LEFT, padx=(0, 8))
        NivelActual = (self.BaseDatos.LeerAjuste("modo_ia_nivel")
                       or "medio").lower()
        if NivelActual not in ("alto", "medio", "bajo"):
            NivelActual = "medio"
        self.NivelVar = tk.StringVar(value=NivelActual)
        for TextoNivel, ValorNivel in (("Alto", "alto"), ("Medio", "medio"),
                                        ("Bajo", "bajo")):
            tk.Radiobutton(
                MarcoNivel, text=TextoNivel, variable=self.NivelVar,
                value=ValorNivel, command=self._CambiarNivel,
                font=(FuenteLectura, 9), fg=ColorTexto, bg=Fondo,
                activebackground=Fondo, activeforeground=Lila,
                selectcolor=Panel, highlightthickness=0,
            ).pack(side=tk.LEFT, padx=(0, 4))
        tk.Label(
            MarcoNivel,
            text="Alto: más esfuerzo y detalle · Bajo: respuestas más cortas y rápidas",
            font=(FuenteLectura, 8), fg=Apagado, bg=Fondo,
        ).pack(side=tk.LEFT, padx=(10, 0))

        Marco = tk.Frame(self.VentanaConfig, bg=Fondo)
        Marco.pack(padx=10, pady=(0, 6))
        Vista = (self.SoloId,) if self.SoloId else Ids[:4]
        Columnas = 1 if self.SoloId else 2
        for Indice, IdIA in enumerate(Vista):
            Fila, Columna = divmod(Indice, Columnas)
            self._Tarjeta(Marco, IdIA).grid(
                row=Fila, column=Columna, sticky="nsew", padx=6, pady=6)
        for Columna in range(Columnas):
            Marco.grid_columnconfigure(Columna, weight=1)

        Pie = tk.Frame(self.VentanaConfig, bg=Fondo)
        Pie.pack(padx=14, pady=(2, 10), fill=tk.X)

        if self.SoloId:
            FilaIAs = tk.Frame(Pie, bg=Fondo)
            FilaIAs.pack(fill=tk.X, pady=(0, 6))
            tk.Label(
                FilaIAs, text="IAs de Venus:", font=(FuenteLectura, 9, "bold"),
                fg=ColorTexto, bg=Fondo,
            ).pack(side=tk.LEFT, padx=(0, 8))
            Proveedores = {P.Id: P for P in CargarTodas()}
            for Id in (4, 5, 6, 7):
                Proveedor = Proveedores.get(Id)
                Nombre = ((Proveedor.Alias or Proveedor.Nombre)
                          if Proveedor is not None else f"IA {Id - 3 if Id > 4 else 1}")
                self._Boton(
                    FilaIAs, f"IA {self._NumeroIA(Id)} · {Nombre}",
                    lambda I=Id: self._CambiarIAConfig(I), Compacto=True,
                ).pack(side=tk.LEFT, padx=3)

        Fila1 = tk.Frame(Pie, bg=Fondo)
        Fila1.pack(fill=tk.X, pady=(0, 6))
        self._Boton(Fila1, "Guardar y entrar" if self.Obligatoria else "Guardar",
                    self._GuardarYCerrar).pack(side=tk.LEFT, padx=(0, 6))
        if self.Obligatoria:
            self._Boton(Fila1, "Omitir por ahora",
                        self._Omitir).pack(side=tk.LEFT, padx=(0, 6))
        if not self.SoloId:
            self._Boton(Fila1, "Borrar todas las IAs de este modo",
                        self._BorrarTodo).pack(side=tk.LEFT, padx=6)
        self._Boton(Fila1, "Abrir carpeta de IAs",
                    self._AbrirCarpeta).pack(side=tk.LEFT, padx=6)
        self._Boton(Fila1, "Salir", self._Salir).pack(side=tk.RIGHT)

        Fila2 = tk.Frame(Pie, bg=Fondo)
        Fila2.pack(fill=tk.X)
        tk.Checkbutton(
            Fila2, text="Mostrar claves", variable=self.VerClaves,
            command=self._AlternarClaves, font=(FuenteLectura, 9),
            fg=ColorTexto, bg=Fondo, activebackground=Fondo,
            activeforeground=Lila, selectcolor=Panel, highlightthickness=0,
        ).pack(side=tk.LEFT)
        tk.Checkbutton(
            Fila2, text="Mostrar esta pantalla al iniciar",
            variable=self.MostrarAlIniciar, font=(FuenteLectura, 9),
            fg=ColorTexto, bg=Fondo, activebackground=Fondo,
            activeforeground=Lila, selectcolor=Panel, highlightthickness=0,
        ).pack(side=tk.LEFT, padx=(16, 0))
        tk.Label(
            Fila2,
            text="Sin API ni modelo precargados · prompts y cuadernos en ~/.venus/ias/",
            font=(FuenteLectura, 8), fg=Apagado, bg=Fondo,
        ).pack(side=tk.RIGHT)

    @staticmethod
    def _NumeroIA(Id):
        return 1 if Id == 4 else Id - 3

    def _CambiarIAConfig(self, Id):
        if Id == self.SoloId:
            return
        self._GuardarPerfilActual()
        Padre = self.VentanaPadre
        AlGuardar = self.AlGuardar
        self.VentanaConfig.destroy()
        VentanaConfigIA(
            Padre, self.BaseDatos, AlGuardar=AlGuardar,
            Obligatoria=False, SoloId=Id)

    def _CambiarNivel(self):
        Nivel = self.NivelVar.get()
        if Nivel not in ("alto", "medio", "bajo"):
            Nivel = "medio"
        try:
            self.BaseDatos.GuardarAjuste("modo_ia_nivel", Nivel)
        except Exception:
            logging.exception("No se pudo guardar el modo de IA")

    def _Tarjeta(self, Padre, IdIA):
        Rol = Roles[IdIA]
        Tarjeta = tk.Frame(Padre, bg=Panel, bd=0,
                           highlightbackground=Borde, highlightthickness=1)

        Titulo = f'[{Rol["clave"]}]  {Rol["nombre"]}'
        if IdIA in (3, 5, 6, 7):
            Titulo += " · opcional"
        tk.Label(
            Tarjeta, text=Titulo,
            font=(FuenteLectura, 13, "bold"), fg=Lila, bg=Panel,
        ).grid(row=0, column=0, columnspan=3, sticky="w", padx=10, pady=(8, 0))
        tk.Label(
            Tarjeta, text=Rol["descripcion"],
            font=(FuenteLectura, 8), fg=Apagado, bg=Panel,
        ).grid(row=1, column=0, columnspan=3, sticky="w", padx=10, pady=(0, 6))

        Etiqueta = dict(font=(FuenteLectura, 9), fg=ColorTexto, bg=Panel, anchor="w")

        tk.Label(Tarjeta, text="Proveedor (URL)", **Etiqueta).grid(
            row=2, column=0, sticky="w", padx=(10, 6), pady=2)
        CampoBase = tk.Entry(Tarjeta, font=(FuenteMono, 9), width=44)
        CampoBase.grid(row=2, column=1, columnspan=2, sticky="we",
                       padx=(0, 10), pady=2)

        tk.Label(Tarjeta, text="Clave API", **Etiqueta).grid(
            row=3, column=0, sticky="w", padx=(10, 6), pady=2)
        CampoClave = tk.Entry(Tarjeta, font=(FuenteMono, 9), width=36, show="•")
        CampoClave.grid(row=3, column=1, sticky="we", padx=(0, 6), pady=2)
        self._Boton(
            Tarjeta, "Borrar",
            lambda: CampoClave.delete(0, tk.END), Compacto=True,
        ).grid(row=3, column=2, sticky="e", padx=(0, 10), pady=2)

        tk.Label(Tarjeta, text="Modelo", **Etiqueta).grid(
            row=4, column=0, sticky="w", padx=(10, 6), pady=2)
        CampoModelo = tk.Entry(Tarjeta, font=(FuenteMono, 9), width=32)
        CampoModelo.grid(row=4, column=1, sticky="we", padx=(0, 6), pady=2)
        self._Boton(
            Tarjeta, "Ver modelos",
            lambda: self._VerModelos(IdIA), Compacto=True,
        ).grid(row=4, column=2, sticky="e", padx=(0, 10), pady=2)

        Estado = tk.Label(Tarjeta, text="", font=(FuenteLectura, 8), bg=Panel)
        Estado.grid(row=5, column=0, columnspan=2, sticky="w", padx=10,
                    pady=(4, 0))
        Capacidades = tk.Label(Tarjeta, text="", font=(FuenteLectura, 8),
                               fg=Apagado, bg=Panel, anchor="e")
        Capacidades.grid(row=5, column=2, sticky="e", padx=(0, 10), pady=(4, 0))
        self._Capacidades[IdIA] = Capacidades

        FilaInferior = tk.Frame(Tarjeta, bg=Panel)
        FilaInferior.grid(row=6, column=0, columnspan=3, sticky="we",
                          padx=10, pady=(4, 8))
        tk.Label(
            FilaInferior, text="Modo:", font=(FuenteLectura, 8),
            fg=ColorTexto, bg=Panel,
        ).pack(side=tk.LEFT)
        VarModo = tk.StringVar(master=self.VentanaConfig, value="api")
        for TextoModo, ValorModo in (("API", "api"), ("IA local", "local"),
                                      ("Web", "web")):
            tk.Radiobutton(
                FilaInferior, text=TextoModo, variable=VarModo,
                value=ValorModo, command=lambda: self._CambiarModo(IdIA),
                font=(FuenteLectura, 8), fg=ColorTexto, bg=Panel,
                activebackground=Panel, activeforeground=Lila,
                selectcolor=Panel, highlightthickness=0,
            ).pack(side=tk.LEFT, padx=(4, 0))
        VarRazonamiento = tk.BooleanVar(master=self.VentanaConfig, value=False)
        CheckRazonamiento = tk.Checkbutton(
            FilaInferior, text="Razonamiento off", variable=VarRazonamiento,
            font=(FuenteLectura, 8), fg=ColorTexto, bg=Panel,
            activebackground=Panel, activeforeground=Lila,
            selectcolor=Panel, highlightthickness=0,
        )
        CheckRazonamiento.pack(side=tk.LEFT, padx=(8, 0))
        tk.Label(
            FilaInferior, text="Visión:", font=(FuenteLectura, 8),
            fg=ColorTexto, bg=Panel,
        ).pack(side=tk.LEFT, padx=(8, 0))
        VarVision = tk.StringVar(master=self.VentanaConfig, value="auto")
        MenuVision = tk.OptionMenu(FilaInferior, VarVision,
                                   "auto", "si", "no")
        MenuVision.config(font=(FuenteLectura, 8), fg=ColorTexto, bg=Panel,
                          activebackground=Panel, activeforeground=Lila,
                          highlightthickness=0, bd=0)
        MenuVision["menu"].config(font=(FuenteLectura, 8))
        MenuVision.pack(side=tk.LEFT)
        self._Vision[IdIA] = VarVision
        self._MenuVision[IdIA] = MenuVision
        self._Boton(
            FilaInferior, "Prompts y cuaderno",
            lambda: self._AbrirEditor(IdIA), Compacto=True,
        ).pack(side=tk.RIGHT)
        FilaNivel = tk.Frame(Tarjeta, bg=Panel)
        FilaNivel.grid(row=7, column=0, columnspan=3, sticky="we",
                       padx=10, pady=(0, 8))
        tk.Label(
            FilaNivel, text="Nivel IA:", font=(FuenteLectura, 8),
            fg=ColorTexto, bg=Panel,
        ).pack(side=tk.LEFT)
        VarNivel = tk.StringVar(master=self.VentanaConfig, value="auto")
        for TextoNivel, ValorNivel in (
                ("Auto", "auto"), ("Alto", "alto"), ("Medio", "medio"),
                ("Bajo", "bajo")):
            tk.Radiobutton(
                FilaNivel, text=TextoNivel, variable=VarNivel,
                value=ValorNivel, font=(FuenteLectura, 8), fg=ColorTexto,
                bg=Panel, activebackground=Panel, activeforeground=Lila,
                selectcolor=Panel, highlightthickness=0,
            ).pack(side=tk.LEFT, padx=(4, 0))
        FilaConductor = tk.Frame(Tarjeta, bg=Panel)
        FilaConductor.grid(row=8, column=0, columnspan=3, sticky="we",
                           padx=10, pady=(0, 8))
        tk.Label(
            FilaConductor, text="Tipo de IA:", font=(FuenteLectura, 8),
            fg=ColorTexto, bg=Panel,
        ).pack(side=tk.LEFT)
        VarConductor = tk.StringVar(master=self.VentanaConfig, value="local")
        for TextoC, ValorC in (("Local", "local"), ("API", "api")):
            tk.Radiobutton(
                FilaConductor, text=TextoC, variable=VarConductor,
                value=ValorC, font=(FuenteLectura, 8), fg=ColorTexto,
                bg=Panel, activebackground=Panel, activeforeground=Lila,
                selectcolor=Panel, highlightthickness=0,
            ).pack(side=tk.LEFT, padx=(4, 0))
        self._ConductorVar[IdIA] = VarConductor
        self._MarcoConductor[IdIA] = FilaConductor
        FilaConductor.grid_remove()

        FilaSitioWeb = tk.Frame(Tarjeta, bg=Panel)
        FilaSitioWeb.grid(row=9, column=0, columnspan=3, sticky="we",
                          padx=10, pady=(0, 8))
        tk.Label(
            FilaSitioWeb, text="Sitio web (URL):", font=(FuenteLectura, 9),
            fg=ColorTexto, bg=Panel,
        ).pack(side=tk.LEFT, padx=(0, 6))
        VarSitioWeb = tk.StringVar(master=self.VentanaConfig, value="")
        CampoSitioWeb = tk.Entry(
            FilaSitioWeb, textvariable=VarSitioWeb, font=(FuenteMono, 9))
        CampoSitioWeb.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 6))
        instalar_texto(CampoSitioWeb, Editable=True)
        self._Boton(
            FilaSitioWeb, "Abrir navegador",
            lambda: self._AbrirNavegador(IdIA), Compacto=True,
        ).pack(side=tk.LEFT)
        self._SitioWebVar[IdIA] = VarSitioWeb
        self._CampoSitioWeb[IdIA] = CampoSitioWeb
        self._MarcoSitioWeb[IdIA] = FilaSitioWeb
        FilaSitioWeb.grid_remove()

        FilaNavegador = tk.Frame(Tarjeta, bg=Panel)
        FilaNavegador.grid(row=10, column=0, columnspan=3, sticky="we",
                           padx=10, pady=(0, 8))
        tk.Label(
            FilaNavegador, text="Navegador:", font=(FuenteLectura, 9),
            fg=ColorTexto, bg=Panel,
        ).pack(side=tk.LEFT, padx=(0, 6))
        OpcionesNav = EtiquetasNavegador()
        MapaNav = {Texto: Valor for Texto, Valor in OpcionesNav}
        VarNav = tk.StringVar(master=self.VentanaConfig,
                              value=OpcionesNav[0][0])
        MenuNav = tk.OptionMenu(FilaNavegador, VarNav,
                                *[Texto for Texto, _ in OpcionesNav])
        MenuNav.config(font=(FuenteLectura, 9), fg=ColorTexto, bg=Panel,
                       activebackground=Panel, activeforeground=Lila,
                       highlightthickness=0, bd=0)
        MenuNav["menu"].config(font=(FuenteLectura, 9))
        MenuNav.pack(side=tk.LEFT)
        self._Boton(
            FilaNavegador, "Chats web…",
            lambda: self._AbrirChatsWeb(IdIA), Compacto=True,
        ).pack(side=tk.LEFT, padx=(8, 0))
        EtiquetaChat = tk.Label(
            FilaNavegador, text="", font=(FuenteLectura, 8),
            fg=Apagado, bg=Panel)
        EtiquetaChat.pack(side=tk.LEFT, padx=(8, 0))
        self._ChatWebEtiqueta[IdIA] = EtiquetaChat
        self._NavegadorWebVar[IdIA] = VarNav
        self._NavegadorWebMapa[IdIA] = MapaNav
        self._MarcoNavegador[IdIA] = FilaNavegador
        FilaNavegador.grid_remove()

        self._Nivel[IdIA] = VarNivel
        self._Razonamiento[IdIA] = VarRazonamiento
        self._Modo[IdIA] = VarModo
        self._CheckRazonamiento[IdIA] = CheckRazonamiento

        Tarjeta.grid_columnconfigure(1, weight=1)
        Tarjeta.grid_columnconfigure(2, minsize=86)
        self._Campos[IdIA] = {
            "base": CampoBase, "clave": CampoClave, "modelo": CampoModelo,
        }
        for Campo in (CampoBase, CampoClave, CampoModelo):
            instalar_texto(Campo, Editable=True)
        self._Estados[IdIA] = Estado
        return Tarjeta

    def _Boton(self, Padre, Texto, Comando, Compacto=False):
        return tk.Button(
            Padre, text=f"[ {Texto} ]", command=Comando,
            font=(FuenteLectura, 8 if Compacto else 9, "bold"),
            fg=Lila, bg=Panel, activebackground=Lila, activeforeground=Oscuro,
            bd=0, padx=6, pady=2,
        )

    def _Cargar(self):
        for Proveedor in CargarTodas():
            if Proveedor.Id not in self._Campos:
                continue
            Campos = self._Campos[Proveedor.Id]
            if self.SoloId == Proveedor.Id and self._VarAlias is not None:
                self._VarAlias.set(
                    Proveedor.Alias or Roles[Proveedor.Id]["nombre"])
            for Clave, Valor in (
                ("base", Proveedor.BaseUrl),
                ("clave", Proveedor.ApiKey),
                ("modelo", Proveedor.Modelo),
            ):
                Campos[Clave].delete(0, tk.END)
                if Valor:
                    Campos[Clave].insert(0, Valor)
            EsLocal = Proveedor.Tipo == "local"
            if Proveedor.Tipo == "local":
                Modo = "local"
            elif Proveedor.Tipo == "web":
                Modo = "web"
            else:
                Modo = "api"
            self._Modo[Proveedor.Id].set(Modo)
            self._ModoAnterior[Proveedor.Id] = Modo
            self._ConductorVar[Proveedor.Id].set(
                Proveedor.Conductor if Proveedor.Conductor in ("local", "api")
                else "local")
            self._SitioWebVar[Proveedor.Id].set(Proveedor.SitioWeb)
            self._ActualizarCapacidades(Proveedor.Id)
            self._ActualizarChatWeb(Proveedor.Id)
            MapaNav = self._NavegadorWebMapa.get(Proveedor.Id, {})
            ValorNav = getattr(Proveedor, "NavegadorWeb", "") or ""
            TextoNav = next((T for T, V in MapaNav.items() if V == ValorNav), None)
            if TextoNav is None:
                TextoNav = next(iter(MapaNav), "")
            self._NavegadorWebVar[Proveedor.Id].set(TextoNav)
            self._Razonamiento[Proveedor.Id].set(
                Proveedor.Razonamiento == "off")
            Vision = getattr(Proveedor, "Vision", "auto")
            self._Vision[Proveedor.Id].set(
                Vision if Vision in ("auto", "si", "no") else "auto")
            self._MenuVision[Proveedor.Id].config(
                state="disabled" if Modo == "web" else "normal")
            self._Nivel[Proveedor.Id].set(
                Proveedor.Modo if Proveedor.Modo in ("auto", "alto", "medio", "bajo")
                else "auto")
            self._CheckRazonamiento[Proveedor.Id].config(
                state="disabled" if EsLocal or Modo == "web" else "normal")
            self._AplicarModoVista(Proveedor.Id, Modo)
            self._PintarEstado(Proveedor.Id)

    def _ActualizarChatWeb(self, IdIA):
        Etiqueta = self._ChatWebEtiqueta.get(IdIA)
        if Etiqueta is None:
            return
        try:
            Nombre = (getattr(LeerConfig(IdIA), "ChatWeb", "") or "").strip()
            Etiqueta.config(text=(f"chat: {Nombre}" if Nombre
                                  else "chat: (nuevo)"))
        except Exception:
            pass

    def _AbrirChatsWeb(self, IdIA):
        from .chats_web import VentanaChatsWeb
        VentanaChatsWeb(self.VentanaConfig, IdIA,
                        AlCambiar=lambda: self._ActualizarChatWeb(IdIA))

    def _ActualizarCapacidades(self, IdIA):
        """Muestra contexto/visión/fortaleza del modelo de la tarjeta."""
        Etiqueta = self._Capacidades.get(IdIA)
        if Etiqueta is None:
            return
        try:
            from types import SimpleNamespace
            Campos = self._Campos[IdIA]
            Modo = self._Modo[IdIA].get()
            Tipo = ("local" if Modo == "local"
                    else ("web" if Modo == "web" else "api"))
            Falso = SimpleNamespace(
                Modelo=Campos["modelo"].get().strip(),
                SitioWeb=self._SitioWebVar[IdIA].get().strip(),
                Tipo=Tipo)
            Etiqueta.config(text=capacidades.Describir(Falso))
        except Exception:
            logging.exception("No se pudieron calcular las capacidades")

    def _Estado(self, IdIA):
        Campos = self._Campos[IdIA]
        Base = Campos["base"].get().strip()
        Clave = Campos["clave"].get().strip()
        Modelo = Campos["modelo"].get().strip()
        Modo = self._Modo[IdIA].get()
        if Modo == "web":
            Sitio = (self._SitioWebVar[IdIA].get().strip() or Base)
            if Sitio:
                return True, "[+] Web lista", ColorExito
            if IdIA in (3, 5) and not Sitio:
                return False, "[·] opcional (sin configurar)", Apagado
            return False, "[!] Web: falta el sitio web (URL)", ColorError
        Etiqueta = "IA local" if Modo == "local" else "API"
        if Base and Clave and Modelo:
            return True, f"[+] {Etiqueta} lista", ColorExito
        if IdIA in (3, 5) and not (Base or Clave or Modelo):
            return False, "[·] opcional (sin configurar)", Apagado
        Faltan = []
        if not Base:
            Faltan.append("URL")
        if not Clave:
            Faltan.append("clave")
        if not Modelo:
            Faltan.append("modelo")
        return False, f"[!] {Etiqueta}: falta " + ", ".join(Faltan), ColorError

    def _PintarEstado(self, IdIA):
        _Ok, Texto, Color = self._Estado(IdIA)
        self._Estados[IdIA].config(text=Texto, fg=Color)

    def _ConstruirPerfiles(self):
        for Hijo in list(self._MarcoPerfiles.winfo_children()):
            Hijo.destroy()
        self._EtiquetasPerfil = {}
        self._EtiquetaPorNombre = {}
        tk.Label(
            self._MarcoPerfiles, text="Modo de IAs:",
            font=(FuenteLectura, 10, "bold"), fg=ColorTexto, bg=Fondo,
        ).pack(side=tk.LEFT, padx=(0, 8))

        Usadas = set()
        Opciones = []
        for Perfil in PerfilesDisponibles():
            Etiqueta = Perfil["etiqueta"]
            if Etiqueta in Usadas:
                Etiqueta = f'{Etiqueta} ({Perfil["nombre"]})'
            Usadas.add(Etiqueta)
            self._EtiquetasPerfil[Etiqueta] = Perfil["nombre"]
            self._EtiquetaPorNombre[Perfil["nombre"]] = Etiqueta
            Opciones.append(Etiqueta)
        if not Opciones:
            Opciones = ["—"]

        Actual = self._EtiquetaPorNombre.get(
            self.PerfilActual, Opciones[0] if Opciones else "")
        self._PerfilVar = tk.StringVar(master=self.VentanaConfig, value=Actual)
        Menu = tk.OptionMenu(
            self._MarcoPerfiles, self._PerfilVar, *Opciones,
            command=self._CambiarPerfilDesdeMenu,
        )
        Menu.config(
            bg=Panel, fg=Lila, activebackground=Lila, activeforeground=Oscuro,
            bd=0, highlightthickness=1, highlightbackground=Borde,
            font=(FuenteLectura, 9, "bold"), padx=6, pady=2, width=18,
        )
        Menu["menu"].config(
            bg=Panel, fg=ColorTexto, activebackground=Lila,
            activeforeground=Oscuro, font=(FuenteLectura, 9), tearoff=0,
        )
        Menu.pack(side=tk.LEFT)
        self._Boton(
            self._MarcoPerfiles, "+ Nuevo", self._NuevoPerfil,
        ).pack(side=tk.LEFT, padx=(8, 0))

    def _PintarPerfiles(self):
        if self._PerfilVar is None:
            return
        Etiqueta = self._EtiquetaPorNombre.get(self.PerfilActual)
        if Etiqueta:
            self._PerfilVar.set(Etiqueta)

    def _CambiarPerfilDesdeMenu(self, Etiqueta):
        Nombre = self._EtiquetasPerfil.get(Etiqueta)
        if not Nombre or Nombre == self.PerfilActual:
            return
        self._SeleccionarPerfil(Nombre)
        self._PintarPerfiles()

    def _GuardarPerfilActual(self):
        """Escribe las tarjetas en el modo activo, sin avisos ni validación."""
        for IdIA in list(self._Campos):
            Campos = self._Campos[IdIA]
            GuardarConfig(
                IdIA,
                BaseUrl=Campos["base"].get().strip(),
                ApiKey=Campos["clave"].get().strip(),
                Modelo=Campos["modelo"].get().strip(),
                Alias=(self._VarAlias.get().strip()
                       if self.SoloId and self._VarAlias is not None else None),
                Razonamiento=("off" if self._Razonamiento[IdIA].get() else "auto"),
                Vision=self._Vision[IdIA].get(),
                Tipo=("local" if self._Modo[IdIA].get() == "local"
                      else ("web" if self._Modo[IdIA].get() == "web" else "api")),
                Modo=self._Nivel[IdIA].get(),
                Conductor=self._ConductorVar[IdIA].get(),
                SitioWeb=self._SitioWebVar[IdIA].get().strip(),
                NavegadorWeb=(self._NavegadorWebMapa.get(IdIA, {})
                              .get(self._NavegadorWebVar[IdIA].get(), "")),
            )
            self._ActualizarCapacidades(IdIA)

    def _SeleccionarPerfil(self, Nombre):
        if Nombre == self.PerfilActual:
            return
        self._GuardarPerfilActual()
        if not CambiarPerfil(Nombre):
            return
        self.PerfilActual = Nombre
        self._Cargar()
        self._PintarPerfiles()
        if self.AlGuardar:
            try:
                self.AlGuardar()
            except Exception:
                logging.exception("Falló al avisar del cambio de modo de IAs")

    def _NuevoPerfil(self):
        Texto = PedirTextoDialogo(
            self.VentanaConfig, "Nuevo modo",
            "Nombre del nuevo modo:", Inicial="")
        if Texto is None:
            return
        self._GuardarPerfilActual()
        Nombre = CrearPerfil(Texto)
        if not Nombre:
            messagebox.showerror(
                "IAs", "Ese nombre ya existe o no es válido.",
                parent=self.VentanaConfig)
            return
        if not CambiarPerfil(Nombre):
            return
        self.PerfilActual = Nombre
        self._ConstruirPerfiles()
        self._Cargar()
        self._PintarPerfiles()
        if self.AlGuardar:
            try:
                self.AlGuardar()
            except Exception:
                logging.exception("Falló al avisar del nuevo modo de IAs")

    def _Guardar(self):
        self._GuardarPerfilActual()
        for IdIA in list(self._Campos):
            self._PintarEstado(IdIA)
        self.BaseDatos.GuardarAjuste(
            "mostrar_config_ias", "1" if self.MostrarAlIniciar.get() else "0")
        if self.AlGuardar:
            try:
                self.AlGuardar()
            except Exception:
                logging.exception("Falló al avisar del cambio de configuración")
        if not Completa():
            if self.Obligatoria:
                messagebox.showwarning(
                    "IAs", "Faltan datos en: " + TextoFaltantes() +
                    ".\n\nCompleta Amy (C), Lost (R1) y Venus (P); "
                    "Vape (R2) es opcional.",
                    parent=self.VentanaConfig,
                )
                return False
        return True

    def _GuardarYCerrar(self):
        if not self._Guardar():
            return
        self.Continuar = True
        self.VentanaConfig.destroy()
        self._QuitarRaizSiToca()

    def _Omitir(self):
        """Entra a la app sin configurar las IAs; el chat avisará al enviar."""
        self.BaseDatos.GuardarAjuste(
            "mostrar_config_ias", "1" if self.MostrarAlIniciar.get() else "0")
        self.Continuar = True
        self.VentanaConfig.destroy()
        self._QuitarRaizSiToca()

    def _Cerrar(self):
        if self.Obligatoria:
            self.Continuar = Completa()
        self.VentanaConfig.destroy()
        self._QuitarRaizSiToca()

    def _Salir(self):
        self.Continuar = False
        self.VentanaConfig.destroy()
        self._QuitarRaizSiToca()

    def _QuitarRaizSiToca(self):
        if self.Obligatoria:
            try:
                self.VentanaPadre.quit()
            except tk.TclError:
                pass

    def _BorrarTodo(self):
        Etiqueta = next(
            (P["etiqueta"] for P in PerfilesDisponibles()
             if P["nombre"] == self.PerfilActual),
            self.PerfilActual,
        )
        if not messagebox.askyesno(
            "IAs",
            f"¿Borrar todas las IAs (APIs y modelos) de «{Etiqueta}»?\n\n"
            "Solo se borran las de este modo. No se tocan los prompts, "
            "los cuadernos ni los otros modos.",
            parent=self.VentanaConfig,
        ):
            return
        if not BorrarIAsPerfil(self.PerfilActual):
            return
        for IdIA in list(self._Campos):
            for Campo in self._Campos[IdIA].values():
                Campo.delete(0, tk.END)
            self._Razonamiento[IdIA].set(False)
            self._Modo[IdIA].set("api")
            self._ModoAnterior[IdIA] = "api"
            self._CheckRazonamiento[IdIA].config(state="normal")
            self._PintarEstado(IdIA)

    def _AbrirCarpeta(self):
        try:
            CrearEstructura(1)
            AbrirConSistema(CarpetaBase())
        except Exception as E:
            logging.exception("No se pudo abrir la carpeta de IAs")
            messagebox.showerror("IAs", f"No se pudo abrir la carpeta:\n\n{E}",
                                 parent=self.VentanaConfig)

    def _AbrirEditor(self, IdIA):
        from .promptos import VentanaPromptos
        try:
            Modo = self.BaseDatos.LeerAjuste("modo_ia") or "normal"
        except Exception:
            Modo = "normal"
        try:
            if self._Editor is not None and self._Editor.Ventana.winfo_exists():
                self._Editor.Cerrar()
        except tk.TclError:
            pass
        self._Editor = VentanaPromptos(
            self.VentanaConfig, IdInicial=IdIA, Modo=Modo)

    def _RecuperarGrab(self):
        """Vuelve a dejar esta ventana como modal tras cerrar una hija."""
        try:
            if self.VentanaConfig.winfo_exists():
                self.VentanaConfig.grab_set()
        except tk.TclError:
            pass

    def _AlternarClaves(self):
        Mostrar = "" if self.VerClaves.get() else "•"
        for Campos in self._Campos.values():
            Campos["clave"].config(show=Mostrar)

    def _AplicarModoVista(self, IdIA, Modo):
        """Muestra la seccion web (Tipo de IA + Sitio web) solo en modo Web."""
        Web = Modo == "web"
        for Dicc in (self._MarcoConductor, self._MarcoSitioWeb,
                     self._MarcoNavegador):
            Marco = Dicc.get(IdIA)
            if Marco is None:
                continue
            if Web:
                Marco.grid()
            else:
                Marco.grid_remove()

    def _CambiarModo(self, IdIA):
        """Cambia el slot entre API, IA local y Web."""
        Modo = self._Modo[IdIA].get()
        if Modo == self._ModoAnterior.get(IdIA):
            return
        self._ModoAnterior[IdIA] = Modo
        self._AplicarModoVista(IdIA, Modo)
        Campos = self._Campos[IdIA]
        if Modo == "web":
            self._CheckRazonamiento[IdIA].config(state="disabled")
            self._PintarEstado(IdIA)
            return
        Campos["modelo"].delete(0, tk.END)
        if Modo == "local":
            Base = Campos["base"].get().strip()
            if not Base or not _EsUrlLocal(Base):
                Campos["base"].delete(0, tk.END)
                Campos["base"].insert(0, UrlLocal)
                Campos["clave"].delete(0, tk.END)
                Campos["clave"].insert(0, "ollama")
            self._Razonamiento[IdIA].set(False)
            self._CheckRazonamiento[IdIA].config(state="disabled")
            self._PintarEstado(IdIA)
            self._VerModelos(IdIA)
        else:
            if _EsUrlLocal(Campos["base"].get().strip()):
                Campos["base"].delete(0, tk.END)
                Campos["clave"].delete(0, tk.END)
            self._CheckRazonamiento[IdIA].config(state="normal")
            self._PintarEstado(IdIA)

    def _AbrirNavegador(self, IdIA):
        """Abre el navegador de Venus: el mismo perfil que usa el modo Web."""
        Url = (self._SitioWebVar[IdIA].get().strip()
               or self._Campos[IdIA]["base"].get().strip())
        if not Url:
            messagebox.showinfo("Web", "Escribe primero el sitio web (URL).",
                                parent=self.VentanaConfig)
            return
        self._GuardarPerfilActual()
        try:
            from ia.codigo.web.motor_web import (
                CargarAdaptador, MotorWeb, SitioDeUrl)
            Proveedor = next((P for P in CargarTodas() if P.Id == IdIA), None)
            if Proveedor is None:
                raise RuntimeError(f"No existe el proveedor {IdIA}.")
            MotorWeb(Proveedor, CargarAdaptador(SitioDeUrl(Url))).AbrirSesion()
            self._Estados[IdIA].config(
                text="[+] Navegador de Venus abierto. Inicia sesión ahí y ciérralo.",
                fg=ColorExito)
        except Exception as E:
            logging.exception("No se pudo abrir el navegador de Venus")
            messagebox.showerror(
                "Web", f"No se pudo abrir el navegador:\n{E}",
                parent=self.VentanaConfig)

    def _VerModelos(self, IdIA, Campo="modelo"):
        Campos = self._Campos[IdIA]
        Base = Campos["base"].get().strip()
        Clave = Campos["clave"].get().strip()
        Tipo = "local" if self._Modo[IdIA].get() == "local" else "api"
        if not Base or not Clave:
            messagebox.showinfo("IAs", "Escribe la URL del proveedor y la clave primero.",
                                parent=self.VentanaConfig)
            return
        self._Estados[IdIA].config(text="[·] consultando modelos…", fg=Apagado)

        def Tarea():
            try:
                Modelos = ListarModelos(Base, Clave, Tipo)
            except Exception as E:
                logging.exception("No se pudieron listar los modelos de %s", Base)
                Error = str(E)[:70]

                def MostrarError(Texto=Error, Id=IdIA):
                    self._Estados[Id].config(text=f"[!] {Texto}", fg=ColorError)

                self._LlamarSeguro(MostrarError)
                return
            self._LlamarSeguro(lambda: self._ElegirModelo(IdIA, Modelos, Campo))

        threading.Thread(target=Tarea, daemon=True).start()

    def _LlamarSeguro(self, Funcion):
        try:
            if self.VentanaConfig.winfo_exists():
                self.VentanaConfig.after(0, Funcion)
        except (tk.TclError, RuntimeError):
            pass

    def _ElegirModelo(self, IdIA, Modelos, Campo="modelo"):
        if not Modelos:
            messagebox.showinfo("IAs", "El proveedor no devolvió modelos. "
                                       "Escribe el nombre a mano.",
                                parent=self.VentanaConfig)
            self._PintarEstado(IdIA)
            return

        Ventana = tk.Toplevel(self.VentanaConfig)
        Ventana.title("Modelos disponibles")
        Ventana.configure(bg=Fondo)
        Ventana.resizable(False, False)
        Cabecera(Ventana, "modelos").pack(anchor="w", padx=10, pady=(8, 0))
        tk.Label(Ventana, text=f"Modelos de {Roles[IdIA]['clave']}",
                 font=(FuenteLectura, 12, "bold"), fg=Lila, bg=Fondo).pack(pady=(2, 6))

        Marco = tk.Frame(Ventana, bg=Fondo)
        Marco.pack(padx=10, pady=4)
        Lista = tk.Listbox(Marco, height=15, width=58, font=(FuenteMono, 9),
                           bg=Panel, fg=ColorTexto, selectbackground=Lila,
                           selectforeground=Oscuro, highlightthickness=1,
                           highlightbackground=Borde)
        Barra = tk.Scrollbar(Marco, orient="vertical", command=Lista.yview)
        Lista.configure(yscrollcommand=Barra.set)
        Barra.pack(side=tk.RIGHT, fill=tk.Y)
        Lista.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        for Modelo in Modelos:
            Lista.insert(tk.END, Modelo)

        def Usar(_Evento=None):
            Seleccion = Lista.curselection()
            if not Seleccion:
                return
            Elegido = Lista.get(Seleccion[0])
            Entrada = self._Campos[IdIA].get(Campo)
            if Entrada is None:
                Ventana.destroy()
                return
            Entrada.delete(0, tk.END)
            Entrada.insert(0, Elegido)
            self._PintarEstado(IdIA)
            Ventana.destroy()

        Lista.bind("<Double-Button-1>", Usar)
        instalar_listbox(Lista, Acciones=[("Usar", lambda: Usar())])
        Botones = tk.Frame(Ventana, bg=Fondo)
        Botones.pack(pady=(4, 10))
        self._Boton(Botones, "Usar", Usar, Compacto=False).pack(side=tk.LEFT, padx=4)
        self._Boton(Botones, "Cancelar", Ventana.destroy, Compacto=False).pack(
            side=tk.LEFT, padx=4)
        Ventana.protocol("WM_DELETE_WINDOW", Ventana.destroy)
        Ventana.transient(self.VentanaConfig)
        try:
            Ventana.grab_set()
        except tk.TclError:
            pass

        def AlCerrarModelos(Evento=None):
            if Evento is not None and Evento.widget is not Ventana:
                return
            self._RecuperarGrab()

        Ventana.bind("<Destroy>", AlCerrarModelos, add="+")

    def _Centrar(self):
        self.VentanaConfig.update_idletasks()
        Ancho = max(self.VentanaConfig.winfo_reqwidth(), 980)
        Alto = max(self.VentanaConfig.winfo_reqheight(), 640)
        X = (self.VentanaConfig.winfo_screenwidth() - Ancho) // 2
        Y = (self.VentanaConfig.winfo_screenheight() - Alto) // 3
        self.VentanaConfig.geometry(f"{Ancho}x{Alto}+{max(X, 0)}+{max(Y, 0)}")