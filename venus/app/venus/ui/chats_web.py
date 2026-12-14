"""Ventana de chats web con nombre (estilo del Historial).

Cada chat se guarda con nombre único por sitio y su URL. La memoria la
mantiene el sitio; aquí se elige a qué chat manda Venus.
"""
from __future__ import annotations

import tkinter as tk
from tkinter import messagebox

from ia.codigo.proveedores import GuardarConfig, LeerConfig
from ia.codigo.web import chats
from ia.codigo.web.motor_web import SitioDeUrl
from .acciones import ArrastreSeleccionCanvas, MenuContexto
from .dialogs import PedirTextoDialogo
from .kit import BotonCanvas, DibujarCheck, Enlace, Lienzo, tokens
from .kit.lienzo import linea, texto


class VentanaChatsWeb:
    def __init__(self, Padre, IdIA, AlCambiar=None):
        self.IdIA = IdIA
        self.AlCambiar = AlCambiar
        self.Padre = Padre
        self.Pal = tokens.Paleta()
        self.Proveedor = LeerConfig(IdIA)
        Url = (getattr(self.Proveedor, "SitioWeb", "")
               or getattr(self.Proveedor, "BaseUrl", ""))
        self.Sitio = SitioDeUrl(Url) or "web"
        self._GrabAnterior = None
        try:
            if Padre is not None:
                self._GrabAnterior = Padre.grab_current()
        except tk.TclError:
            pass
        self._Ancho, self._Alto = 740, 600
        self._Chats = []
        self._Seleccion = set()
        self._TodoActivo = False

        self.Ventana = tk.Toplevel(Padre)
        self.Ventana.title("Chats web")
        self.Ventana.configure(bg=self.Pal["fondo"])
        self.Ventana.geometry(f"{self._Ancho}x{self._Alto}")
        self.Ventana.minsize(self._Ancho, self._Alto)
        try:
            if Padre is not None and Padre.winfo_viewable():
                self.Ventana.transient(Padre)
        except tk.TclError:
            pass
        self._Construir()
        self._Cargar()
        self.Ventana.bind("<Escape>", lambda E: self.Cerrar())
        self.Ventana.protocol("WM_DELETE_WINDOW", self.Cerrar)
        self._Centrar()
        try:
            self.Ventana.update()
            self.Ventana.grab_set()
        except tk.TclError:
            pass
        self._Lienzo.focus_set()

    # ------------------------------------------------------------------
    def _Construir(self):
        Pal = self.Pal
        C = self._Lienzo = Lienzo(
            self.Ventana, width=self._Ancho, height=self._Alto)
        C.pack(fill=tk.BOTH, expand=True)

        texto(C, 28, 24, "Chats web", "tituloGrande", Pal["texto"])
        texto(C, 28, 60,
              f"Chats de {self.Sitio} guardados en este equipo.",
              "pequeno", Pal["medio"])
        Enlace(C, "Cerrar", self._Ancho - 60, 30, self.Cerrar, Rol="pequeno",
               Color=Pal["medio"], ColorHover=Pal["oro"],
               ColorLinea=Pal["oro"], LineaSiempre=False)
        linea(C, 28, 92, self._Ancho - 28, 92, Pal["borde"])

        # Seleccionar todo, como en el Historial.
        C.create_rectangle(24, 100, 44, 120, fill=Pal["superficie"],
                           outline="", tags=("chats:todo",))
        DibujarCheck(C, 27, 103, False, "chats:todo:chk", Pal)
        C.create_text(50, 110, anchor="w", text="Seleccionar todo",
                      fill=Pal["medio"], font=tokens.Fuente("pequeno"),
                      tags=("chats:todo",))
        self._EstadoTexto = C.create_text(
            self._Ancho - 28, 110, anchor="e", text="", fill=Pal["medio"],
            font=tokens.Fuente("pequeno"))
        C.tag_bind("chats:todo", "<Button-1>", self._AlternarTodo)
        C.tag_bind("chats:todo:chk", "<Button-1>", self._AlternarTodo)
        C.tag_bind("chats:todo", "<Enter>",
                   lambda E: C.configure(cursor="hand2"))
        C.tag_bind("chats:todo", "<Leave>",
                   lambda E: C.configure(cursor=""))

        MarcoLista = tk.Frame(self.Ventana, bg=Pal["fondo"])
        C.create_window(28, 130, window=MarcoLista, anchor="nw",
                        width=self._Ancho - 56, height=380)
        self._Lista = tk.Canvas(MarcoLista, bg=Pal["fondo"],
                                highlightthickness=0, bd=0, cursor="hand2")
        Barra = tk.Scrollbar(MarcoLista, orient="vertical",
                             command=self._Lista.yview)
        self._Lista.configure(yscrollcommand=Barra.set)
        Barra.pack(side=tk.RIGHT, fill=tk.Y)
        self._Lista.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        Lista = self._Lista
        self._AnchoFila = 660

        def _Rueda(Evento):
            if getattr(Evento, "num", None) == 4:
                Lista.yview_scroll(-3, "units")
            elif getattr(Evento, "num", None) == 5:
                Lista.yview_scroll(3, "units")
            elif getattr(Evento, "delta", 0):
                Lista.yview_scroll(-3 if Evento.delta > 0 else 3, "units")
            return "break"

        Lista.bind("<Button-4>", _Rueda)
        Lista.bind("<Button-5>", _Rueda)
        Lista.bind("<MouseWheel>", _Rueda)

        ArrastreSeleccionCanvas(
            Lista,
            Filas=lambda: [(Chat.get("nombre", ""), 8 + Indice * 48, 42)
                           for Indice, Chat in enumerate(self._Chats)],
            Valor=lambda Nombre: Nombre in self._Seleccion,
            AlMarcar=self._Marcar,
            AlRefrescar=self._Pintar,
            AlClick=self._ClicFila,
            CheckboxX=34,
            AlMenuDer=self._MenuFila,
        )

        BotonCanvas(C, "Usar en esta IA", 28, 532, 160, 38,
                    self._UsarMarcado, Variante="primario")
        BotonCanvas(C, "Nuevo chat…", 200, 532, 125, 38,
                    self._Nuevo, Variante="secundario")
        BotonCanvas(C, "Renombrar", 337, 532, 115, 38,
                    self._Renombrar, Variante="secundario")
        BotonCanvas(C, "Eliminar", 464, 532, 105, 38,
                    self._Eliminar, Variante="secundario")
        BotonCanvas(C, "Cerrar", 581, 532, 100, 38,
                    self.Cerrar, Variante="secundario")

    # ------------------------------------------------------------------
    def _Avisar(self):
        if callable(self.AlCambiar):
            self.AlCambiar()

    def _Centrar(self):
        try:
            self.Ventana.update_idletasks()
            if self.Padre is not None and self.Padre.winfo_viewable():
                X = self.Padre.winfo_rootx() + max(
                    0, (self.Padre.winfo_width() - self._Ancho) // 2)
                Y = self.Padre.winfo_rooty() + max(
                    0, (self.Padre.winfo_height() - self._Alto) // 2)
                self.Ventana.geometry(
                    f"{self._Ancho}x{self._Alto}+{X}+{Y}")
        except tk.TclError:
            pass

    def _Cargar(self):
        self._Chats = chats.Listar(self.Sitio)
        self._Seleccion.intersection_update(
            Chat.get("nombre", "") for Chat in self._Chats)
        self._Pintar()

    # ------------------------------------------------------------------
    def _PintarTodo(self):
        self._Lienzo.delete("chats:todo:chk")
        DibujarCheck(self._Lienzo, 27, 103, self._TodoActivo,
                     "chats:todo:chk", self.Pal)

    def _AlternarTodo(self, _Evento=None):
        self._TodoActivo = not self._TodoActivo
        if self._TodoActivo:
            self._Seleccion.update(
                Chat.get("nombre", "") for Chat in self._Chats)
        else:
            self._Seleccion.clear()
        self._Pintar()
        return "break"

    def _Marcar(self, Nombre, Activo):
        if Activo:
            self._Seleccion.add(Nombre)
        else:
            self._Seleccion.discard(Nombre)

    def _ClicFila(self, Nombre, EsCheck):
        if EsCheck:
            if Nombre in self._Seleccion:
                self._Seleccion.discard(Nombre)
            else:
                self._Seleccion.add(Nombre)
            self._Pintar()
            return "break"
        self._Usar(Nombre)
        return "break"

    def _MenuFila(self, Nombre, X, Y):
        def UsarEsta():
            self._Usar(Nombre)

        def RenombrarEsta():
            self._Seleccion = {Nombre}
            self._Pintar()
            self._Renombrar()

        def BorrarEsta():
            self._Seleccion = {Nombre}
            self._Pintar()
            self._Eliminar()

        MenuContexto(self.Ventana, [
            ("Usar", UsarEsta),
            ("Renombrar…", RenombrarEsta),
            None,
            ("Eliminar…", BorrarEsta),
        ], X, Y)
        return "break"

    def _Pintar(self):
        Lista = self._Lista
        Pal = self.Pal
        AnchoFila = self._AnchoFila
        Lista.delete("all")
        Nombres = [Chat.get("nombre", "") for Chat in self._Chats]
        self._TodoActivo = bool(Nombres) and all(
            Nombre in self._Seleccion for Nombre in Nombres)
        self._PintarTodo()
        Activo = (getattr(self.Proveedor, "ChatWeb", "") or "").strip()
        self._Lienzo.itemconfigure(
            self._EstadoTexto,
            text=(f"Chat activo: {Activo}" if Activo
                  else "Chat activo: ninguno (se creará al enviar)"))
        if not self._Chats:
            Lista.create_text(
                AnchoFila // 2, 170,
                text="Todavía no hay chats web guardados.",
                fill=Pal["bajo"], font=tokens.Fuente("cuerpo"))
            Lista.create_text(
                AnchoFila // 2, 197,
                text="Usa «Nuevo chat…» para crear el primero.",
                fill=Pal["bajo"], font=tokens.Fuente("pequeno"))
            Lista.configure(scrollregion=(0, 0, AnchoFila, 380))
            return
        Y = 8
        for Indice, Chat in enumerate(self._Chats):
            Nombre = Chat.get("nombre", "")
            Marcado = Nombre in self._Seleccion
            EsActivo = Nombre.lower() == Activo.lower()
            Tag = f"chatweb:{Indice}"
            Lista.create_rectangle(
                0, Y, AnchoFila, Y + 42, fill=Pal["superficie"],
                outline=Pal["oro"] if Marcado else Pal["borde"],
                width=1, tags=(Tag,))
            DibujarCheck(Lista, 14, Y + 13, Marcado, f"{Tag}:chk", Pal)
            Lista.create_text(
                38, Y + 14, anchor="w",
                text=tokens.Recortar(Lista, Nombre, 540, "cuerpoFuerte"),
                fill=Pal["oro"] if EsActivo else Pal["texto"],
                font=tokens.Fuente("cuerpoFuerte"), tags=(Tag,))
            Lista.create_text(
                38, Y + 31, anchor="w",
                text=tokens.Recortar(
                    Lista, Chat.get("url", "") or "(sin URL)", 540, "dato"),
                fill=Pal["bajo"], font=tokens.Fuente("dato"), tags=(Tag,))
            Lista.create_text(
                AnchoFila - 14, Y + 21, anchor="e", text="Usar",
                fill=Pal["oro"], font=tokens.Fuente("dato"), tags=(Tag,))
            Y += 48
        Lista.configure(scrollregion=(0, 0, AnchoFila, Y + 8))

    # ------------------------------------------------------------------
    def _UsarMarcado(self):
        if len(self._Seleccion) != 1:
            messagebox.showinfo(
                "Chats web", "Marca un solo chat para usarlo.",
                parent=self.Ventana)
            return
        self._Usar(next(iter(self._Seleccion)))

    def _Usar(self, Nombre):
        try:
            GuardarConfig(self.IdIA, ChatWeb=Nombre)
        except Exception as E:
            messagebox.showerror("Chats web", f"No se pudo guardar:\n{E}",
                                 parent=self.Ventana)
            return
        self.Proveedor = LeerConfig(self.IdIA)
        self._Seleccion = {Nombre}
        self._Cargar()
        self._Avisar()

    def _Nuevo(self):
        Nombre = PedirTextoDialogo(
            self.Ventana, "Chat nuevo", "Nombre único para este chat:",
            LargoMaximo=chats.LARGO_MAX)
        if not Nombre:
            return
        try:
            Chat = chats.Crear(Nombre, self.Sitio)
        except chats.ErrorChats as E:
            messagebox.showerror("Chats web", str(E), parent=self.Ventana)
            return
        try:
            GuardarConfig(self.IdIA, ChatWeb=Chat["nombre"])
        except Exception as E:
            messagebox.showerror("Chats web", f"No se pudo guardar:\n{E}",
                                 parent=self.Ventana)
            return
        self.Proveedor = LeerConfig(self.IdIA)
        self._Seleccion = {Chat["nombre"]}
        self._Cargar()
        self._Avisar()

    def _Renombrar(self):
        if len(self._Seleccion) != 1:
            messagebox.showinfo(
                "Chats web", "Marca un solo chat para renombrarlo.",
                parent=self.Ventana)
            return
        Viejo = next(iter(self._Seleccion))
        Nuevo = PedirTextoDialogo(
            self.Ventana, "Renombrar chat web", "Nuevo nombre del chat:",
            Inicial=Viejo, LargoMaximo=chats.LARGO_MAX)
        if not Nuevo:
            return
        try:
            Chat = chats.Renombrar(Viejo, Nuevo, self.Sitio)
        except chats.ErrorChats as E:
            messagebox.showerror("Chats web", str(E), parent=self.Ventana)
            return
        Nombre = Chat["nombre"]
        Activo = (getattr(self.Proveedor, "ChatWeb", "") or "").strip()
        if Activo.lower() == Viejo.lower():
            try:
                GuardarConfig(self.IdIA, ChatWeb=Nombre)
            except Exception as E:
                messagebox.showerror("Chats web", f"No se pudo guardar:\n{E}",
                                     parent=self.Ventana)
                return
            self.Proveedor = LeerConfig(self.IdIA)
        self._Seleccion = {Nombre}
        self._Cargar()
        self._Avisar()

    def _Eliminar(self):
        if not self._Seleccion:
            messagebox.showinfo(
                "Chats web", "Marca algún chat para eliminarlo.",
                parent=self.Ventana)
            return
        Nombres = sorted(self._Seleccion)
        if len(Nombres) == 1:
            Pregunta = f"¿Eliminar «{Nombres[0]}»?"
        else:
            Pregunta = (f"¿Eliminar {len(Nombres)} chats?\n\n"
                        "Esta acción no se puede deshacer.")
        if not messagebox.askyesno("Chats web", Pregunta,
                                   parent=self.Ventana):
            return
        Activo = (getattr(self.Proveedor, "ChatWeb", "") or "").lower()
        if any(Nombre.lower() == Activo for Nombre in Nombres):
            try:
                GuardarConfig(self.IdIA, ChatWeb="")
            except Exception:
                pass
            self.Proveedor = LeerConfig(self.IdIA)
        for Nombre in Nombres:
            chats.Borrar(Nombre, self.Sitio)
        self._Seleccion.clear()
        self._Cargar()
        self._Avisar()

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
            if (self._GrabAnterior is not None
                    and self._GrabAnterior.winfo_exists()):
                self._GrabAnterior.grab_set()
        except tk.TclError:
            pass


class DialogoNombreChat:
    """Pide el nombre del chat web antes de iniciar (o elige uno existente)."""

    def __init__(self, Padre, Sitio):
        self.Sitio = Sitio or "web"
        self.Resultado = None
        self.Pal = tokens.Paleta()
        self.Ventana = tk.Toplevel(Padre)
        self.Ventana.title("Nombre del chat web")
        self.Ventana.configure(bg=self.Pal["fondo"])
        self.Ventana.geometry("520x420")
        try:
            self.Ventana.transient(Padre)
        except tk.TclError:
            pass
        self._Construir()
        self.Ventana.protocol("WM_DELETE_WINDOW", self.Cancelar)

    def _Construir(self):
        Pal = self.Pal
        Caja = tk.Frame(self.Ventana, bg=Pal["fondo"])
        Caja.pack(fill=tk.BOTH, expand=True, padx=14, pady=12)
        tk.Label(Caja, text="Ponle nombre al chat web antes de empezar",
                 bg=Pal["fondo"], fg=Pal["texto"],
                 font=("DejaVu Sans", 13, "bold")).pack(anchor="w")
        tk.Label(
            Caja,
            text=("La IA principal es web. Este chat necesita un nombre único "
                  "por sitio para conservar la memoria."),
            bg=Pal["fondo"], fg=Pal["medio"], wraplength=470,
            justify="left", font=("DejaVu Sans", 9)).pack(anchor="w", pady=(4, 8))

        tk.Label(Caja, text="Chats existentes", bg=Pal["fondo"],
                 fg=Pal["medio"], font=("DejaVu Sans", 9)).pack(anchor="w")
        self.Lista = tk.Listbox(
            Caja, height=6, bg=Pal["superficie"], fg=Pal["texto"],
            selectbackground=Pal["oro"], selectforeground=Pal["fondo"],
            relief="flat", font=("DejaVu Sans", 10))
        self.Lista.pack(fill=tk.BOTH, expand=True)
        self._Nombres = [C.get("nombre", "") for C in chats.Listar(self.Sitio)]
        for Nombre in self._Nombres:
            self.Lista.insert(tk.END, Nombre)
        self.Lista.bind("<Double-1>", lambda E: self._Usar())

        FilaUsar = tk.Frame(Caja, bg=Pal["fondo"])
        FilaUsar.pack(fill=tk.X, pady=6)
        tk.Button(FilaUsar, text="Usar seleccionado", command=self._Usar,
                  font=("DejaVu Sans", 9), fg=Pal["texto"],
                  bg=Pal["superficie"], relief="flat", bd=0,
                  padx=10, pady=3).pack(side=tk.LEFT)
        tk.Button(FilaUsar, text="Cancelar", command=self.Cancelar,
                  font=("DejaVu Sans", 9), fg=Pal["medio"],
                  bg=Pal["fondo"], relief="flat", bd=0).pack(side=tk.RIGHT)

        tk.Label(Caja, text="Nombre nuevo", bg=Pal["fondo"],
                 fg=Pal["medio"], font=("DejaVu Sans", 9)).pack(anchor="w",
                                                               pady=(8, 2))
        self.Campo = tk.Entry(Caja, bg=Pal["superficie"], fg=Pal["texto"],
                              insertbackground=Pal["texto"], relief="flat",
                              font=("DejaVu Sans", 11))
        self.Campo.pack(fill=tk.X, ipady=5)
        self.Campo.bind("<Return>", lambda E: self._Crear())
        tk.Button(Caja, text="Crear y usar", command=self._Crear,
                  font=("DejaVu Sans", 10, "bold"), fg=Pal["fondo"],
                  bg=Pal["oro"], relief="flat", bd=0,
                  padx=14, pady=4).pack(anchor="w", pady=(8, 0))
        self.Campo.focus_set()

    def _Usar(self):
        if not self.Lista.curselection():
            return
        self.Resultado = self._Nombres[self.Lista.curselection()[0]]
        self.Ventana.destroy()

    def _Crear(self):
        Nombre = self.Campo.get().strip()
        if not Nombre:
            messagebox.showinfo("Chats web", "Escribe un nombre.",
                                parent=self.Ventana)
            return
        try:
            chats.Crear(Nombre, self.Sitio)
            self.Resultado = chats.NombreValido(Nombre)
        except chats.ErrorChats as E:
            messagebox.showerror("Chats web", str(E), parent=self.Ventana)
            return
        self.Ventana.destroy()

    def Cancelar(self):
        self.Resultado = None
        self.Ventana.destroy()

    def Mostrar(self):
        try:
            self.Ventana.grab_set()
            self.Ventana.wait_window()
        except tk.TclError:
            pass
        return self.Resultado
