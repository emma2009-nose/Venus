import calendar
import datetime
import re
import tkinter as tk
from tkinter import messagebox

from ..reminders import (GuardarEventosCalendario, LeerEventosCalendario,
                         RevisarEventosCalendario, TieneAlarma)
from ..times import FormatearHora, FormatearRango, NormalizarHora
from .acciones import MenuContexto, instalar_texto
from .kit import BotonCanvas, Enlace, Lienzo, tokens
from .kit.lienzo import linea, rect_redondeado, texto
from .notas_calendario import VentanaNotasCalendario
from .planifica import VentanaPlanifica

Meses = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
         "agosto", "septiembre", "octubre", "noviembre", "diciembre")
Dias = ("Lun", "Mar", "Mié", "Jue", "Vie", "Sáb", "Dom")


def CombinarEvento(Original, Fecha, Titulo, Hora, Nota):
    """Mezcla los campos del formulario con el evento sin perder metadatos."""
    Antes = Original or {}
    CambioDeHora = (Antes.get("fecha") != Fecha.isoformat()
                    or str(Antes.get("hora", "")) != Hora)
    Datos = dict(Antes)
    Datos.update({
        "id": Antes.get("id") or datetime.datetime.now().strftime("%s%f"),
        "fecha": Fecha.isoformat(),
        "titulo": Titulo, "hora": Hora,
        "nota": Nota,
        # Al editar, no se vuelve a avisar salvo que cambie la hora.
        "avisado": bool(Antes.get("avisado", False)) and not CambioDeHora,
        "avisado_inicio": (
            bool(Antes.get("avisado_inicio", Antes.get("avisado", False)))
            and not CambioDeHora),
        "avisado_fin": (
            bool(Antes.get("avisado_fin", False)) and not CambioDeHora),
    })
    return Datos


class VentanaCalendario:
    def __init__(self, VentanaPadre):
        self.VentanaPadre = VentanaPadre
        self.BaseDatos = getattr(VentanaPadre, "BaseDatos", None)
        self.Ventana = tk.Toplevel(VentanaPadre)
        self.Ventana.title("Calendario")
        self.Ventana.configure(bg=tokens.Paleta()["fondo"])
        self.Ventana.resizable(False, False)
        try:
            if VentanaPadre.winfo_viewable():
                self.Ventana.transient(VentanaPadre)
        except tk.TclError:
            pass
        self.Lienzo = Lienzo(self.Ventana, width=780, height=840)
        self.Eventos = self._CargarEventos()
        self._TareaTick = None
        self._Planifica = None
        self._Notas = None
        self.Lienzo.pack(fill=tk.BOTH, expand=True)
        Hoy = datetime.date.today()
        self.Anio, self.Mes = Hoy.year, Hoy.month
        self.Seleccion = Hoy
        self.Dibujar()
        self.Ventana.protocol("WM_DELETE_WINDOW", self.Cerrar)
        self._Tick()
        self._Centrar()

    def _Centrar(self):
        self.Ventana.update_idletasks()
        Ancho = self.Ventana.winfo_width()
        Alto = self.Ventana.winfo_height()
        X = max(0, (self.Ventana.winfo_screenwidth() - Ancho) // 2)
        Y = max(0, (self.Ventana.winfo_screenheight() - Alto) // 2)
        self.Ventana.geometry(f"+{X}+{Y}")

    def _CargarEventos(self):
        return LeerEventosCalendario()

    def _GuardarEventos(self):
        return GuardarEventosCalendario(self.Eventos)

    def EventosDelDia(self, Fecha):
        return sorted(
            [E for E in self.Eventos if E.get("fecha") == Fecha.isoformat()],
            key=lambda E: str(E.get("hora", "") or "99:99"))

    def AgregarEventos(self, Nuevos, Fecha=None):
        """Añade eventos y conserva los cambios hechos mientras tanto.

        Se relee el archivo antes de mezclar para no pisar avisos ya marcados
        por el ciclo de recordatorios. Devuelve True solo si se guardó bien.
        """
        Nuevos = [E for E in (Nuevos or []) if isinstance(E, dict)]
        if not Nuevos:
            return True
        self.Eventos = self._CargarEventos()
        Ids = {str(E.get("id")) for E in self.Eventos if E.get("id") is not None}
        for Evento in Nuevos:
            Id = Evento.get("id")
            if Id is not None:
                if str(Id) in Ids:
                    continue
                Ids.add(str(Id))
            self.Eventos.append(Evento)
        if not self._GuardarEventos():
            return False
        if Fecha is not None:
            self.Seleccion = Fecha
            self.Anio, self.Mes = Fecha.year, Fecha.month
        self.Dibujar()
        self._RefrescarNotas()
        return True

    def ReemplazarEventosPlan(self, Nuevos, Desde, Hasta, Fecha=None):
        """Quita los bloques de Planifica del rango y agrega los nuevos.

        Conserva los eventos manuales y los del chat. Si falla el guardado,
        restaura la lista anterior para no dejar el calendario a medias.
        """
        Nuevos = [E for E in (Nuevos or []) if isinstance(E, dict)]
        self.Eventos = self._CargarEventos()
        Anteriores = list(self.Eventos)
        DesdeTexto = (Desde.isoformat() if hasattr(Desde, "isoformat")
                      else str(Desde or ""))
        HastaTexto = (Hasta.isoformat() if hasattr(Hasta, "isoformat")
                      else str(Hasta or ""))
        self.Eventos = [
            E for E in self.Eventos
            if not (
                E.get("origen") == "planifica"
                and DesdeTexto <= str(E.get("fecha", "") or "") <= HastaTexto)
        ]
        Ids = {str(E.get("id")) for E in self.Eventos
               if E.get("id") is not None}
        for Evento in Nuevos:
            Id = Evento.get("id")
            if Id is not None:
                if str(Id) in Ids:
                    continue
                Ids.add(str(Id))
            self.Eventos.append(Evento)
        if not self._GuardarEventos():
            self.Eventos = Anteriores
            return False
        if Fecha is not None:
            self.Seleccion = Fecha
            self.Anio, self.Mes = Fecha.year, Fecha.month
        self.Dibujar()
        self._RefrescarNotas()
        return True

    def EliminarEventos(self, Ids):
        """Quita del calendario las notas indicadas y guarda el resultado."""
        Ids = {str(Id) for Id in (Ids or [])}
        if not Ids:
            return True
        Anteriores = list(self.Eventos)
        self.Eventos = [
            E for E in self.Eventos
            if str(E.get("id")) not in Ids
        ]
        if not self._GuardarEventos():
            self.Eventos = Anteriores
            return False
        self.Dibujar()
        self._RefrescarNotas()
        return True

    def Recargar(self):
        """Relee el archivo y repinta la ventana sin cambiar de selección."""
        self.Eventos = self._CargarEventos()
        self.Dibujar()
        self._RefrescarNotas()

    def _RefrescarNotas(self):
        Notas = getattr(self, "_Notas", None)
        if Notas is None:
            return
        try:
            if Notas.Ventana.winfo_exists():
                Notas.Recargar()
        except tk.TclError:
            pass

    def _Tick(self):
        self._TareaTick = None
        try:
            if not self.Ventana.winfo_exists():
                return
            # El aviso lo manda el ciclo de recordatorios de la app (funciona
            # también con esta ventana cerrada); aquí solo se recarga el JSON.
            RevisarEventosCalendario()
            self.Eventos = self._CargarEventos()
            self._RefrescarNotas()
            self._TareaTick = self.Ventana.after(30000, self._Tick)
        except tk.TclError:
            pass

    def Dibujar(self):
        C = self.Lienzo
        Pal = tokens.Paleta()
        C.configure(bg=Pal["fondo"])
        C.delete("all")
        texto(C, 34, 26, "Calendario", "tituloGrande", Pal["texto"])
        texto(C, 34, 64, "Tu mes, tus días y el presente.",
              "pequeno", Pal["medio"])
        Enlace(C, "Cerrar", 700, 32, self.Cerrar, Rol="pequeno",
               Color=Pal["medio"], ColorHover=Pal["oro"],
               ColorLinea=Pal["oro"], LineaSiempre=False)
        linea(C, 34, 96, 746, 96, Pal["borde"])

        texto(C, 34, 116, f"{Meses[self.Mes - 1].title()} {self.Anio}",
              "titulo", Pal["texto"])
        self._Boton(C, "‹", 570, 114, 36, 34, self._Anterior, Pal)
        self._Boton(C, "›", 614, 114, 36, 34, self._Siguiente, Pal)
        self._Boton(C, "Hoy", 660, 114, 86, 34, self._Hoy, Pal)

        X0, Y0 = 34, 168
        AnchoCelda, AltoCelda = 101, 66
        for Indice, Dia in enumerate(Dias):
            Color = Pal["bajo"] if Indice >= 5 else Pal["medio"]
            texto(C, X0 + Indice * AnchoCelda + AnchoCelda / 2, Y0,
                  Dia, "dato", Color, "n")

        Primero = calendar.monthrange(self.Anio, self.Mes)[0]
        DiasMes = calendar.monthrange(self.Anio, self.Mes)[1]
        Hoy = datetime.date.today()
        for Dia in range(1, DiasMes + 1):
            Posicion = Primero + Dia - 1
            Fila, Columna = divmod(Posicion, 7)
            X = X0 + Columna * AnchoCelda
            Y = Y0 + 28 + Fila * AltoCelda
            Fecha = datetime.date(self.Anio, self.Mes, Dia)
            EsHoy = Fecha == Hoy
            EsSel = Fecha == self.Seleccion
            Finde = Columna >= 5
            Fondo = Pal["oro"] if EsSel else Pal["superficie"]
            Borde = Pal["oro"] if (EsSel or EsHoy) else Pal["borde"]
            Color = Pal["oscuro"] if EsSel else (
                Pal["bajo"] if Finde else Pal["texto"])
            Tag = f"cal:{Dia}"
            rect_redondeado(C, X + 3, Y + 3, X + AnchoCelda - 3,
                            Y + AltoCelda - 3, 8, Fondo, Borde, 1, (Tag,))
            C.create_text(X + AnchoCelda / 2, Y + 26, text=str(Dia),
                          fill=Color, font=tokens.Fuente("datoFuerte"),
                          tags=(Tag,))
            if EsHoy:
                C.create_oval(X + AnchoCelda / 2 - 3, Y + 41,
                              X + AnchoCelda / 2 + 3, Y + 47,
                              fill=Pal["oro"], outline="", tags=(Tag,))
            if any(E.get("fecha") == Fecha.isoformat() for E in self.Eventos):
                C.create_oval(X + AnchoCelda - 16, Y + 12,
                              X + AnchoCelda - 10, Y + 18,
                              fill=Pal["verde"], outline="", tags=(Tag,))
            C.tag_bind(Tag, "<Button-1>",
                       lambda E, F=Fecha: self._Elegir(F))
            C.tag_bind(Tag, "<ButtonRelease-3>",
                       lambda E, F=Fecha: self._MenuDia(E, F))
            C.tag_bind(Tag, "<ButtonRelease-2>",
                       lambda E, F=Fecha: self._MenuDia(E, F))
            C.tag_bind(Tag, "<Enter>", lambda E: C.configure(cursor="hand2"))
            C.tag_bind(Tag, "<Leave>", lambda E: C.configure(cursor=""))

        linea(C, 34, 596, 746, 596, Pal["borde"])
        texto(C, 34, 610,
              f"Seleccionado: {self.Seleccion.day} de "
              f"{Meses[self.Seleccion.month - 1]} de {self.Seleccion.year}",
              "pequeno", Pal["medio"])
        texto(C, 746, 610, "Hoy está marcado en dorado.", "pequeno",
              Pal["bajo"], "e")
        EventosDia = self.EventosDelDia(self.Seleccion)
        if not EventosDia:
            texto(C, 34, 638, "Sin notas este día.", "pequeno", Pal["bajo"])
        else:
            for Indice, Evento in enumerate(EventosDia[:5]):
                Tag = f"evento:{Evento.get('id')}"
                texto(C, 34, 638 + Indice * 22,
                      self._TextoEvento(Evento), "dato", Pal["texto"],
                      Tags=(Tag,))
                C.tag_bind(Tag, "<Button-1>",
                           lambda E, Id=Evento.get("id"): self._Editar(Id))
                C.tag_bind(Tag, "<ButtonRelease-3>",
                           lambda E, Id=Evento.get("id"): self._MenuEvento(E, Id))
                C.tag_bind(Tag, "<ButtonRelease-2>",
                           lambda E, Id=Evento.get("id"): self._MenuEvento(E, Id))
                C.tag_bind(Tag, "<Enter>", lambda E: C.configure(cursor="hand2"))
                C.tag_bind(Tag, "<Leave>", lambda E: C.configure(cursor=""))
            if len(EventosDia) > 5:
                Tag = "cal:masnotas"
                texto(C, 34, 638 + 5 * 22,
                      f"Ver todas las notas del día ({len(EventosDia)}) →",
                      "dato", Pal["oro"], Tags=(Tag,))
                C.tag_bind(Tag, "<Button-1>",
                           lambda E: (self._AbrirNotas(), "break")[1])
                C.tag_bind(Tag, "<Enter>",
                           lambda E: C.configure(cursor="hand2"))
                C.tag_bind(Tag, "<Leave>",
                           lambda E: C.configure(cursor=""))
        BotonCanvas(C, "Nueva nota", 34, 780, 150, 38,
                    self._Nuevo, Variante="primario")
        BotonCanvas(C, "Planifica", 198, 780, 150, 38,
                    self._Planificar, Variante="secundario", ConFlecha=True)
        BotonCanvas(C, "Notas", 362, 780, 130, 38,
                    self._AbrirNotas, Variante="secundario")

    @staticmethod
    def _TextoEvento(Evento):
        Hora = str(Evento.get("hora", "") or "")
        Fin = str(Evento.get("hora_fin", "") or "")
        if Evento.get("origen") in ("planifica", "chat") and Hora:
            try:
                Rango = (FormatearRango(Hora, Fin) if Fin
                         else FormatearHora(Hora))
            except ValueError:
                Rango = f"{Hora}–{Fin}" if Fin else Hora
        else:
            Rango = f"{Hora}–{Fin}" if Hora and Fin else (Hora or "todo el día")
        Texto = f"{Rango}  ·  {Evento.get('titulo', '')}"
        if Hora and TieneAlarma(Evento):
            Texto += "  ·  alarma"
        return Texto

    def _Boton(self, C, Etiqueta, X, Y, Ancho, Alto, Comando, Pal):
        Tag = f"calbtn:{Etiqueta}:{X}"
        rect_redondeado(C, X, Y, X + Ancho, Y + Alto, 8,
                        Pal["superficie"], Pal["borde"], 1, (Tag,))
        C.create_text(X + Ancho / 2, Y + Alto / 2, text=Etiqueta,
                      fill=Pal["medio"], font=tokens.Fuente("datoFuerte"),
                      tags=(Tag,))
        C.tag_bind(Tag, "<Button-1>", lambda E: (Comando(), "break")[1])
        C.tag_bind(Tag, "<Enter>", lambda E: C.configure(cursor="hand2"))
        C.tag_bind(Tag, "<Leave>", lambda E: C.configure(cursor=""))

    def _Nuevo(self):
        self._Formulario()

    def _Planificar(self):
        if (self._Planifica is not None
                and self._Planifica.Ventana.winfo_exists()):
            self._Planifica.Ventana.lift()
            return
        self._Planifica = VentanaPlanifica(self)

    def _Editar(self, Id):
        Evento = next((E for E in self.Eventos if E.get("id") == Id), None)
        if Evento is not None:
            self._Formulario(Evento)

    def _AbrirNotas(self):
        if (self._Notas is not None
                and self._Notas.Ventana.winfo_exists()):
            self._Notas.Recargar()
            self._Notas.Ventana.lift()
            self._Notas.Ventana.focus_set()
            self._Notas.Lista.focus_set()
            return
        self._Notas = VentanaNotasCalendario(self)

    def _Formulario(self, Evento=None, AlCambiar=None, Parent=None):
        VentanaPadre = Parent or self.Ventana
        V = tk.Toplevel(VentanaPadre)
        V.title("Evento")
        V.configure(bg=tokens.Paleta()["fondo"])
        V.geometry("460x390")
        try:
            if VentanaPadre.winfo_viewable():
                V.transient(VentanaPadre)
        except tk.TclError:
            pass
        Pal = tokens.Paleta()
        C = Lienzo(V, width=460, height=390)
        C.pack(fill=tk.BOTH, expand=True)
        texto(C, 22, 18, "Nueva nota" if Evento is None else "Editar nota",
              "titulo", Pal["texto"])
        Campos = {}
        EsPlan = bool(Evento and Evento.get("origen") == "planifica")
        HoraValor = (Evento or {}).get("hora", "")
        EtiquetaHora = "Hora (HH:MM, vacío = todo el día)"
        if EsPlan:
            EtiquetaHora = "Hora (ej. 6:30 pm, vacío = todo el día)"
            if HoraValor:
                try:
                    HoraValor = FormatearHora(HoraValor)
                except ValueError:
                    pass
        for Indice, (Clave, Etiqueta, Valor) in enumerate((
                ("titulo", "Título", (Evento or {}).get("titulo", "")),
                ("hora", EtiquetaHora, HoraValor),
                ("nota", "Nota", (Evento or {}).get("nota", "")))):
            texto(C, 22, 58 + Indice * 66, Etiqueta, "dato", Pal["medio"])
            Entrada = tk.Entry(
                C, font=("DejaVu Sans", 10), bd=0, highlightthickness=1,
                highlightbackground=Pal["borde"], bg=Pal["superficie"],
                fg=Pal["texto"], insertbackground=Pal["oro"])
            C.create_window(22, 76 + Indice * 66, window=Entrada,
                            anchor="nw", width=416, height=30)
            Entrada.insert(0, str(Valor))
            instalar_texto(Entrada, Editable=True)
            Campos[Clave] = Entrada

        def Guardar():
            Titulo = Campos["titulo"].get().strip()
            Hora = Campos["hora"].get().strip()
            if not Titulo:
                messagebox.showinfo("Calendario", "Pon un título.", parent=V)
                return
            if Hora:
                if EsPlan:
                    try:
                        _, Hora = NormalizarHora(Hora)
                    except ValueError:
                        messagebox.showinfo(
                            "Calendario",
                            "Hora inválida. Usa 6:30 pm o 18:30.",
                            parent=V)
                        return
                else:
                    if not re.match(r"^\d{1,2}:\d{2}$", Hora):
                        messagebox.showinfo(
                            "Calendario", "Hora inválida. Usa HH:MM.",
                            parent=V)
                        return
                    H, M = Hora.split(":")
                    Hora = f"{int(H):02d}:{int(M):02d}"
            Datos = CombinarEvento(
                Evento, self.Seleccion, Titulo, Hora,
                Campos["nota"].get().strip())
            if Evento is None:
                self.Eventos.append(Datos)
            else:
                for Indice, E in enumerate(self.Eventos):
                    if E.get("id") == Datos["id"]:
                        self.Eventos[Indice] = Datos
                        break
            self._GuardarEventos()
            self.Dibujar()
            V.destroy()
            if callable(AlCambiar):
                AlCambiar()
            else:
                self._RefrescarNotas()

        def Borrar():
            if Evento is not None:
                self.Eventos = [E for E in self.Eventos
                                if E.get("id") != Evento.get("id")]
                self._GuardarEventos()
                self.Dibujar()
            V.destroy()
            if callable(AlCambiar):
                AlCambiar()
            else:
                self._RefrescarNotas()

        BotonCanvas(C, "Guardar", 22, 300, 130, 38, Guardar,
                    Variante="primario")
        BotonCanvas(C, "Cancelar", 166, 300, 120, 38, V.destroy,
                    Variante="secundario")
        if Evento is not None:
            BotonCanvas(C, "Borrar", 300, 300, 120, 38, Borrar,
                        Variante="secundario")

    def _Elegir(self, Fecha):
        self.Seleccion = Fecha
        self.Dibujar()

    def _MenuDia(self, Evento, Fecha):
        MenuContexto(self.Ventana, [
            ("Nueva nota aquí",
             lambda: (self._Elegir(Fecha), self._Nuevo())),
            ("Ver este día", lambda: self._Elegir(Fecha)),
        ], Evento.x_root, Evento.y_root)
        return "break"

    def _MenuEvento(self, Evento, Id):
        MenuContexto(self.Ventana, [
            ("Editar", lambda: self._Editar(Id)),
            ("Borrar", lambda: self._BorrarEvento(Id)),
        ], Evento.x_root, Evento.y_root)
        return "break"

    def _BorrarEvento(self, Id):
        self.Eventos = [E for E in self.Eventos if E.get("id") != Id]
        self._GuardarEventos()
        self.Dibujar()


    def _Anterior(self):
        if self.Mes == 1:
            self.Mes, self.Anio = 12, self.Anio - 1
        else:
            self.Mes -= 1
        self.Dibujar()

    def _Siguiente(self):
        if self.Mes == 12:
            self.Mes, self.Anio = 1, self.Anio + 1
        else:
            self.Mes += 1
        self.Dibujar()

    def _Hoy(self):
        Hoy = datetime.date.today()
        self.Anio, self.Mes, self.Seleccion = Hoy.year, Hoy.month, Hoy
        self.Dibujar()

    def Cerrar(self):
        if self._TareaTick is not None:
            try:
                self.Ventana.after_cancel(self._TareaTick)
            except tk.TclError:
                pass
            self._TareaTick = None
        if self._Planifica is not None:
            self._Planifica.Cerrar()
            self._Planifica = None
        if self._Notas is not None:
            self._Notas.Cerrar()
            self._Notas = None
        try:
            self.Ventana.destroy()
        except tk.TclError:
            pass
