import ipaddress
import math
import sys
import time
import tkinter as tk
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

from ia.codigo.proveedores import CargarTodas, Completa, EtiquetaPerfilActivo

from .. import state
from ..config import RutaManuales, VersionApp
from .kit import BotonCanvas, Enlace, Lienzo, tokens
from .kit.lienzo import linea, punto, rect, rect_redondeado, texto

_Dias = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")
_Meses = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
          "agosto", "septiembre", "octubre", "noviembre", "diciembre")


class Inicio(Lienzo):
    MaxPlanetasManuales = 4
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
        """«api», «local» o «api&local» según las IAs que usa Venus."""
        try:
            Perfiles = [P for P in CargarTodas()
                        if P.Id in (1, 2, 3, 4) and (P.BaseUrl or "").strip()]
        except Exception:
            Perfiles = []
        if not Perfiles:
            return "api"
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
                    if Ruta.is_file() and Ruta.suffix.lower() in (".txt", ".docx"):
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
            Ancho = max(self.winfo_width(), 1180)
        if Alto is None or Alto <= 1:
            Alto = max(self.winfo_height(), 780)
        self._DetenerAnimacionOrbita()
        self._Datos()
        Pal = tokens.Paleta()
        self.paleta = Pal
        self.configure(bg=Pal["fondo"])
        self.delete("all")
        self._Focos = []
        self._IndiceFoco = -1
        self._HoraId = None

        Rail = tokens.u(self, 76)
        self._DibujarRail(Rail, Alto, Pal)
        self._DibujarCabecera(Rail, Ancho, Pal)
        Izquierda = Rail + tokens.u(self, 32)
        Derecha = Ancho - tokens.u(self, 56)
        Y1 = tokens.u(self, 112)
        Alto1 = tokens.u(self, 300)
        Y2 = Y1 + Alto1
        Util = Derecha - Izquierda
        Hueco = tokens.u(self, 20)
        Ancho1 = int(Util * 0.58)
        self._DibujarConsola(Izquierda, Y1, Izquierda + Ancho1, Y2, Pal)
        self._DibujarArchivo(Izquierda + Ancho1 + Hueco, Y1, Derecha, Y2, Pal)
        Y3 = Y2 + Hueco
        Alto3 = min(tokens.u(self, 250), Alto - Y3 - tokens.u(self, 84))
        if Alto3 < tokens.u(self, 170):
            Alto3 = tokens.u(self, 170)
        self._DibujarActividad(Izquierda, Y3, Derecha, Y3 + Alto3, Pal)
        self._DibujarPie(Izquierda, Derecha, Alto, Pal)

    def _DibujarRail(self, Rail, Alto, Pal):
        ColorRail = Pal["superficie"] if Pal.get("tema") == "blueberry" else Pal["fondo"]
        rect(self, 0, 0, Rail, Alto, ColorRail)
        linea(self, Rail, 0, Rail, Alto, Pal["borde"])
        texto(self, Rail / 2, tokens.u(self, 18), "V", "hero", Pal["oro"], "n")
        Nav = (
            ("Consola", self.AlConsola, self._IconoConsola, True),
            ("Manuales", self.AlManuales, self._IconoLibro, False),
            ("Cuadernos", self.AlCuadernos, self._IconoCuadernos, False),
            ("Calendario", self.AlCalendario, self._IconoCalendario, False),
            ("Ajustes", self.AlAjustes, self._IconoEngranaje, False),
        )
        for Indice, (Nombre, Comando, Icono, Activo) in enumerate(Nav):
            Y = tokens.u(self, 116) + Indice * tokens.u(self, 78)
            Color = Pal["oro"] if Activo else Pal["medio"]
            Icono(tokens.u(self, 26), Y, Color, Pal, ColorRail, Nombre)
            EnlaceObj = Enlace(self, Nombre, Rail / 2, Y + tokens.u(self, 32),
                               Comando, Rol="pequeno", Color=Color,
                               ColorHover=Pal["texto"], ColorLinea=Pal["oro"],
                               LineaSiempre=False, Fondo=ColorRail,
                               Centrar=True)
            self._AnadirFoco(EnlaceObj)
        YTema = Alto - tokens.u(self, 104)
        self._IconoTema(tokens.u(self, 38), YTema, Pal["medio"], Pal, ColorRail)
        EnlaceTema = Enlace(self, "Tema", Rail / 2, YTema + tokens.u(self, 18),
                            self.AlTema, Rol="pequeno", Color=Pal["medio"],
                            ColorHover=Pal["texto"], ColorLinea=Pal["oro"],
                            LineaSiempre=False, Fondo=ColorRail, Centrar=True)
        self._AnadirFoco(EnlaceTema)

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
        self.tag_bind(Tag, "<Button-1>", lambda E, C=Comando: self._EjecutarIcono(C))
        self.tag_bind(Tag, "<Enter>", lambda E: self.configure(cursor="hand2"))
        self.tag_bind(Tag, "<Leave>", lambda E: self.configure(cursor=""))

    def _EjecutarIcono(self, Comando):
        if callable(Comando):
            Comando()
        return "break"

    def _DibujarCabecera(self, Rail, Ancho, Pal):
        linea(self, 0, tokens.u(self, 88), Ancho, tokens.u(self, 88), Pal["borde"])
        X = Rail + tokens.u(self, 32)
        texto(self, X, tokens.u(self, 22), self._Saludo, "saludo", Pal["texto"])
        AnchoSaludo = tokens.AnchoTexto(self, self._Saludo, "saludo")
        texto(self, X + AnchoSaludo + 6, tokens.u(self, 22),
              self._Nombre + ".", "saludo", Pal["texto"])
        texto(self, X, tokens.u(self, 58), "Tus manuales y tus IAs, en órbita.",
              "pequeno", Pal["medio"])
        self._DibujarChip(Ancho - tokens.u(self, 58), tokens.u(self, 26), Pal)
        self._DibujarEngranaje(Ancho - tokens.u(self, 30), tokens.u(self, 40), Pal)

    def _DibujarChip(self, Derecha, Y, Pal):
        Texto = self._Perfil if self._Perfil != "Sin perfil" else "Sin perfil"
        if self._Modo:
            Texto += f" · {self._Modo}"
        Ancho = int(tokens.AnchoTexto(self, Texto, "pequeno")) + 34
        X1 = Derecha - Ancho
        rect_redondeado(self, X1, Y, Derecha, Y + 28, 14, Pal["superficie"],
                        Pal["borde"], 1, ("chip",))
        punto(self, X1 + 13, Y + 14, 3, self._ColorEstado, ("chip",))
        texto(self, X1 + 22, Y + 14, Texto, "pequeno", Pal["medio"], "w",
              Tags=("chip",))
        self.tag_bind("chip", "<Button-1>",
                      lambda E: self._EjecutarIcono(
                          self.AlIA or self.AlAjustes))
        self.tag_bind("chip", "<Enter>", lambda E: self.configure(cursor="hand2"))
        self.tag_bind("chip", "<Leave>", lambda E: self.configure(cursor=""))

    def _DibujarEngranaje(self, CX, CY, Pal):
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

    def _Tarjeta(self, X1, Y1, X2, Y2, Pal):
        rect_redondeado(self, X1, Y1, X2, Y2, tokens.u(self, 9),
                        Pal["superficie"], Pal["borde"], 1)

    def _DibujarConsola(self, X1, Y1, X2, Y2, Pal):
        self._Tarjeta(X1, Y1, X2, Y2, Pal)
        P = tokens.u(self, 22)
        PX = X1 + int((X2 - X1) * 0.52)
        # El divisor va debajo del contenido: en ventanas estrechas el botón
        # llega más lejos que la línea y si no, ésta se dibuja encima.
        linea(self, PX, Y1 + tokens.u(self, 20), PX, Y2 - tokens.u(self, 20),
              Pal["borde"])
        # Todo el texto se queda dentro de la columna izquierda: en ventanas
        # estrechas el ancho fijo hacía que la descripción se montara sobre el
        # estado y que la última conversación cruzara el divisor.
        Columna = max(tokens.u(self, 96), PX - X1 - P - tokens.u(self, 12))
        texto(self, X1 + P, Y1 + tokens.u(self, 18), "Consola", "dato", self.paleta["bajo"])
        texto(self, X1 + P, Y1 + tokens.u(self, 34), "Venus IA",
              "tituloGrande", Pal["texto"])
        Desc = texto(self, X1 + P, Y1 + tokens.u(self, 82),
                     "Cuatro agentes trabajan juntos: contexto, dos revisores y una voz principal.",
                     "pequeno", Pal["medio"], Ancho=Columna)
        _, _, _, FinDesc = self.bbox(Desc)
        FilaEstado = max(Y1 + tokens.u(self, 141),
                         FinDesc + tokens.u(self, 12))
        punto(self, X1 + P + 4, FilaEstado + 5, 3, self._ColorEstado)
        TextoEstado = {
            "sistema en línea": "Listo para trabajar",
            "modo normal": "Modo normal disponible",
        }.get(self._Estado, "Faltan IAs")
        texto(self, X1 + P + 16, FilaEstado,
              TextoEstado, "pequeno", Pal["medio"])
        Ultima = ("Sin conversaciones todavía" if not self._Conversaciones else
                  f"{self._Conversaciones[0][1]} · {self._Cuando(self._Conversaciones[0][2])}")
        FilaUltima = max(Y1 + tokens.u(self, 166),
                         FilaEstado + tokens.u(self, 30))
        Item = texto(self, X1 + P, FilaUltima, self._Recortar(Ultima, 46),
                     "pequeno", self.paleta["bajo"], Ancho=Columna)
        if self.bbox(Item)[3] > Y2 - tokens.u(self, 66):
            # No cabe en varias líneas: una sola, recortada al ancho de columna.
            self.delete(Item)
            texto(self, X1 + P, FilaUltima,
                  self._RecortarAncho(self._Recortar(Ultima, 46), "pequeno", Columna),
                  "pequeno", self.paleta["bajo"])
        self._AnadirFoco(BotonCanvas(
            self, "Abrir consola", X1 + P, Y2 - tokens.u(self, 58),
            tokens.u(self, 176), tokens.u(self, 38), self.AlConsola,
            Variante="primario", ConFlecha=True,
        ))

        self._DibujarOrbita(PX, X2, Y1, Y2, Pal)

    def _PuntoElipse(self, CX, CY, RX, RY, Angulo, T):
        X = RX * math.cos(T)
        Y = RY * math.sin(T)
        return (CX + X * math.cos(Angulo) - Y * math.sin(Angulo),
                CY + X * math.sin(Angulo) + Y * math.cos(Angulo))

    def _ElipseRotada(self, CX, CY, RX, RY, Angulo, Color):
        Puntos = []
        for Indice in range(72):
            T = 2 * math.pi * Indice / 72
            X, Y = self._PuntoElipse(CX, CY, RX, RY, Angulo, T)
            Puntos.extend([X, Y])
        self.create_polygon(Puntos, smooth=True, splinesteps=4, fill="",
                            outline=Color, width=1)

    def _DibujarOrbita(self, PX, X2, Y1, Y2, Pal):
        CX = PX + (X2 - PX) // 2
        CY = Y1 + tokens.u(self, 138)
        RXMax = (X2 - PX) // 2 - tokens.u(self, 18)
        Angulo = math.radians(-16)
        RX = min(tokens.u(self, 112), RXMax)
        RY = min(tokens.u(self, 74), tokens.u(self, 74))
        if RX < tokens.u(self, 60):
            return
        self._OrbitaNodos = []
        RXIA, RYIA = RX * 0.78, RY * 0.70
        self._ElipseRotada(CX, CY, RX, RY, Angulo, Pal["borde"])
        self._ElipseRotada(CX, CY, RXIA, RYIA, Angulo, Pal["borde"])
        self._ElipseRotada(CX, CY, RX * 0.55, RY * 0.42, Angulo, Pal["borde"])

        # Venus está en el centro: el usuario.
        self.create_oval(CX - 8, CY - 8, CX + 8, CY + 8,
                         fill=Pal["oro"], outline=Pal["oroOscuro"], width=1,
                         tags=("orb:tu",))
        self.create_oval(CX - 13, CY - 13, CX + 13, CY + 13,
                         outline=Pal["bordeFuerte"], width=1, tags=("orb:tu",))
        texto(self, CX, CY + 17, "Tú", "datoFuerte", Pal["texto"], "n",
              Tags=("orb:tu",))

        Nodos = (
            ("C", "Amy", "Contexto", 0, 1, 0),
            ("R1", "Lost", "Revisora 1", -math.pi / 2, 0, -1),
            ("R2", "Vape", "Revisora 2", math.pi / 2, 0, 1),
            ("P", "Venus", "Principal", math.pi, -1, 0),
        )
        for Clave, Nombre, Descriptor, T, DX, DY in Nodos:
            Tag = f"orb:ia:{Clave}"
            self._CrearNodoOrbita(
                CX, CY, RXIA, RYIA, Angulo, T, Tag, Nombre, Descriptor,
                Pal["oro"] if Clave == "P" else Pal["medio"],
                Activo=(Clave == "P"), DX=DX, DY=DY)

        Manuales = list(self._Manuales[:self.MaxPlanetasManuales])
        if Manuales:
            RXManual, RYManual = RX, RY
            Total = len(Manuales)
            for Indice, (Nombre, _Bytes) in enumerate(Manuales):
                T = -math.pi / 2 + (2 * math.pi * Indice / max(1, Total)) + 0.36
                Tag = f"orb:manual:{Indice}"
                self._CrearNodoOrbita(
                    CX, CY, RXManual, RYManual, Angulo, T, Tag,
                    Nombre[:15], "manual", Pal["verde"], Activo=False,
                    DX=0, DY=1, Radio=3, EtiquetaPequena=True)

        self._IniciarAnimacionOrbita()

    def _CrearNodoOrbita(self, CX, CY, RX, RY, Angulo, T, Tag, Nombre,
                         Descriptor, Color, Activo=False, DX=0, DY=1,
                         Radio=4, EtiquetaPequena=False):
        X, Y = self._PuntoElipse(CX, CY, RX, RY, Angulo, T)
        if Activo:
            self.create_oval(X - 4, Y - 4, X + 4, Y + 4,
                             fill=Color, outline=Color, tags=(Tag,))
        else:
            self.create_oval(X - Radio, Y - Radio, X + Radio, Y + Radio,
                             fill=Color, outline=Color, tags=(Tag,))
        if EtiquetaPequena:
            Etiqueta = Nombre[:14]
            if Y >= CY:
                texto(self, X, Y + 10, Etiqueta, "pequeno", self.paleta["texto"],
                      "n", Tags=(Tag,))
            else:
                texto(self, X, Y - 10, Etiqueta, "pequeno", self.paleta["texto"],
                      "s", Tags=(Tag,))
        else:
            if DY < 0:
                texto(self, X, Y - 10, Nombre, "datoFuerte", Color, "s",
                      Tags=(Tag,))
            elif DY > 0:
                texto(self, X, Y + 10, Nombre, "datoFuerte", Color, "n",
                      Tags=(Tag,))
            elif DX > 0:
                texto(self, X - 10, Y, Nombre, "datoFuerte", Color, "e",
                      Tags=(Tag,))
            else:
                texto(self, X + 10, Y, Nombre, "datoFuerte", Color, "w",
                      Tags=(Tag,))
        self._OrbitaNodos.append({
            "Tag": Tag, "T": T, "RX": RX, "RY": RY, "Angulo": Angulo,
            "CX": CX, "CY": CY, "X": X, "Y": Y,
        })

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
                Nodo["T"] += 0.05 * Delta
                X, Y = self._PuntoElipse(
                    Nodo["CX"], Nodo["CY"], Nodo["RX"], Nodo["RY"],
                    Nodo["Angulo"], Nodo["T"])
                self.move(Nodo["Tag"], X - Nodo["X"], Y - Nodo["Y"])
                Nodo["X"], Nodo["Y"] = X, Y
            self._AnimacionOrbitaId = self.after(16, self._AnimarOrbita)
        except tk.TclError:
            self._AnimacionOrbitaId = None

    def _DibujarArchivo(self, X1, Y1, X2, Y2, Pal):
        self._Tarjeta(X1, Y1, X2, Y2, Pal)
        P = tokens.u(self, 20)
        texto(self, X1 + P, Y1 + tokens.u(self, 18), "Archivo", "dato", self.paleta["bajo"])
        AnchoEnlace = int(tokens.AnchoTexto(self, "Abrir manuales", "pequeno"))
        self._AnadirFoco(Enlace(
            self, "Abrir manuales", X2 - P - AnchoEnlace, Y1 + tokens.u(self, 18),
            self.AlManuales, Rol="pequeno", Color=Pal["medio"],
            ColorHover=Pal["oro"], ColorLinea=Pal["oro"], LineaSiempre=False,
        ))
        Numero = str(len(self._Manuales))
        HeroY = Y1 + tokens.u(self, 30)
        texto(self, X1 + P, HeroY, Numero, "hero", Pal["oro"])
        # Etiqueta medida y centrada con el número: antes iba a 46 px fijos y
        # se montaba encima de las cifras cuando el número era más ancho.
        AnchoNumero = tokens.AnchoTexto(self, Numero, "hero")
        LineaAlto = tokens.AltoTexto(self, "pequeno")
        EtiquetaY = HeroY + max(0, (tokens.AltoTexto(self, "hero")
                                    - 2 * LineaAlto) // 2)
        texto(self, X1 + P + AnchoNumero + tokens.u(self, 12), EtiquetaY,
              "manuales\nindexados", "pequeno", Pal["medio"])
        texto(self, X1 + P, Y1 + tokens.u(self, 104),
              "Busca por fragmentos en tus PDF, DOCX y TXT. Venus cita la sección exacta.",
              "pequeno", self.paleta["bajo"], Ancho=X2 - X1 - 2 * P)

        if self._Manuales:
            for Indice, (Nombre, Bytes) in enumerate(self._Manuales[:3]):
                RY = Y1 + tokens.u(self, 140) + Indice * tokens.u(self, 24)
                Tag = f"archivo:{Indice}"
                # Zona de clic de toda la fila, no solo del nombre.
                rect(self, X1 + P - 6, RY - 4, X2 - P + 6, RY + 16,
                     Pal["superficie"], "", 1, (Tag,))
                texto(self, X1 + P, RY, self._Recortar(Nombre, 24), "dato",
                      Pal["medio"], Tags=(Tag,))
                texto(self, X2 - P, RY, self._Tamano(Bytes), "dato",
                      self.paleta["bajo"], "e", Tags=(Tag,))
                self._HacerClicable(Tag, self.AlManuales)
            if len(self._Manuales) > 3:
                texto(self, X1 + P, Y1 + tokens.u(self, 202),
                      f"+{len(self._Manuales) - 3} más", "dato", self.paleta["bajo"])
        else:
            texto(self, X1 + P, Y1 + tokens.u(self, 142), "Sin manuales todavía",
                  "pequeno", self.paleta["bajo"])

        YTipos = Y1 + tokens.u(self, 218)
        linea(self, X1 + P, YTipos, X2 - P, YTipos, Pal["borde"])
        texto(self, X1 + P, YTipos + tokens.u(self, 12),
              "Se actualiza al agregar un archivo.", "pequeno",
              self.paleta["bajo"])

        BarraY = Y1 + tokens.u(self, 282)
        BarraAncho = X2 - X1 - 2 * P
        rect(self, X1 + P, BarraY, X1 + P + BarraAncho, BarraY + 5, Pal["borde"])
        Total = sum(Bytes for _Nombre, Bytes in self._Manuales) or 1
        Acumulado = 0
        for Indice, (_Nombre, Bytes) in enumerate(self._Manuales[:4]):
            Ancho = int(BarraAncho * Bytes / Total)
            if Ancho <= 0:
                continue
            Color = Pal["oro"] if Indice == 0 else Pal["bordeFuerte"]
            rect(self, X1 + P + Acumulado, BarraY,
                 X1 + P + Acumulado + Ancho - 2, BarraY + 5, Color)
            Acumulado += Ancho


    def _DibujarActividad(self, X1, Y1, X2, Y2, Pal):
        self._Tarjeta(X1, Y1, X2, Y2, Pal)
        P = tokens.u(self, 22)
        texto(self, X1 + P, Y1 + tokens.u(self, 16), "Actividad reciente",
              "titulo", Pal["texto"])
        AnchoEnlace = int(tokens.AnchoTexto(self, "Ver historial", "pequeno"))
        self._AnadirFoco(Enlace(
            self, "Ver historial", X2 - P - AnchoEnlace, Y1 + tokens.u(self, 18),
            self.AlHistorial, Rol="pequeno", Color=Pal["medio"],
            ColorHover=Pal["oro"], ColorLinea=Pal["oro"], LineaSiempre=False,
        ))
        linea(self, X1 + P, Y1 + tokens.u(self, 46), X2 - P,
              Y1 + tokens.u(self, 46), Pal["borde"])
        if not self._Conversaciones:
            texto(self, X1 + P, Y1 + tokens.u(self, 70),
                  "Sin conversaciones todavía", "cuerpo", Pal["texto"])
            texto(self, X1 + P, Y1 + tokens.u(self, 92),
                  "Abre la consola para empezar.", "pequeno", self.paleta["bajo"])
            return
        for Indice, (_Id, Titulo, Creado) in enumerate(self._Conversaciones[:3]):
            RY = Y1 + tokens.u(self, 64) + Indice * tokens.u(self, 46)
            Tag = f"actividad:{Indice}"
            rect(self, X1 + P - 4, RY - 6, X2 - P + 4, RY + 34,
                 Pal["superficie"], "", 1, (Tag,))
            punto(self, X1 + P + 4, RY + tokens.u(self, 5), 3,
                  Pal["oro"] if Indice == 0 else Pal["medio"], (Tag,))
            texto(self, X1 + P + 18, RY, self._Recortar(Titulo, 62),
                  "pequeno", Pal["texto"], Tags=(Tag,))
            texto(self, X1 + P + 18, RY + tokens.u(self, 16),
                  self._Cuando(Creado), "dato", self.paleta["bajo"], Tags=(Tag,))
            self._HacerClicable(Tag, self.AlHistorial)
            if Indice < len(self._Conversaciones) - 1:
                linea(self, X1 + P, RY + tokens.u(self, 36), X2 - P,
                      RY + tokens.u(self, 36), Pal["borde"])

        if len(self._Conversaciones) <= 2 and (Y2 - Y1) >= tokens.u(self, 220):
            self._DibujarEstadoActividad(X1, Y1, X2, Y2, Pal)

    def _DibujarEstadoActividad(self, X1, Y1, X2, Y2, Pal):
        P = tokens.u(self, 22)
        Y = Y2 - tokens.u(self, 76)
        linea(self, X1 + P, Y, X2 - P, Y, Pal["borde"])
        Listos = sum(1 for _Rol, _Nombre, _Modelo, Lista in self._Agentes if Lista)
        Datos = (
            ("Agentes listos", f"{Listos}/{len(self._Agentes)}"),
            ("Manuales", str(len(self._Manuales))),
            ("Perfil", self._Perfil),
        )
        Ancho = (X2 - X1 - 2 * P) // 3
        for Indice, (Etiqueta, Valor) in enumerate(Datos):
            X = X1 + P + Indice * Ancho
            texto(self, X, Y + tokens.u(self, 12), Etiqueta, "dato", self.paleta["bajo"])
            texto(self, X, Y + tokens.u(self, 30), Valor, "pequeno", Pal["texto"])

    def _DibujarPie(self, Izquierda, Derecha, Alto, Pal):
        Y = Alto - tokens.u(self, 60)
        linea(self, Izquierda, Y, Derecha, Y, Pal["borde"])
        Base = Alto - tokens.u(self, 30)
        texto(self, Izquierda, Base, VersionApp, "dato", self.paleta["bajo"], "w")
        texto(self, Izquierda + tokens.u(self, 66), Base,
              f"{len(self._Manuales)} manuales", "dato", self.paleta["bajo"], "w")
        texto(self, Izquierda + tokens.u(self, 168), Base,
              f"perfil {self._Perfil}", "dato", self.paleta["bajo"], "w")
        AnchoHora = tokens.AnchoTexto(self, self._Hora, "dato")
        self._HoraId = texto(self, Derecha, Base, self._Hora, "dato",
                             self.paleta["bajo"], "e")
        XEstado = Derecha - AnchoHora - tokens.u(self, 24)
        texto(self, XEstado, Base, self._Estado, "dato", Pal["medio"], "e")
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

    def refrescar(self):
        self.dibujar()

    def destruir(self):
        """Cancela la animación de la órbita antes de destruir el lienzo."""
        self._DetenerAnimacionOrbita()
        super().destruir()
