import ipaddress
import math
import sys
import time
import tkinter as tk
import tkinter.font as tkfont
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

from ia.codigo.proveedores import CargarTodas, Completa, EtiquetaPerfilActivo

from .. import state
from ..config import RutaManuales, VersionApp
from ..rag import Extensiones as ExtensionesManual
from .kit import BotonCanvas, Enlace, Lienzo, tokens
from .kit.lienzo import linea, punto, rect, rect_redondeado, texto

_Dias = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")
_Meses = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
          "agosto", "septiembre", "octubre", "noviembre", "diciembre")


class Inicio(Lienzo):
    # Capacidad de planetas (manuales) por anillo: exterior, medio e interior.
    AnillosPlanetas = ((1.0, 16), (0.74, 12), (0.48, 8))
    MaxPlanetasManuales = sum(Capacidad for _F, Capacidad in AnillosPlanetas)
    def __init__(self, Master, BaseDatos, AlConsola=None, AlManuales=None,
                 AlAjustes=None, AlHistorial=None, AlTema=None,
                 AlCalendario=None, AlCuadernos=None, AlIA=None):
        self.BaseDatos = BaseDatos
        self.AlConsola = AlConsola
        self.AlManuales = AlManuales
        self.AlAjustes = AlAjustes
        self.AlHistorial = AlHistorial
        self.AlTema = AlTema
        self.AlIA = AlIA
        self.AlCalendario = AlCalendario
        self.AlCuadernos = AlCuadernos
        self._Focos = []
        self._IndiceFoco = -1
        self._RailActivo = 0
        self._HoraId = None
        self._AnimacionOrbitaId = None
        self._OrbitaNodos = []
        self._UltimoTiempoOrbita = None
        super().__init__(Master)
        self.al_redimensionar = self.dibujar
        self.bind("<Tab>", lambda E: self._MoverFoco(1))
        if sys.platform.startswith("linux"):
            self.bind("<ISO_Left_Tab>", lambda E: self._MoverFoco(-1))
        else:
            self.bind("<Shift-Tab>", lambda E: self._MoverFoco(-1))
        self.bind("<Return>", self._Activar)
        self.bind("<space>", self._Activar)
        self.bind("<Button-1>", self._FondoPulsado, add="+")
        self.bind("<Destroy>",
                  lambda E: self._DetenerAnimacionOrbita()
                  if E.widget is self else None, add="+")
        self.dibujar()

    def _Datos(self):
        Ahora = datetime.now()
        self._Hora = Ahora.strftime("%H:%M")
        if Ahora.hour < 12:
            self._Saludo = "Buenos días,"
        elif Ahora.hour < 20:
            self._Saludo = "Buenas tardes,"
        else:
            self._Saludo = "Buenas noches,"
        Nombre = (state.NombreUsuario or "venus").strip() or "venus"
        self._Nombre = Nombre[:1].upper() + Nombre[1:]
        try:
            self._Perfil = EtiquetaPerfilActivo()
        except Exception:
            self._Perfil = "Sin perfil"
        if self._Perfil == "ninguno":
            self._Perfil = "Sin perfil"
        try:
            self._Agentes = [(P.Rol, P.Nombre, P.Modelo, P.Lista())
                             for P in CargarTodas() if P.Id in (1, 2, 3, 4)]
        except Exception:
            self._Agentes = []
        self._Manuales = self._LeerManuales()
        self._Conversaciones = self._LeerConversaciones()
        self._Tipos = {
            "TXT": sum(1 for Nombre, _B in self._Manuales if Nombre.lower().endswith(".txt")),
            "DOCX": sum(1 for Nombre, _B in self._Manuales if Nombre.lower().endswith(".docx")),
        }
        self._Modo = self._ModoConexion()
        self._Estado, self._ColorEstado = self._EstadoIAs()

    @staticmethod
    def _EsLocal(Perfil):
        """True si el perfil apunta a un modelo en esta máquina o en la red local."""
        try:
            Partes = urlsplit(Perfil.BaseUrl or "")
            Host = (Partes.hostname or "").lower()
            Puerto = Partes.port or 0
        except ValueError:
            return False
        if Host in ("localhost", "127.0.0.1", "::1", "0.0.0.0") or Puerto == 11434:
            return True
        if str(getattr(Perfil, "Tipo", "api")).strip().lower() != "local":
            return False
        # «tipo: local» solo cuenta si la URL es de la red privada; un dominio
        # público con ese tipo es una configuración vieja y en realidad es API.
        if Host.endswith((".local", ".lan", ".home")):
            return True
        try:
            return ipaddress.ip_address(Host).is_private
        except ValueError:
            return False

    def _ModoConexion(self):
        """«web», «api», «local» o mezcla, según las IAs que usa Venus.

        El modo web no es una API: si P usa la interfaz de un sitio, el chip
        de Inicio debe decir «web» en vez de «api».
        """
        try:
            Todas = [P for P in CargarTodas() if P.Id in (1, 2, 3, 4)]
        except Exception:
            Todas = []
        Perfiles = [P for P in Todas if (P.BaseUrl or "").strip()]
        if not Perfiles:
            return "api"
        Webs = [P for P in Todas
                if str(getattr(P, "Tipo", "")).strip().lower() == "web"]
        if Webs:
            return "web" if len(Webs) == len(Perfiles) else "web&api"
        Locales = sum(1 for P in Perfiles if self._EsLocal(P))
        if Locales == 0:
            return "api"
        if Locales == len(Perfiles):
            return "local"
        return "api&local"

    @staticmethod
    def _EstadoIAs():
        try:
            if Completa():
                return "sistema en línea", tokens.Paleta()["verde"]
            if Completa((4,)):
                return "modo normal", tokens.Paleta()["oro"]
        except Exception:
            pass
        return "faltan IAs", tokens.Paleta()["rojo"]

    def _LeerManuales(self):
        Archivos = []
        try:
            Carpeta = Path(RutaManuales)
            if Carpeta.is_dir():
                for Ruta in Carpeta.rglob("*"):
                    if not Ruta.is_file():
                        continue
                    if Ruta.suffix.lower() not in ExtensionesManual:
                        continue
                    Relativa = Ruta.relative_to(Carpeta)
                    if Ruta.name.startswith("~$") or any(
                            Parte.startswith(".") for Parte in Relativa.parts):
                        continue
                    try:
                        Archivos.append((Ruta.name, Ruta.stat().st_size))
                    except OSError:
                        continue
        except Exception:
            return []
        Archivos.sort(key=lambda Par: Par[0].lower())
        return Archivos

    def _LeerConversaciones(self):
        try:
            return self.BaseDatos.ListarConversaciones()[:3]
        except Exception:
            return []

    @staticmethod
    def _Recortar(Texto, Limite):
        Texto = " ".join((Texto or "").split())
        return Texto if len(Texto) <= Limite else Texto[:Limite - 1].rstrip() + "…"

    def _RecortarAncho(self, Texto, Rol, Ancho):
        """Recorta con «…» hasta que quepa en Ancho píxeles (una sola línea)."""
        Texto = " ".join((Texto or "").split())
        if tokens.AnchoTexto(self, Texto, Rol) <= Ancho:
            return Texto
        while Texto and tokens.AnchoTexto(self, Texto + "…", Rol) > Ancho:
            Texto = Texto[:-1].rstrip()
        return (Texto + "…") if Texto else "…"

    @staticmethod
    def _Cuando(Creado):
        try:
            Momento = datetime.strptime(Creado, "%Y-%m-%d %H:%M:%S")
        except (TypeError, ValueError):
            return ""
        Hoy = datetime.now().date()
        if Momento.date() == Hoy:
            return f"hoy, {Momento:%H:%M}"
        if (Hoy - Momento.date()).days == 1:
            return f"ayer, {Momento:%H:%M}"
        return Momento.strftime("%d/%m")

    @staticmethod
    def _Tamano(Bytes):
        if Bytes >= 1_048_576:
            return f"{Bytes / 1_048_576:.1f} MB"
        return f"{max(1, round(Bytes / 1024))} KB"

    def dibujar(self, Ancho=None, Alto=None):
        if Ancho is None or Ancho <= 1:
            Ancho = max(self.winfo_width(), 1000)
        if Alto is None or Alto <= 1:
            Alto = max(self.winfo_height(), 680)
        self._DetenerAnimacionOrbita()
        self._Datos()
        Pal = tokens.Paleta()
        self.paleta = Pal
        self.configure(bg=Pal["fondo"])
        self.delete("all")
        self._Focos = []
        self._IndiceFoco = -1
        self._HoraId = None

        self.Rail = tokens.u(self, 56)
        self.Ancho = Ancho
        self.Izquierda = self.Rail + tokens.u(self, 24)
        self.Derecha = Ancho - tokens.u(self, 28)
        self.Cabecera = tokens.u(self, 76)
        self.Pie = Alto - tokens.u(self, 36)
        Util = max(tokens.u(self, 240), self.Pie - self.Cabecera)
        self.FinConsola = self.Cabecera + int(Util * 0.48)
        self.FinArchivo = self.Cabecera + int(Util * 0.78)

        self._DibujarRail(self.Rail, Alto, Pal)
        self._DibujarCabecera(Pal)
        self._DibujarConsola(Pal)
        self._DibujarArchivo(Pal)
        self._DibujarActividad(Pal)
        self._DibujarPie(Alto, Pal)

    def _Metrica(self, Rol, Clave):
        Cache = getattr(self, "_Metricas", None)
        if Cache is None:
            Cache = self._Metricas = {}
        if (Rol, Clave) not in Cache:
            Fuente = tkfont.Font(root=self, font=tokens.Fuente(Rol))
            Cache[(Rol, Clave)] = Fuente.metrics(Clave)
        return Cache[(Rol, Clave)]

    def _T(self, X, Y, Texto, Rol="cuerpo", Color=None, Anchor="w",
           Ancho=0, Justify="left", Tags=()):
        """texto() con Y = línea base (el lienzo no tiene anclaje de base)."""
        Asc = self._Metrica(Rol, "ascent")
        # «w»/«e»: Y es la línea base. «n»/«s»: Y es el borde (arriba/abajo),
        # que es como se colocan las etiquetas de los nodos de la órbita.
        Mapa = {"w": ("nw", -Asc), "e": ("ne", -Asc), "n": ("n", 0),
                "s": ("s", 0), "nw": ("nw", -Asc)}
        TkAnchor, Dy = Mapa.get(Anchor, ("nw", -Asc))
        return texto(self, X, Y + Dy, Texto, Rol, Color, TkAnchor,
                     Ancho=Ancho, Justify=Justify, Tags=Tags)

    def _DibujarRail(self, Rail, Alto, Pal):
        ColorRail = Pal["superficie"] if Pal.get("tema") == "blueberry" else Pal["fondo"]
        rect(self, 0, 0, Rail, Alto, ColorRail)
        linea(self, Rail, 0, Rail, Alto, Pal["borde"])
        self._T(Rail / 2, tokens.u(self, 12), "V", "hero", Pal["oro"], "n")
        Centro = Rail / 2
        Nav = (
            ("Consola", self._IconoConsola),
            ("Manuales", self._IconoLibro),
            ("Cuadernos", self._IconoCuadernos),
            ("Calendario", self._IconoCalendario),
            ("Ajustes", self._IconoEngranaje),
        )
        for Indice, (Nombre, Icono) in enumerate(Nav):
            Y = tokens.u(self, 96) + Indice * tokens.u(self, 44)
            Activo = Indice == getattr(self, "_RailActivo", 0)
            if Activo:
                rect(self, Centro - tokens.u(self, 15), Y - tokens.u(self, 15),
                     Centro + tokens.u(self, 15), Y + tokens.u(self, 15),
                     Pal["superficie"], Pal["bordeFuerte"], 1)
                rect(self, tokens.u(self, 6), Y - tokens.u(self, 8),
                     tokens.u(self, 8), Y + tokens.u(self, 8), Pal["oro"])
            Color = Pal["oro"] if Activo else Pal["medio"]
            Icono(Centro - 12, Y - 12, Color, Pal, ColorRail, Nombre)
        self._IconoTema(Centro, Alto - tokens.u(self, 72), Pal["medio"], Pal, ColorRail)

    def _IconoConsola(self, X, Y, Color, Pal, Fondo, Nombre):
        rect_redondeado(self, X, Y, X + 24, Y + 24, 4, Fondo, Color, 1,
                        (f"rail:{Nombre}",))
        linea(self, X + 7, Y + 8, X + 11, Y + 12, Color, 1, (f"rail:{Nombre}",))
        linea(self, X + 7, Y + 16, X + 11, Y + 12, Color, 1, (f"rail:{Nombre}",))
        linea(self, X + 14, Y + 16, X + 18, Y + 16, Color, 1, (f"rail:{Nombre}",))
        self._PulsarIcono(f"rail:{Nombre}", self.AlConsola)

    def _IconoLibro(self, X, Y, Color, Pal, Fondo, Nombre):
        rect_redondeado(self, X, Y, X + 24, Y + 24, 3, Fondo, Color, 1,
                        (f"rail:{Nombre}",))
        linea(self, X + 8, Y + 4, X + 8, Y + 20, Color, 1, (f"rail:{Nombre}",))
        for Desplazamiento in (7, 11, 15):
            linea(self, X + 12, Y + Desplazamiento, X + 18, Y + Desplazamiento,
                  Color, 1, (f"rail:{Nombre}",))
        self._PulsarIcono(f"rail:{Nombre}", self.AlManuales)

    def _IconoCuadernos(self, X, Y, Color, Pal, Fondo, Nombre):
        rect_redondeado(self, X, Y, X + 24, Y + 24, 3, Fondo, Color, 1,
                        (f"rail:{Nombre}",))
        for DY in (6, 11, 16):
            linea(self, X + 6, Y + DY, X + 18, Y + DY, Color, 1,
                  (f"rail:{Nombre}",))
        linea(self, X + 6, Y + 5, X + 6, Y + 19, Color, 1,
              (f"rail:{Nombre}",))
        self._PulsarIcono(f"rail:{Nombre}", self.AlCuadernos)

    def _IconoCalendario(self, X, Y, Color, Pal, Fondo, Nombre):
        rect_redondeado(self, X, Y, X + 24, Y + 24, 3, Fondo, Color, 1,
                        (f"rail:{Nombre}",))
        linea(self, X + 5, Y + 8, X + 19, Y + 8, Color, 1, (f"rail:{Nombre}",))
        for DX in (8, 16):
            linea(self, X + DX, Y + 5, X + DX, Y + 10, Color, 1,
                  (f"rail:{Nombre}",))
        for DY in (13, 18):
            for DX in (8, 12, 16):
                punto(self, X + DX, Y + DY, 1, Color, (f"rail:{Nombre}",))
        self._PulsarIcono(f"rail:{Nombre}", self.AlCalendario)

    def _IconoEngranaje(self, X, Y, Color, Pal, Fondo, Nombre):
        CX, CY = X + 12, Y + 12
        self.create_oval(CX - 8, CY - 8, CX + 8, CY + 8, outline=Color,
                         width=1, tags=(f"rail:{Nombre}",))
        self.create_oval(CX - 3, CY - 3, CX + 3, CY + 3, outline=Color,
                         width=1, tags=(f"rail:{Nombre}",))
        for Giro in range(8):
            Angulo = math.radians(Giro * 45)
            self.create_line(CX + math.cos(Angulo) * 8, CY + math.sin(Angulo) * 8,
                             CX + math.cos(Angulo) * 11, CY + math.sin(Angulo) * 11,
                             fill=Color, width=1, tags=(f"rail:{Nombre}",))
        self._PulsarIcono(f"rail:{Nombre}", self.AlAjustes)

    def _IconoTema(self, X, Y, Color, Pal, Fondo):
        self.create_oval(X - 9, Y - 9, X + 9, Y + 9, outline=Color, width=1,
                         tags=("tema",))
        self.create_arc(X - 9, Y - 9, X + 9, Y + 9, start=90, extent=180,
                        fill=Color, outline="", tags=("tema",))
        self._PulsarIcono("tema", self.AlTema)

    def _PulsarIcono(self, Tag, Comando):
        self.tag_bind(Tag, "<Button-1>", lambda E, C=Comando: self._EjecutarIcono(C))
        self.tag_bind(Tag, "<Enter>", lambda E: self.configure(cursor="hand2"))
        self.tag_bind(Tag, "<Leave>", lambda E: self.configure(cursor=""))

    def _HacerClicable(self, Tag, Comando):
        """Convierte una fila de texto en un acceso con clic y cursor de mano."""
        if not callable(Comando):
            return
        self.tag_bind(Tag, "<Button-1>",
                      lambda E, C=Comando: self._EjecutarIcono(C), add="+")
        self.tag_bind(Tag, "<Enter>", lambda E: self.configure(cursor="hand2"),
                      add="+")
        self.tag_bind(Tag, "<Leave>", lambda E: self.configure(cursor=""),
                      add="+")

    def _EjecutarIcono(self, Comando):
        if callable(Comando):
            Comando()
        return "break"

    def _DibujarCabecera(self, Pal):
        X = self.Izquierda
        linea(self, 0, self.Cabecera, self.Ancho, self.Cabecera, Pal["borde"])
        self._T(X, tokens.u(self, 41), self._Saludo, "saludo", Pal["texto"])
        AnchoSaludo = tokens.AnchoTexto(self, self._Saludo, "saludo")
        self._T(X + AnchoSaludo + 6, tokens.u(self, 41),
              self._Nombre + ".", "saludo", Pal["texto"])
        self._T(X, tokens.u(self, 62), "Tus manuales y tus IAs, en órbita.",
              "pequeno", Pal["medio"])
        self._DibujarChip(Pal)

    def _DibujarChip(self, Pal):
        Texto = self._Perfil if self._Perfil != "Sin perfil" else "Sin perfil"
        if self._Modo:
            Texto += f" · {self._Modo}"
        Ancho = tokens.AnchoTexto(self, Texto, "dato")
        X = self.Derecha
        punto(self, X - Ancho - tokens.u(self, 12), tokens.u(self, 37), 3,
              self._ColorEstado, ("chip",))
        self._T(X, tokens.u(self, 41), Texto, "dato", Pal["medio"], "e",
              Tags=("chip",))
        self._DibujarEngranaje(X - Ancho - tokens.u(self, 42),
                               tokens.u(self, 37), Pal)
        self.tag_bind("chip", "<Button-1>",
                      lambda E: self._EjecutarIcono(self.AlIA or self.AlAjustes))
        self.tag_bind("chip", "<Enter>", lambda E: self.configure(cursor="hand2"))
        self.tag_bind("chip", "<Leave>", lambda E: self.configure(cursor=""))

    def _DibujarEngranaje(self, CX, CY, Pal):
        # El mismo engranaje de siempre (8/3/8→11), sin reescalarlo.
        Color = Pal["medio"]
        self.create_oval(CX - 8, CY - 8, CX + 8, CY + 8, outline=Color,
                         width=1, tags=("engranaje",))
        self.create_oval(CX - 3, CY - 3, CX + 3, CY + 3, outline=Color,
                         width=1, tags=("engranaje",))
        for Giro in range(8):
            Angulo = math.radians(Giro * 45)
            self.create_line(CX + math.cos(Angulo) * 8, CY + math.sin(Angulo) * 8,
                             CX + math.cos(Angulo) * 11, CY + math.sin(Angulo) * 11,
                             fill=Color, width=1, tags=("engranaje",))
        self.tag_bind("engranaje", "<Button-1>",
                      lambda E: self._EjecutarIcono(self.AlAjustes))
        self.tag_bind("engranaje", "<Enter>", lambda E: self.configure(cursor="hand2"))
        self.tag_bind("engranaje", "<Leave>", lambda E: self.configure(cursor=""))

    def _TextoEstado(self):
        return {
            "sistema en línea": "Listo para trabajar",
            "modo normal": "Modo normal disponible",
        }.get(self._Estado, "Faltan IAs")

    def _DibujarConsola(self, Pal):
        X = self.Izquierda
        Y1 = self.Cabecera
        Y2 = self.FinConsola
        K = max(0.75, min(1.8, (Y2 - Y1) / float(tokens.u(self, 274))))
        PX = X + tokens.u(self, 292)
        self.PXRadar = PX
        Columna = PX - X - tokens.u(self, 24)
        self._T(X, Y1 + tokens.u(self, 22) * K, "CONSOLA", "dato", Pal["bajo"])
        self._T(X, Y1 + tokens.u(self, 64) * K, "Venus IA", "hero", Pal["texto"])
        Desc = self._T(X, Y1 + tokens.u(self, 96) * K,
                       "Cuatro agentes trabajan juntos: contexto, dos revisores "
                       "y una voz principal.", "pequeno", Pal["medio"],
                       Ancho=Columna)
        _, _, _, FinDesc = self.bbox(Desc)
        FilaEstado = max(Y1 + tokens.u(self, 160) * K,
                         FinDesc + tokens.u(self, 16))
        punto(self, X + 4, FilaEstado - 4, 3, self._ColorEstado)
        self._T(X + 16, FilaEstado, self._TextoEstado(), "pequeno", Pal["medio"])
        Ultima = ("Sin conversaciones todavía" if not self._Conversaciones else
                  f"{self._Conversaciones[0][1]} · "
                  f"{self._Cuando(self._Conversaciones[0][2])}")
        FilaUltima = FilaEstado + tokens.u(self, 32) * K
        Item = self._T(X, FilaUltima, self._Recortar(Ultima, 62),
                       "dato", Pal["bajo"], Ancho=Columna)
        if self.bbox(Item)[3] > Y2 - tokens.u(self, 74) * K:
            self.delete(Item)
            self._T(X, FilaUltima,
                    self._RecortarAncho(self._Recortar(Ultima, 62), "dato", Columna),
                    "dato", Pal["bajo"])
        self._AnadirFoco(BotonCanvas(
            self, "Abrir consola", X, Y2 - tokens.u(self, 60) * K,
            tokens.u(self, 160), tokens.u(self, 38), self.AlConsola,
            Variante="secundario", ConFlecha=True,
        ))
        linea(self, PX, Y1 + tokens.u(self, 16), PX, Y2 - tokens.u(self, 16),
              Pal["borde"])
        self._DibujarOrbita(Pal, K)
    def _PuntoElipse(self, CX, CY, RX, RY, Angulo, T):
        X = RX * math.cos(T)
        Y = RY * math.sin(T)
        return (CX + X * math.cos(Angulo) - Y * math.sin(Angulo),
                CY + X * math.sin(Angulo) + Y * math.cos(Angulo))

    def _ElipseGuiones(self, CX, CY, RX, RY, Color):
        Puntos = []
        for Indice in range(96):
            T = 2 * math.pi * Indice / 96
            X, Y = self._PuntoElipse(CX, CY, RX, RY, 0, T)
            Puntos.extend([X, Y])
        self.create_line(Puntos, fill=Color, width=1, smooth=True,
                         splinesteps=4, dash=(4, 4))

    def _DibujarOrbita(self, Pal, K=1.0):
        X1 = self.PXRadar
        X2 = self.Derecha
        Y1 = self.Cabecera
        Y2 = self.FinConsola
        CX = (X1 + X2) // 2
        CY = Y1 + tokens.u(self, 136) * K
        RXMax = (X2 - X1) // 2 - tokens.u(self, 24)
        RY = min(tokens.u(self, 116) * K, (Y2 - Y1) // 2 - tokens.u(self, 16))
        RX = int(RY / 0.43)
        if RX > RXMax:
            RX = RXMax
            RY = int(RX * 0.43)
        if RX < tokens.u(self, 80):
            return
        self._OrbitaNodos = []
        for Factor in (1.0, 0.74, 0.48):
            self._ElipseGuiones(CX, CY, RX * Factor, RY * Factor, Pal["borde"])

        self.create_oval(CX - 8, CY - 8, CX + 8, CY + 8,
                         fill=Pal["oro"], outline=Pal["oroOscuro"], width=1,
                         tags=("orb:tu",))
        self.create_oval(CX - 13, CY - 13, CX + 13, CY + 13,
                         outline=Pal["bordeFuerte"], width=1, tags=("orb:tu",))
        self._T(CX, CY + 18, "Tú", "datoFuerte", Pal["texto"], "n",
                Tags=("orb:tu",))

        # Planetas: los manuales del usuario, repartidos por los tres anillos.
        Planetas = list(self._Manuales[:self.MaxPlanetasManuales])
        Total = len(Planetas)
        ConEtiqueta = Total <= 4
        Capacidades = [Capacidad for _Factor, Capacidad in self.AnillosPlanetas]
        Suma = sum(Capacidades) or 1
        Cuentas = [min(C, (Total * C) // Suma)
                   for C in Capacidades]
        Falta = Total - sum(Cuentas)
        for Indice in range(len(Cuentas)):
            if Falta <= 0:
                break
            Sumar = min(Falta, Capacidades[Indice] - Cuentas[Indice])
            Cuentas[Indice] += Sumar
            Falta -= Sumar
        Pos = 0
        for (Factor, Capacidad), Cuantos in zip(self.AnillosPlanetas, Cuentas):
            if Cuantos <= 0:
                continue
            Fase = (math.radians(22.5) if Factor == 0.74 else
                    (math.radians(45) if Factor == 0.48 else
                     -math.pi / 2 + math.radians(15)))
            for Indice in range(Cuantos):
                Nombre, _Bytes = Planetas[Pos]
                T = Fase + 2 * math.pi * Indice / Capacidad
                Tag = f"orb:manual:{Pos}"
                self._CrearNodoOrbita(
                    CX, CY, RX * Factor, RY * Factor, 0, T, Tag,
                    Nombre, "manual", Pal["verde"], Radio=3,
                    EtiquetaPequena=ConEtiqueta, Hover=not ConEtiqueta,
                    Placa=Pal["fondo"],
                    Velocidad=0.06 + 0.07 * (1.0 - Factor))
                self._HacerClicable(Tag, self.AlManuales)
                Pos += 1

        # Los agentes van al final: sus placas tapan los planetas que pasen.
        RadioIA = 0.74
        Nodos = (
            ("C", "Amy", 0, 1, 0),
            ("R1", "Lost", -math.pi / 2, 0, -1),
            ("R2", "Vape", math.pi / 2, 0, 1),
            ("P", "Venus", math.pi, -1, 0),
        )
        for Clave, Nombre, T, DX, DY in Nodos:
            self._CrearNodoOrbita(
                CX, CY, RX * RadioIA, RY * RadioIA, 0, T, f"orb:ia:{Clave}",
                Nombre, "ia", Pal["oro"] if Clave == "P" else Pal["medio"],
                DX=DX, DY=DY, Radio=4, Placa=Pal["fondo"])
        self._IniciarAnimacionOrbita()
    def _CrearNodoOrbita(self, CX, CY, RX, RY, Angulo, T, Tag, Nombre,
                         Descriptor, Color, Activo=False, DX=0, DY=1,
                         Radio=4, EtiquetaPequena=False, Placa=None,
                         Hover=False, Velocidad=0.05):
        X, Y = self._PuntoElipse(CX, CY, RX, RY, Angulo, T)
        self.create_oval(X - Radio, Y - Radio, X + Radio, Y + Radio,
                         fill=Color, outline=Color,
                         tags=(Tag, f"{Tag}:punto"))
        if EtiquetaPequena:
            Etiqueta = Nombre[:14]
            if Y >= CY:
                self._T(X, Y + 10, Etiqueta, "dato", self.paleta["texto"],
                      "n", Tags=(Tag,))
            else:
                self._T(X, Y - 10, Etiqueta, "dato", self.paleta["texto"],
                      "s", Tags=(Tag,))
        elif Descriptor != "manual":
            if Placa:
                self._PlacaTexto(X, Y, Nombre, DX, DY, Placa,
                                 Tags=(Tag,))
            if DY < 0:
                self._T(X, Y - 10, Nombre, "datoFuerte", Color, "s",
                      Tags=(Tag,))
            elif DY > 0:
                self._T(X, Y + 10, Nombre, "datoFuerte", Color, "n",
                      Tags=(Tag,))
            elif DX > 0:
                self._T(X - 10, Y, Nombre, "datoFuerte", Color, "e",
                      Tags=(Tag,))
            else:
                self._T(X + 10, Y, Nombre, "datoFuerte", Color, "w",
                      Tags=(Tag,))
        if Hover:
            self.tag_bind(Tag, "<Enter>",
                          lambda E, T=Tag, N=Nombre: self._MostrarPlaneta(T, N),
                          add="+")
            self.tag_bind(Tag, "<Leave>",
                          lambda E, T=Tag: self.delete(f"{T}:nombre"), add="+")
        self._OrbitaNodos.append({
            "Tag": Tag, "T": T, "RX": RX, "RY": RY, "Angulo": Angulo,
            "CX": CX, "CY": CY, "X": X, "Y": Y, "V": Velocidad,
        })

    def _PlacaTexto(self, X, Y, Nombre, DX, DY, Color, Tags=()):
        """Rectángulo del color del fondo detrás de la etiqueta: la línea del
        anillo se interrumpe y el nombre se lee sin subir el contraste.

        Lleva el tag del nodo: si no, la placa se queda clavada en la posición
        inicial mientras la órbita gira, y tapa el texto que quede debajo.
        """
        Ancho = tokens.AnchoTexto(self, Nombre, "datoFuerte")
        Alto = tokens.AltoTexto(self, "datoFuerte")
        if DY < 0:
            X1, Y1 = X - Ancho / 2 - 2, Y - 12 - Alto
            X2, Y2 = X + Ancho / 2 + 2, Y - 10
        elif DY > 0:
            X1, Y1 = X - Ancho / 2 - 2, Y + 9
            X2, Y2 = X + Ancho / 2 + 2, Y + 12 + Alto
        elif DX > 0:
            X1, Y1 = X - 13 - Ancho, Y - Alto / 2 - 2
            X2, Y2 = X - 8, Y + Alto / 2 + 2
        else:
            X1, Y1 = X + 8, Y - Alto / 2 - 2
            X2, Y2 = X + 13 + Ancho, Y + Alto / 2 + 2
        self.create_rectangle(X1, Y1, X2, Y2, fill=Color, outline="",
                              tags=Tags)

    def _MostrarPlaneta(self, Tag, Nombre):
        self.delete(f"{Tag}:nombre")
        Coords = self.coords(f"{Tag}:punto")
        if len(Coords) < 4:
            return
        CX = (Coords[0] + Coords[2]) / 2
        CY = (Coords[1] + Coords[3]) / 2
        self.create_text(CX, CY - 11, text=Nombre[:24], anchor="s",
                         fill=self.paleta["texto"], font=tokens.Fuente("dato"),
                         tags=(Tag, f"{Tag}:nombre"))

    def _IniciarAnimacionOrbita(self):
        self._DetenerAnimacionOrbita()
        if not self._OrbitaNodos:
            return
        self._UltimoTiempoOrbita = time.monotonic()
        self._AnimacionOrbitaId = self.after(16, self._AnimarOrbita)

    def _DetenerAnimacionOrbita(self):
        if getattr(self, "_AnimacionOrbitaId", None) is not None:
            try:
                self.after_cancel(self._AnimacionOrbitaId)
            except tk.TclError:
                pass
            self._AnimacionOrbitaId = None
            self._UltimoTiempoOrbita = None

    def _AnimarOrbita(self):
        self._AnimacionOrbitaId = None
        if not self._OrbitaNodos:
            return
        Ahora = time.monotonic()
        if self._UltimoTiempoOrbita is None:
            self._UltimoTiempoOrbita = Ahora
        Delta = min(0.12, max(0.0, Ahora - self._UltimoTiempoOrbita))
        self._UltimoTiempoOrbita = Ahora
        try:
            if not self.winfo_viewable():
                self._AnimacionOrbitaId = self.after(200, self._AnimarOrbita)
                return
            for Nodo in self._OrbitaNodos:
                Nodo["T"] += Nodo.get("V", 0.05) * Delta
                X, Y = self._PuntoElipse(
                    Nodo["CX"], Nodo["CY"], Nodo["RX"], Nodo["RY"],
                    Nodo["Angulo"], Nodo["T"])
                self.move(Nodo["Tag"], X - Nodo["X"], Y - Nodo["Y"])
                Nodo["X"], Nodo["Y"] = X, Y
            self._AnimacionOrbitaId = self.after(16, self._AnimarOrbita)
        except tk.TclError:
            self._AnimacionOrbitaId = None

    def _DibujarArchivo(self, Pal):
        X1 = self.Izquierda
        X2 = self.Derecha
        Y1 = self.FinConsola
        Y2 = self.FinArchivo
        K = max(0.75, min(1.8, (Y2 - Y1) / float(tokens.u(self, 172))))
        PX = X1 + tokens.u(self, 324)
        linea(self, X1, Y1, X2, Y1, Pal["borde"])
        linea(self, PX, Y1 + tokens.u(self, 16), PX, Y2 - tokens.u(self, 16),
              Pal["borde"])
        self._T(X1, Y1 + tokens.u(self, 24) * K, "ARCHIVO", "dato", Pal["bajo"])
        # Siempre visible (también con manuales) y con los 20 px de la flecha
        # dentro del cálculo: antes se recortaba contra el borde derecho.
        AnchoEnlace = int(tokens.AnchoTexto(self, "Abrir manuales", "pequeno")) + 20
        self._AnadirFoco(Enlace(
            self, "Abrir manuales", X2 - AnchoEnlace,
            Y1 + tokens.u(self, 24) * K - tokens.AltoTexto(self, "pequeno"),
            self.AlManuales, Rol="pequeno", Color=Pal["oro"],
            ColorHover=Pal["texto"], ColorLinea=Pal["oro"],
            LineaSiempre=False, ConFlecha=True,
        ))

        Numero = str(len(self._Manuales))
        HeroY = Y1 + tokens.u(self, 88) * K
        self._T(X1, HeroY, Numero, "hero", Pal["oro"])
        AnchoNumero = tokens.AnchoTexto(self, Numero, "hero")
        LineaAlto = tokens.AltoTexto(self, "pequeno")
        self._T(X1 + AnchoNumero + tokens.u(self, 12), HeroY - LineaAlto - 2,
                "manuales\nindexados", "pequeno", Pal["medio"])

        BarraY = Y2 - tokens.u(self, 16) * K
        BarraAncho = PX - X1 - tokens.u(self, 24)
        rect(self, X1, BarraY, X1 + BarraAncho, BarraY + 3, Pal["borde"])
        Total = sum(Bytes for _Nombre, Bytes in self._Manuales) or 1
        Acumulado = 0
        for Indice, (_Nombre, Bytes) in enumerate(self._Manuales[:4]):
            Ancho = int(BarraAncho * Bytes / Total)
            if Ancho <= 0:
                continue
            Color = Pal["oro"] if Indice == 0 else Pal["bordeFuerte"]
            rect(self, X1 + Acumulado, BarraY, X1 + Acumulado + Ancho - 2,
                 BarraY + 3, Color)
            Acumulado += Ancho

        Xd = PX + tokens.u(self, 24)
        AnchoD = X2 - Xd
        self._T(Xd, Y1 + tokens.u(self, 48) * K,
                "Busca por fragmentos en tus PDF, DOCX y TXT. Venus cita la "
                "sección exacta.", "pequeno", Pal["bajo"], Ancho=AnchoD)
        if self._Manuales:
            for Indice, (Nombre, Bytes) in enumerate(self._Manuales[:3]):
                RY = Y1 + tokens.u(self, 84) * K + Indice * tokens.u(self, 22) * K
                Tag = f"archivo:{Indice}"
                self._T(Xd, RY, self._Recortar(Nombre, 34), "dato",
                        Pal["medio"], Tags=(Tag,))
                self._T(X2, RY, self._Tamano(Bytes), "dato", Pal["bajo"],
                        "e", Tags=(Tag,))
                self._HacerClicable(Tag, self.AlManuales)
        else:
            Fila = Y1 + tokens.u(self, 100) * K
            self._T(Xd, Fila, "Sin manuales todavía", "dato", Pal["bajo"])
            self._T(Xd, Fila + tokens.u(self, 26) * K,
                    "Se actualiza al agregar un archivo.", "dato", Pal["bajo"])
    def _DibujarActividad(self, Pal):
        X1 = self.Izquierda
        X2 = self.Derecha
        Y1 = self.FinArchivo
        Y2 = self.Pie
        K = max(0.75, min(1.8, (Y2 - Y1) / float(tokens.u(self, 126))))
        linea(self, X1, Y1, X2, Y1, Pal["borde"])
        self._T(X1, Y1 + tokens.u(self, 24) * K, "ACTIVIDAD RECIENTE",
                "dato", Pal["bajo"])
        AnchoEnlace = int(tokens.AnchoTexto(self, "Ver historial", "pequeno"))
        self._AnadirFoco(Enlace(
            self, "Ver historial", X2 - AnchoEnlace - 2,
            Y1 + tokens.u(self, 24) * K, self.AlHistorial, Rol="pequeno",
            Color=Pal["medio"], ColorHover=Pal["oro"], ColorLinea=Pal["oro"],
            LineaSiempre=False,
        ))
        Columnas = 3
        AnchoCol = (X2 - X1) // Columnas
        for Indice in range(1, Columnas):
            XSep = X1 + Indice * AnchoCol - tokens.u(self, 16)
            linea(self, XSep, Y1 + tokens.u(self, 16), XSep,
                  Y2 - tokens.u(self, 20), Pal["borde"])
        if not self._Conversaciones:
            self._T(X1, Y1 + tokens.u(self, 48) * K, "Sin conversaciones todavía",
                    "dato", Pal["texto"])
            self._T(X1, Y1 + tokens.u(self, 66) * K,
                    "Abre la consola para empezar.", "dato", Pal["bajo"])
            return
        for Indice, (_Id, Titulo, Creado) in enumerate(self._Conversaciones[:3]):
            X = X1 + Indice * AnchoCol
            Tag = f"actividad:{Indice}"
            self._T(X, Y1 + tokens.u(self, 48) * K, self._Cuando(Creado),
                    "dato", Pal["bajo"], Tags=(Tag,))
            self._T(X, Y1 + tokens.u(self, 68) * K,
                    self._RecortarAncho(Titulo, "dato",
                                        AnchoCol - tokens.u(self, 40)),
                    "dato", Pal["medio"], Tags=(Tag,))
            self._HacerClicable(Tag, self.AlHistorial)
    def _DibujarPie(self, Alto, Pal):
        Y = self.Pie
        linea(self, self.Izquierda, Y, self.Derecha, Y, Pal["borde"])
        self._T(self.Izquierda, Y - tokens.u(self, 14),
              "Enter envía · Shift+Enter salta de línea · Enter con Venus ocupada encola", "dato", Pal["bajo"])
        Base = Y + tokens.u(self, 22)
        self._T(self.Izquierda, Base, VersionApp, "dato", Pal["bajo"], "w")
        self._T(self.Izquierda + tokens.u(self, 48), Base,
              f"{len(self._Manuales)} manuales", "dato", Pal["bajo"], "w")
        self._T(self.Izquierda + tokens.u(self, 154), Base,
              f"perfil {self._Perfil}", "dato", Pal["bajo"], "w")
        AnchoHora = tokens.AnchoTexto(self, self._Hora, "dato")
        self._HoraId = self._T(self.Derecha, Base, self._Hora, "dato",
                             Pal["bajo"], "e")
        XEstado = self.Derecha - AnchoHora - tokens.u(self, 24)
        self._T(XEstado, Base, self._Estado, "dato", Pal["medio"], "e")
        AnchoEstado = tokens.AnchoTexto(self, self._Estado, "dato")
        punto(self, XEstado - AnchoEstado - 10, Base - 4, 3, self._ColorEstado)

    def _AnadirFoco(self, Objeto):
        self._Focos.append(Objeto)
        return Objeto

    def _MoverFoco(self, Paso):
        Elementos = [O for O in self._Focos if hasattr(O, "enfocar")]
        self._Focos = Elementos
        if not Elementos:
            return "break"
        for Elemento in Elementos:
            Elemento.enfocar(False)
        if self._IndiceFoco < 0:
            self._IndiceFoco = 0 if Paso > 0 else len(Elementos) - 1
        else:
            self._IndiceFoco = (self._IndiceFoco + Paso) % len(Elementos)
        Elementos[self._IndiceFoco].enfocar(True)
        self.focus_set()
        return "break"

    def _Activar(self, _Evento=None):
        Elementos = [O for O in self._Focos if hasattr(O, "Comando")]
        if 0 <= self._IndiceFoco < len(Elementos):
            if callable(Elementos[self._IndiceFoco].Comando):
                Elementos[self._IndiceFoco].Comando()
            return "break"
        return None

    def _FondoPulsado(self, _Evento=None):
        self.focus_set()
        return None

    def actualizar_hora(self):
        Ahora = datetime.now()
        self._Hora = Ahora.strftime("%H:%M")
        if self._HoraId is not None:
            try:
                self.itemconfigure(self._HoraId, text=self._Hora)
            except Exception:
                self.refrescar()

    def ActivarRail(self, Nombre):
        """Marca el icono del riel que corresponde a la ventana con foco."""
        Mapa = {"Consola": 0, "Manuales": 1, "Cuadernos": 2,
                "Calendario": 3, "Ajustes": 4}
        self._RailActivo = -1 if Nombre is None else Mapa.get(Nombre, 0)
        try:
            if self.winfo_exists():
                self.refrescar()
        except tk.TclError:
            pass

    def refrescar(self):
        self.dibujar()

    def destruir(self):
        """Cancela la animación de la órbita antes de destruir el lienzo."""
        self._DetenerAnimacionOrbita()
        super().destruir()
