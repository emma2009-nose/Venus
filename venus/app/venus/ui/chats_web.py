"""Ventana de chats web con nombre.

Cada chat se guarda con nombre único por sitio y su URL. La memoria la
mantiene el sitio; aquí se elige a qué chat manda Venus.
"""
from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, simpledialog, ttk

from ia.codigo.proveedores import GuardarConfig, LeerConfig
from ia.codigo.web import chats
from ia.codigo.web.motor_web import SitioDeUrl
from .kit import tokens


class VentanaChatsWeb:
    def __init__(self, Padre, IdIA, AlCambiar=None):
        self.IdIA = IdIA
        self.AlCambiar = AlCambiar
        self.Pal = tokens.Paleta()
        self.Proveedor = LeerConfig(IdIA)
        Url = (getattr(self.Proveedor, "SitioWeb", "")
               or getattr(self.Proveedor, "BaseUrl", ""))
        self.Sitio = SitioDeUrl(Url) or "web"

        self.Ventana = tk.Toplevel(Padre)
        self.Ventana.title("Chats web")
        self.Ventana.configure(bg=self.Pal["fondo"])
        self.Ventana.geometry("720x420")
        try:
            self.Ventana.transient(Padre)
            self.Ventana.grab_set()
        except tk.TclError:
            pass
        self._Construir()
        self._Cargar()
        self.Ventana.protocol("WM_DELETE_WINDOW", self.Cerrar)

    def _Construir(self):
        Pal = self.Pal
        Caja = tk.Frame(self.Ventana, bg=Pal["fondo"])
        Caja.pack(fill=tk.BOTH, expand=True, padx=12, pady=10)
        tk.Label(Caja, text=f"Chats web — {self.Sitio}",
                 bg=Pal["fondo"], fg=Pal["texto"],
                 font=("DejaVu Sans", 14, "bold")).pack(anchor="w")
        self.Etiqueta = tk.Label(
            Caja, text="", bg=Pal["fondo"], fg=Pal["medio"],
            font=("DejaVu Sans", 9))
        self.Etiqueta.pack(anchor="w", pady=(2, 8))

        self.Arbol = ttk.Treeview(
            Caja, columns=("sitio", "url"), show="tree headings", height=10)
        self.Arbol.heading("#0", text="Nombre")
        self.Arbol.heading("sitio", text="Sitio")
        self.Arbol.heading("url", text="URL")
        self.Arbol.column("#0", width=180)
        self.Arbol.column("sitio", width=90)
        self.Arbol.column("url", width=380)
        self.Arbol.pack(fill=tk.BOTH, expand=True)
        self.Arbol.bind("<Double-1>", lambda E: self._Usar())

        Fila = tk.Frame(Caja, bg=Pal["fondo"])
        Fila.pack(fill=tk.X, pady=8)
        for Texto, Comando in (
                ("Nuevo chat…", self._Nuevo),
                ("Usar en esta IA", self._Usar),
                ("Eliminar", self._Eliminar),
                ("Cerrar", self.Cerrar)):
            tk.Button(Fila, text=Texto, command=Comando,
                      font=("DejaVu Sans", 9), fg=Pal["texto"],
                      bg=Pal["superficie"], relief="flat", bd=0,
                      padx=10, pady=4).pack(side=tk.LEFT, padx=3)

    def _Cargar(self):
        self.Arbol.delete(*self.Arbol.get_children())
        self._Chats = chats.Listar(self.Sitio)
        for Chat in self._Chats:
            self.Arbol.insert(
                "", "end", text=Chat.get("nombre", ""),
                values=(Chat.get("sitio", ""), Chat.get("url", "") or "(sin URL)"))
        Actual = (getattr(self.Proveedor, "ChatWeb", "") or "").strip()
        self.Etiqueta.config(
            text=(f"Chat activo: {Actual}" if Actual
                  else "Chat activo: ninguno (se creará al enviar)"))

    def _Seleccionado(self):
        Sel = self.Arbol.selection()
        if not Sel:
            return None
        return self._Chats[self.Arbol.index(Sel[0])]

    def _Nuevo(self):
        Nombre = simpledialog.askstring(
            "Chat nuevo", "Nombre único para este chat:", parent=self.Ventana)
        if not Nombre:
            return
        try:
            chats.Crear(Nombre, self.Sitio)
        except chats.ErrorChats as E:
            messagebox.showerror("Chats web", str(E), parent=self.Ventana)
            return
        try:
            GuardarConfig(self.IdIA, ChatWeb=chats.NombreValido(Nombre))
        except Exception as E:
            messagebox.showerror("Chats web", f"No se pudo guardar:\n{E}",
                                 parent=self.Ventana)
            return
        self.Proveedor = LeerConfig(self.IdIA)
        self._Cargar()
        if callable(self.AlCambiar):
            self.AlCambiar()

    def _Usar(self):
        Chat = self._Seleccionado()
        if not Chat:
            messagebox.showinfo("Chats web", "Elige un chat.", parent=self.Ventana)
            return
        try:
            GuardarConfig(self.IdIA, ChatWeb=Chat.get("nombre", ""))
        except Exception as E:
            messagebox.showerror("Chats web", f"No se pudo guardar:\n{E}",
                                 parent=self.Ventana)
            return
        self.Proveedor = LeerConfig(self.IdIA)
        self._Cargar()
        if callable(self.AlCambiar):
            self.AlCambiar()

    def _Eliminar(self):
        Chat = self._Seleccionado()
        if not Chat:
            return
        Nombre = Chat.get("nombre", "")
        if not messagebox.askyesno("Chats web", f"¿Eliminar «{Nombre}»?",
                                   parent=self.Ventana):
            return
        chats.Borrar(Nombre, self.Sitio)
        if (getattr(self.Proveedor, "ChatWeb", "") or "") == Nombre:
            try:
                GuardarConfig(self.IdIA, ChatWeb="")
            except Exception:
                pass
        self.Proveedor = LeerConfig(self.IdIA)
        self._Cargar()
        if callable(self.AlCambiar):
            self.AlCambiar()

    def Cerrar(self):
        try:
            self.Ventana.destroy()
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
