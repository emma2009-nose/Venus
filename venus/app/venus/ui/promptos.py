"""Editor de prompts e instrucciones.

Diseño aprobado: las instrucciones del usuario al frente y, plegada tras un
botón, la carpeta real de prompts (ia/prompts) para editar los archivos.
Sin ventanas nuevas: todo vive en esta.
"""
from __future__ import annotations

import logging
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, simpledialog, ttk

from ia.codigo import limites
from ia.codigo.promptos import catalogo, compositor
from ia.codigo.proveedores import (
    GuardarCuaderno, Ids, LeerCuaderno, Roles)
from .. import instrucciones
from .. import config
from ..system import AbrirConSistema
from .kit import tokens


class VentanaPromptos:
    def __init__(self, VentanaPadre, IdInicial=1, Modo=None,
                 AlUsarInstruccion=None):
        self.Padre = VentanaPadre
        self.IdActual = IdInicial if IdInicial in Ids else Ids[0]
        self.Modo = (Modo or "normal").lower()
        self.AlUsarInstruccion = AlUsarInstruccion
        self._RutaPrompt = None
        self.Pal = tokens.Paleta()

        self.Ventana = tk.Toplevel(VentanaPadre)
        self.Ventana.title("Prompts, overrides e instrucciones")
        self.Ventana.configure(bg=self.Pal["fondo"])
        self.Ventana.geometry("980x780")
        try:
            self.Ventana.transient(VentanaPadre)
            self.Ventana.grab_set()
        except tk.TclError:
            pass
        self._Construir()
        self._CargarInstrucciones()
        self._CargarCuaderno()
        self._ActualizarPreview()
        self.Ventana.protocol("WM_DELETE_WINDOW", self.Cerrar)

    # ------------------------------------------------------------------
    def _Construir(self):
        Pal = self.Pal
        Caja = tk.Frame(self.Ventana, bg=Pal["fondo"])
        Caja.pack(fill=tk.BOTH, expand=True, padx=14, pady=10)

        tk.Label(Caja, text="Prompts e instrucciones — oficiales y overrides — " + Roles[self.IdActual]["nombre"],
                 bg=Pal["fondo"], fg=Pal["texto"],
                 font=("DejaVu Sans", 15, "bold")).pack(anchor="w")

        # Fila superior: botón de prompts + abrir carpeta
        Fila = tk.Frame(Caja, bg=Pal["fondo"])
        Fila.pack(fill=tk.X, pady=(8, 4))
        self.BotonPrompts = tk.Button(
            Fila, text="Prompts de la IA ▸", command=self._AlternarPrompts,
            font=("DejaVu Sans", 10), fg=Pal["oro"], bg=Pal["superficie"],
            activebackground=Pal["superficie"], activeforeground=Pal["oro"],
            relief="flat", bd=0, padx=12, pady=4)
        self.BotonPrompts.pack(side=tk.LEFT)
        tk.Button(
            Fila, text="Abrir carpeta", command=self._AbrirCarpeta,
            font=("DejaVu Sans", 10), fg=Pal["medio"], bg=Pal["fondo"],
            relief="flat", bd=0).pack(side=tk.LEFT, padx=10)
        self.EtiquetaModo = tk.Label(
            Fila, text=f"modo: {self.Modo}", bg=Pal["fondo"], fg=Pal["medio"],
            font=("DejaVu Sans", 9))
        self.EtiquetaModo.pack(side=tk.RIGHT)

        # Árbol de prompts (plegado por defecto)
        self.MarcoArbol = tk.Frame(Caja, bg=Pal["fondo"])
        self.Arbol = ttk.Treeview(self.MarcoArbol, height=10,
                                  show="tree", selectmode="browse")
        self.Arbol.pack(fill=tk.BOTH, expand=True)
        self.Arbol.bind("<Double-1>", self._AbrirDelArbol)
        self._PoblarArbol()

        # Instrucciones
        tk.Label(Caja, text="Mis instrucciones (contexto, no órdenes; se guardan y se reutilizan)",
                 bg=Pal["fondo"], fg=Pal["medio"],
                 font=("DejaVu Sans", 10)).pack(anchor="w", pady=(10, 2))
        FilaIns = tk.Frame(Caja, bg=Pal["fondo"])
        FilaIns.pack(fill=tk.X)
        self.ListaIns = tk.Listbox(
            FilaIns, height=6, bg=Pal["superficie"], fg=Pal["texto"],
            selectbackground=Pal["oro"], selectforeground=Pal["fondo"],
            relief="flat", font=("DejaVu Sans", 10))
        self.ListaIns.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.ListaIns.bind("<<ListboxSelect>>", self._ElegirInstruccion)
        Botones = tk.Frame(FilaIns, bg=Pal["fondo"])
        Botones.pack(side=tk.LEFT, padx=8, fill=tk.Y)
        for Texto, Comando in (
                ("Usar en este chat", self._UsarInstruccion),
                ("Guardar como…", self._GuardarComo),
                ("Eliminar", self._Eliminar),
                ("Nueva", self._NuevaInstruccion)):
            tk.Button(Botones, text=Texto, command=Comando,
                      font=("DejaVu Sans", 9), fg=Pal["texto"],
                      bg=Pal["superficie"], relief="flat", bd=0,
                      anchor="w", padx=8).pack(fill=tk.X, pady=2)

        # Editor
        tk.Label(Caja, text="Editor", bg=Pal["fondo"], fg=Pal["medio"],
                 font=("DejaVu Sans", 10)).pack(anchor="w", pady=(10, 2))
        self.Editor = tk.Text(Caja, height=10, wrap="word", undo=True,
                              bg=Pal["superficie"], fg=Pal["texto"],
                              insertbackground=Pal["texto"],
                              relief="flat", font=("DejaVu Sans Mono", 9))
        self.Editor.pack(fill=tk.BOTH, expand=True)
        FilaGuardar = tk.Frame(Caja, bg=Pal["fondo"])
        FilaGuardar.pack(fill=tk.X, pady=4)
        tk.Button(FilaGuardar, text="Guardar", command=self._Guardar,
                  font=("DejaVu Sans", 10, "bold"), fg=Pal["fondo"],
                  bg=Pal["oro"], relief="flat", bd=0,
                  padx=14, pady=3).pack(side=tk.LEFT)
        tk.Button(FilaGuardar, text="Guardar como override",
                  command=self._GuardarComoOverride,
                  font=("DejaVu Sans", 9), fg=Pal["texto"],
                  bg=Pal["superficie"], relief="flat", bd=0,
                  padx=8, pady=3).pack(side=tk.LEFT, padx=(8, 0))
        tk.Button(FilaGuardar, text="Volver a oficial",
                  command=self._VolverAOficial,
                  font=("DejaVu Sans", 9), fg=Pal["texto"],
                  bg=Pal["superficie"], relief="flat", bd=0,
                  padx=8, pady=3).pack(side=tk.LEFT, padx=4)
        self.EtiquetaEditor = tk.Label(
            FilaGuardar, text="", bg=Pal["fondo"], fg=Pal["medio"],
            font=("DejaVu Sans", 9))
        self.EtiquetaEditor.pack(side=tk.LEFT, padx=10)

        # Cuaderno
        tk.Label(Caja, text="Cuaderno de esta IA (memoria)",
                 bg=Pal["fondo"], fg=Pal["medio"],
                 font=("DejaVu Sans", 10)).pack(anchor="w", pady=(8, 2))
        self.Cuaderno = tk.Text(Caja, height=5, wrap="word",
                                bg=Pal["superficie"], fg=Pal["texto"],
                                relief="flat", font=("DejaVu Sans Mono", 9))
        self.Cuaderno.pack(fill=tk.BOTH, expand=True)
        tk.Button(Caja, text="Guardar cuaderno", command=self._GuardarCuaderno,
                  font=("DejaVu Sans", 9), fg=Pal["texto"],
                  bg=Pal["superficie"], relief="flat", bd=0,
                  padx=10).pack(anchor="w", pady=3)

        # Vista previa
        tk.Label(Caja, text="Vista previa del sistema compuesto",
                 bg=Pal["fondo"], fg=Pal["oro"],
                 font=("DejaVu Sans", 10, "bold")).pack(anchor="w", pady=(8, 2))
        self.Preview = tk.Text(Caja, height=6, wrap="word", state="disabled",
                               bg=Pal["superficie"], fg=Pal["medio"],
                               relief="flat", font=("DejaVu Sans Mono", 8))
        self.Preview.pack(fill=tk.BOTH, expand=True)

    # ------------------------------------------------------------------
    def _PoblarArbol(self):
        Raiz = catalogo.RUTA
        Nodos = {}
        def Agregar(Directorio, Padre=""):
            try:
                Hijos = sorted(Directorio.iterdir(),
                               key=lambda R: (R.is_file(), R.name.lower()))
            except OSError:
                return
            for Ruta in Hijos:
                if Ruta.name.startswith("."):
                    continue
                if Ruta.is_dir():
                    Ident = self.Arbol.insert(Padre, "end", text="▸ " + Ruta.name)
                    Nodos[Ident] = None
                    Agregar(Ruta, Ident)
                elif Ruta.suffix == ".txt":
                    Ident = self.Arbol.insert(Padre, "end", text=Ruta.name)
                    Nodos[Ident] = Ruta
        Agregar(Raiz)
        Overrides = catalogo.RutaOverrides()
        try:
            ArchivosOverrides = sorted(Overrides.rglob("*.txt")) if Overrides else []
        except OSError:
            ArchivosOverrides = []
        if ArchivosOverrides:
            IdentRaiz = self.Arbol.insert(
                "", "end", text="▸ Overrides activos (" + str(len(ArchivosOverrides)) + ")")
            Nodos[IdentRaiz] = None
            for RutaHijo in ArchivosOverrides:
                Rel = RutaHijo.relative_to(Overrides).as_posix()
                Ident = self.Arbol.insert(IdentRaiz, "end", text=Rel)
                Nodos[Ident] = RutaHijo
        self._NodosArbol = Nodos

    def _AlternarPrompts(self):
        if self.MarcoArbol.winfo_ismapped():
            self.MarcoArbol.pack_forget()
            self.BotonPrompts.config(text="Prompts de la IA ▸")
        else:
            self.MarcoArbol.pack(fill=tk.BOTH, expand=True, pady=(4, 4))
            self.BotonPrompts.config(text="⌃ Prompts de la IA")

    def _AbrirDelArbol(self, _Evento=None):
        Seleccion = self.Arbol.selection()
        if not Seleccion:
            return
        Ruta = self._NodosArbol.get(Seleccion[0])
        if Ruta is None:
            return
        try:
            Texto = Ruta.read_text(encoding="utf-8")
        except OSError as E:
            messagebox.showerror("Prompts", f"No se pudo leer:\n{E}", parent=self.Ventana)
            return
        self._RutaPrompt = Ruta
        self.Editor.delete("1.0", tk.END)
        self.Editor.insert("1.0", Texto)
        try:
            Rel = Ruta.relative_to(catalogo.RutaOverrides()).as_posix()
            self.EtiquetaEditor.config(text=f"Editando override: {Rel}")
        except ValueError:
            try:
                Rel = Ruta.relative_to(catalogo.RUTA).as_posix()
                Activo = (catalogo.RutaOverrides() / Rel).is_file()
                Sufijo = " (tiene override activo)" if Activo else ""
                self.EtiquetaEditor.config(
                    text=f"Editando prompt oficial: {Rel}{Sufijo}")
            except ValueError:
                self.EtiquetaEditor.config(text=f"Editando: {Ruta.name}")

    def _RutaOficialSeleccionada(self):
        Ruta = self._RutaPrompt
        if Ruta is None:
            messagebox.showinfo("Overrides", "Elige un prompt oficial primero.",
                                parent=self.Ventana)
            return None
        try:
            Rel = Ruta.relative_to(catalogo.RUTA)
        except ValueError:
            messagebox.showinfo("Overrides",
                                "El archivo seleccionado ya es un override.",
                                parent=self.Ventana)
            return None
        return Rel

    def _GuardarComoOverride(self):
        Rel = self._RutaOficialSeleccionada()
        if Rel is None:
            return
        Texto = self._TextoEditor()
        if not Texto:
            messagebox.showinfo("Overrides", "El editor está vacío.",
                                parent=self.Ventana)
            return
        try:
            Ruta = catalogo.RutaOverrides() / Rel
            Ruta.parent.mkdir(parents=True, exist_ok=True)
            Ruta.write_text(Texto + "\n", encoding="utf-8")
        except OSError as E:
            messagebox.showerror("Overrides", f"No se pudo guardar:\n{E}",
                                 parent=self.Ventana)
            return
        self._PoblarArbol()
        self._AbrirDelArbol()
        self._ActualizarPreview()
        self.EtiquetaEditor.config(text="Override guardado. Se usa en lugar del oficial.")

    def _VolverAOficial(self):
        Ruta = self._RutaPrompt
        if Ruta is None:
            messagebox.showinfo("Overrides", "Elige un prompt primero.",
                                parent=self.Ventana)
            return
        Candidata = None
        try:
            Rel = Ruta.relative_to(catalogo.RutaOverrides())
            Candidata = Ruta
        except ValueError:
            try:
                Rel = Ruta.relative_to(catalogo.RUTA)
                Candidata = catalogo.RutaOverrides() / Rel
            except ValueError:
                pass
        if Candidata is None:
            messagebox.showinfo("Overrides", "No hay un override asociado.",
                                parent=self.Ventana)
            return
        if not Candidata.is_file():
            messagebox.showinfo("Overrides", "Este prompt no tiene override.",
                                parent=self.Ventana)
            return
        if not messagebox.askyesno(
                "Overrides", "¿Eliminar el override y volver al prompt oficial?",
                parent=self.Ventana):
            return
        try:
            Candidata.unlink()
        except OSError as E:
            messagebox.showerror("Overrides", f"No se pudo borrar:\n{E}",
                                 parent=self.Ventana)
            return
        self._PoblarArbol()
        self._RutaPrompt = None
        self.Editor.delete("1.0", tk.END)
        self.EtiquetaEditor.config(text="Override eliminado. Vuelve a elegir el prompt.")
        self._ActualizarPreview()

    def _AbrirCarpeta(self):
        AbrirConSistema(str(catalogo.RUTA))

    # ------------------------------------------------------------------
    def _CargarInstrucciones(self):
        self.ListaIns.delete(0, tk.END)
        self._NombresIns = instrucciones.Listar()
        for Nombre in self._NombresIns:
            self.ListaIns.insert(tk.END, Nombre)

    def _ElegirInstruccion(self, _Evento=None):
        if not self.ListaIns.curselection():
            return
        Nombre = self._NombresIns[self.ListaIns.curselection()[0]]
        Texto = instrucciones.Leer(Nombre)
        self._RutaPrompt = None
        self.Editor.delete("1.0", tk.END)
        self.Editor.insert("1.0", Texto)
        self.EtiquetaEditor.config(text=f"Instrucción: {Nombre}")
        instrucciones.MarcarUso(Nombre)

    def _TextoEditor(self):
        return self.Editor.get("1.0", "end-1c").strip()

    def _UsarInstruccion(self):
        Texto = self._TextoEditor()
        if not Texto:
            messagebox.showinfo("Instrucciones", "El editor está vacío.", parent=self.Ventana)
            return
        if callable(self.AlUsarInstruccion):
            self.AlUsarInstruccion(Texto)
            messagebox.showinfo("Instrucciones",
                                "Instrucción aplicada a este chat.", parent=self.Ventana)
        else:
            messagebox.showinfo(
                "Instrucciones",
                "Esta ventana no está ligada a un chat: guárdala como plantilla "
                "y úsala desde el chat.", parent=self.Ventana)

    def _GuardarComo(self):
        Texto = self._TextoEditor()
        if not Texto:
            return
        Nombre = simpledialog.askstring(
            "Guardar instrucción", "Nombre para reutilizarla:",
            initialvalue=instrucciones.CrearDesdeTexto(Texto), parent=self.Ventana)
        if not Nombre:
            return
        Nombre = instrucciones.LimpiarNombre(Nombre)
        if not Nombre:
            return
        instrucciones.Guardar(Nombre, Texto)
        self._CargarInstrucciones()

    def _NuevaInstruccion(self):
        self._RutaPrompt = None
        self.Editor.delete("1.0", tk.END)
        self.EtiquetaEditor.config(text="Instrucción nueva")

    def _Eliminar(self):
        if not self.ListaIns.curselection():
            return
        Nombre = self._NombresIns[self.ListaIns.curselection()[0]]
        if not messagebox.askyesno("Eliminar", f"¿Eliminar «{Nombre}»?",
                                   parent=self.Ventana):
            return
        instrucciones.Eliminar(Nombre)
        self._CargarInstrucciones()

    def _Guardar(self):
        Texto = self._TextoEditor()
        if self._RutaPrompt is not None:
            try:
                self._RutaPrompt.write_text(Texto + "\n", encoding="utf-8")
                self.EtiquetaEditor.config(text="Guardado. Se recarga solo.")
                self._ActualizarPreview()
            except OSError as E:
                messagebox.showerror("Prompts", f"No se pudo guardar:\n{E}",
                                     parent=self.Ventana)
            return
        # Sin archivo seleccionado: guardar como instrucción con el nombre actual.
        if self.ListaIns.curselection():
            Nombre = self._NombresIns[self.ListaIns.curselection()[0]]
            instrucciones.Guardar(Nombre, Texto)
            self.EtiquetaEditor.config(text=f"Instrucción «{Nombre}» guardada.")
            self._ActualizarPreview()
        else:
            self._GuardarComo()

    # ------------------------------------------------------------------
    def _CargarCuaderno(self):
        self.Cuaderno.delete("1.0", tk.END)
        self.Cuaderno.insert("1.0", LeerCuaderno(self.IdActual))

    def _GuardarCuaderno(self):
        GuardarCuaderno(self.IdActual, self.Cuaderno.get("1.0", "end-1c"))

    def _ActualizarPreview(self):
        try:
            Rol = Roles[self.IdActual]["clave"]
            Nivel = "apiGratis"
            try:
                from ia.codigo.proveedores import LeerConfig
                Nivel = limites.nivelDeProveedor(LeerConfig(self.IdActual))
            except Exception:
                pass
            Variante = limites.varianteDe(Nivel)
            Capas = compositor.Capas(
                Rol, self.Modo, Variante=Variante,
                Instrucciones=self._TextoEditor() if self._RutaPrompt is None else "",
                Herramientas=("buscarInfo",) if Rol == "P" else ())
            Lineas = [f"{C['prioridad']:>3}  {C['id']:<22} "
                      f"{limites.contarTokens(C['texto']):>5} tok"
                      for C in Capas]
            Lineas.append(f"Total {compositor.Tokens(Capas)} / "
                          f"{limites.presupuestoDe(Nivel)} tok")
            self.Preview.config(state="normal")
            self.Preview.delete("1.0", tk.END)
            self.Preview.insert("1.0", "\n".join(Lineas))
            self.Preview.config(state="disabled")
        except Exception:
            logging.exception("No se pudo componer la vista previa")

    def Cerrar(self):
        try:
            self.Ventana.destroy()
        except tk.TclError:
            pass
