"""Menú de notas de un día del Calendario, con el patrón de Plantillas."""
import tkinter as tk
from tkinter import messagebox

from ..reminders import TieneAlarma
from ..times import FormatearHora, FormatearRango
from .acciones import ArrastreSeleccionCanvas, MenuContexto
from .kit import BotonCanvas, DibujarCheck, Enlace, Lienzo, tokens
from .kit.lienzo import linea, texto

Dias = ("lunes", "martes", "miércoles", "jueves", "viernes",
        "sábado", "domingo")
Meses = ("enero", "febrero", "marzo", "abril", "mayo", "junio",
         "julio", "agosto", "septiembre", "octubre", "noviembre",
         "diciembre")


def FechaEspanol(Fecha):
    return (f"{Dias[Fecha.weekday()]} {Fecha.day} de "
            f"{Meses[Fecha.month - 1]} de {Fecha.year}")


class VentanaNotasCalendario:
    """Lista las notas de un día y permite abrirlas, crearlas o borrarlas."""

    Ancho = 620
    Alto = 600

    def __init__(self, Calendario):
        self.Calendario = Calendario
        self.Fecha = Calendario.Seleccion
        self.Ventana = tk.Toplevel(Calendario.Ventana)
        self.Ventana.title("Notas")
        self.Pal = tokens.Paleta()
        self.Ventana.configure(bg=self.Pal["fondo"])
        self.Ventana.resizable(False, False)
        try:
            if Calendario.Ventana.winfo_viewable():
                self.Ventana.transient(Calendario.Ventana)
        except tk.TclError:
            pass
        self.Eventos = []
        self.Seleccion = set()
        self._TodoActivo = False
        self._Construir()
        self.Recargar()
        self.Ventana.protocol("WM_DELETE_WINDOW", self.Cerrar)
        self.Ventana.bind("<Escape>", lambda E: self.Cerrar())
        self._Centrar()
        try:
            self.Ventana.update()
            self.Ventana.grab_set()
        except tk.TclError:
            pass
        self.Ventana.after(0, self.Lista.focus_set)

    def _Construir(self):
        Pal = self.Pal
        C = Lienzo(self.Ventana, width=self.Ancho, height=self.Alto)
        C.pack(fill=tk.BOTH, expand=True)
        self.Lienzo = C

        texto(C, 28, 24, "Notas", "tituloGrande", Pal["texto"])
        texto(C, 28, 60,
              "Notas y horarios del " + FechaEspanol(self.Fecha) + ".",
              "pequeno", Pal["medio"])
        AnchoCerrar = tokens.AnchoTexto(C, "Cerrar", "pequeno")
        Enlace(C, "Cerrar", 560, 30, self.Cerrar, Rol="pequeno",
               Color=Pal["medio"], ColorHover=Pal["oro"],
               ColorLinea=Pal["oro"], LineaSiempre=False)
        linea(C, 28, 92, 592, 92, Pal["borde"])

        C.create_rectangle(24, 100, 44, 120, fill=Pal["superficie"],
                           outline="", tags=("notas:todo",))
        DibujarCheck(C, 27, 103, False, "notas:todo:chk", Pal)
        C.create_text(50, 110, anchor="w", text="Seleccionar todo",
                      fill=Pal["medio"], font=tokens.Fuente("pequeno"),
                      tags=("notas:todo",))
        self._Conteo = C.create_text(
            592, 110, anchor="e", text="", fill=Pal["bajo"],
            font=tokens.Fuente("dato"))
        C.tag_bind("notas:todo", "<Button-1>", self._AlternarTodo)
        C.tag_bind("notas:todo:chk", "<Button-1>", self._AlternarTodo)
        C.tag_bind("notas:todo", "<Enter>",
                   lambda E: C.configure(cursor="hand2"))
        C.tag_bind("notas:todo", "<Leave>",
                   lambda E: C.configure(cursor=""))

        MarcoLista = tk.Frame(self.Ventana, bg=Pal["fondo"])
        C.create_window(28, 130, window=MarcoLista, anchor="nw",
                        width=564, height=380)
        self.Lista = tk.Canvas(MarcoLista, bg=Pal["fondo"],
                               highlightthickness=0, bd=0, cursor="hand2")
        self.BarraLista = tk.Scrollbar(
            MarcoLista, orient="vertical", command=self.Lista.yview)
        self.Lista.configure(yscrollcommand=self.BarraLista.set)
        self.BarraLista.pack(side=tk.RIGHT, fill=tk.Y)
        self.Lista.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.AnchoFila = 540

        def Rueda(Evento):
            if getattr(Evento, "num", None) == 4:
                self.Lista.yview_scroll(-3, "units")
            elif getattr(Evento, "num", None) == 5:
                self.Lista.yview_scroll(3, "units")
            elif getattr(Evento, "delta", 0):
                self.Lista.yview_scroll(
                    -3 if Evento.delta > 0 else 3, "units")
            return "break"

        self.Lista.bind("<Button-4>", Rueda)
        self.Lista.bind("<Button-5>", Rueda)
        self.Lista.bind("<MouseWheel>", Rueda)

        ArrastreSeleccionCanvas(
            self.Lista,
            Filas=self._Filas,
            Valor=lambda Id: str(Id) in self.Seleccion,
            AlMarcar=self._Marcar,
            AlRefrescar=self.Recargar,
            AlClick=self._ClicFila,
            CheckboxX=34,
            AlMenuDer=self._MenuFila,
        )

        BotonCanvas(C, "Abrir", 28, 532, 110, 38,
                    self._AbrirSeleccionada, Variante="primario")
        BotonCanvas(C, "Nueva nota", 150, 532, 170, 38,
                    self._NuevaNota, Variante="secundario")
        BotonCanvas(C, "Borrar", 332, 532, 110, 38,
                    self._BorrarSeleccionadas, Variante="secundario")
        BotonCanvas(C, "Cerrar", 454, 532, 110, 38,
                    self.Cerrar, Variante="secundario")

    def _Centrar(self):
        self.Ventana.update_idletasks()
        Padre = self.Calendario.Ventana
        try:
            X = Padre.winfo_rootx() + max(
                0, (Padre.winfo_width() - self.Ancho) // 2)
            Y = Padre.winfo_rooty() + max(
                0, (Padre.winfo_height() - self.Alto) // 2)
        except tk.TclError:
            X = max(0, (self.Ventana.winfo_screenwidth() - self.Ancho) // 2)
            Y = max(0, (self.Ventana.winfo_screenheight() - self.Alto) // 2)
        self.Ventana.geometry(f"{self.Ancho}x{self.Alto}+{X}+{Y}")

    # ------------------------------------------------------------- auxiliares
    @staticmethod
    def _Horario(Evento):
        Hora = str(Evento.get("hora", "") or "")
        Fin = str(Evento.get("hora_fin", "") or "")
        if not Hora:
            return "todo el día"
        if Evento.get("origen") == "planifica":
            try:
                return FormatearRango(Hora, Fin) if Fin else FormatearHora(Hora)
            except ValueError:
                pass
        return f"{Hora}–{Fin}" if Fin else Hora

    def _Meta(self, Evento):
        Texto = self._Horario(Evento)
        Hora = str(Evento.get("hora", "") or "")
        if Hora and TieneAlarma(Evento):
            Texto += " · alarma"
        return Texto

    def _Filas(self):
        return [(str(Evento.get("id")), 8 + Indice * 52, 48)
                for Indice, Evento in enumerate(self.Eventos)]

    def _LeerEventos(self):
        return [dict(E) for E in self.Calendario.EventosDelDia(self.Fecha)]

    def _Evento(self, Id):
        for Evento in self.Eventos:
            if str(Evento.get("id")) == str(Id):
                return Evento
        return None

    # ---------------------------------------------------------------- pintado
    def _PintarTodo(self):
        try:
            self.Lienzo.delete("notas:todo:chk")
            DibujarCheck(self.Lienzo, 27, 103, self._TodoActivo,
                         "notas:todo:chk", self.Pal)
        except tk.TclError:
            pass

    def Recargar(self, _Evento=None):
        try:
            if not self.Ventana.winfo_exists():
                return
            self.Eventos = self._LeerEventos()
            Ids = {str(E.get("id")) for E in self.Eventos
                   if E.get("id") is not None}
            self.Seleccion.intersection_update(Ids)
            self._TodoActivo = bool(self.Eventos) and all(
                Id in self.Seleccion for Id in Ids)
            self._PintarTodo()
            self.Lista.delete("all")
            Cantidad = len(self.Eventos)
            self.Lienzo.itemconfigure(
                self._Conteo,
                text=("1 nota" if Cantidad == 1 else f"{Cantidad} notas"))
            if not self.Eventos:
                self.Lista.create_text(
                    self.AnchoFila // 2, 160,
                    text="No hay notas para este día.\nUsa «Nueva nota» para crear la primera.",
                    fill=self.Pal["bajo"], font=tokens.Fuente("pequeno"),
                    justify="center")
                self.Lista.configure(scrollregion=(0, 0, self.AnchoFila, 380))
                return
            Pal = self.Pal
            Y = 8
            for Indice, Evento in enumerate(self.Eventos):
                Id = str(Evento.get("id"))
                Activo = Id in self.Seleccion
                self.Lista.create_rectangle(
                    0, Y, self.AnchoFila, Y + 48,
                    fill=Pal["superficie"],
                    outline=Pal["oro"] if Activo else Pal["borde"],
                    width=1)
                DibujarCheck(self.Lista, 14, Y + 16, Activo,
                             f"notas:{Indice}:chk", Pal)
                Titulo = tokens.Recortar(
                    self.Lista, str(Evento.get("titulo", "") or "Sin título"),
                    420, "cuerpoFuerte")
                self.Lista.create_text(
                    38, Y + 15, anchor="w", text=Titulo,
                    fill=Pal["texto"], font=tokens.Fuente("cuerpoFuerte"))
                self.Lista.create_text(
                    38, Y + 34, anchor="w",
                    text=tokens.Recortar(self.Lista, self._Meta(Evento),
                                         420, "dato"),
                    fill=Pal["medio"], font=tokens.Fuente("dato"))
                self.Lista.create_text(
                    self.AnchoFila - 14, Y + 24, anchor="e", text="Abrir",
                    fill=Pal["oro"], font=tokens.Fuente("dato"))
                Y += 52
            self.Lista.configure(
                scrollregion=(0, 0, self.AnchoFila, max(Y + 8, 380)))
        except tk.TclError:
            pass

    # -------------------------------------------------------------- acciones
    def _Marcar(self, Id, Activo):
        if Activo:
            self.Seleccion.add(str(Id))
        else:
            self.Seleccion.discard(str(Id))

    def _ClicFila(self, Id, EsCheck):
        if EsCheck:
            if str(Id) in self.Seleccion:
                self.Seleccion.discard(str(Id))
            else:
                self.Seleccion.add(str(Id))
            self.Recargar()
            return "break"
        self._AbrirEvento(Id)
        return "break"

    def _AlternarTodo(self, _Evento=None):
        self._TodoActivo = not self._TodoActivo
        if self._TodoActivo:
            self.Seleccion.update(
                str(E.get("id")) for E in self.Eventos
                if E.get("id") is not None)
        else:
            self.Seleccion.clear()
        self.Recargar()
        return "break"

    def _AbrirEvento(self, Id):
        Evento = self._Evento(Id)
        if Evento is None:
            self.Recargar()
            return
        self.Calendario._Formulario(
            Evento, AlCambiar=self.Recargar, Parent=self.Ventana)

    def _AbrirSeleccionada(self):
        if len(self.Seleccion) != 1:
            messagebox.showinfo(
                "Notas", "Marca una sola nota para abrirla.",
                parent=self.Ventana)
            return
        self._AbrirEvento(next(iter(self.Seleccion)))

    def _NuevaNota(self):
        self.Calendario._Formulario(
            None, AlCambiar=self.Recargar, Parent=self.Ventana)

    def _BorrarSeleccionadas(self):
        if not self.Seleccion:
            messagebox.showinfo(
                "Notas", "Marca al menos una nota para borrarla.",
                parent=self.Ventana)
            return
        Ids = list(self.Seleccion)
        if len(Ids) == 1:
            Evento = self._Evento(Ids[0]) or {}
            Pregunta = f"¿Borrar la nota «{Evento.get('titulo', 'Sin título')}»?"
        else:
            Pregunta = f"¿Borrar {len(Ids)} notas?"
        if not messagebox.askyesno("Notas", Pregunta, parent=self.Ventana):
            return
        if not self.Calendario.EliminarEventos(Ids):
            messagebox.showerror(
                "Notas", "No se pudieron borrar las notas.",
                parent=self.Ventana)
            return
        self.Seleccion.clear()
        self.Recargar()

    def _MenuFila(self, Id, X, Y):
        def AbrirEsta():
            self._AbrirEvento(Id)

        def BorrarEsta():
            self.Seleccion.clear()
            self.Seleccion.add(str(Id))
            self.Recargar()
            self._BorrarSeleccionadas()

        MenuContexto(self.Ventana, [
            ("Abrir", AbrirEsta),
            None,
            ("Borrar…", BorrarEsta),
        ], X, Y)
        return "break"

    def Cerrar(self):
        try:
            self.Ventana.grab_release()
        except tk.TclError:
            pass
        try:
            self.Ventana.destroy()
        except tk.TclError:
            pass
        try:
            self.Calendario.Ventana.lift()
            self.Calendario.Ventana.focus_set()
        except tk.TclError:
            pass
