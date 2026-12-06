import logging
import re
import shutil
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox

from ..config import RutaManuales
from ..system import AbrirConSistema
from ..text import LeerTextoArchivo, NombreCortoManual
from .acciones import (ArrastreSeleccionCanvas, MenuContexto,
                       aceptar_archivos_en_ventana, instalar_texto)
from .dialogs import PedirTextoDialogo
from .kit import BotonCanvas, Enlace, Lienzo, tokens
from .kit.lienzo import linea, texto

Extensiones = (".txt", ".md", ".csv", ".json", ".html", ".htm", ".docx", ".xlsx",
               ".pptx", ".odt", ".epub", ".pdf", ".mm")


class VentanaManuales:
    def __init__(self, VentanaPadre, BaseDatos=None):
        self.VentanaPadre = VentanaPadre
        self.BaseDatos = BaseDatos
        self.VentanaManuales = None
        self.RutaManualesUsuario = RutaManuales
        self._SeleccionManuales = {}
        self._Todo = False
        try:
            self.RutaManualesUsuario.mkdir(parents=True, exist_ok=True)
        except OSError:
            logging.exception("No se pudo crear la carpeta de manuales")

    def _RutaRelativa(self, RutaPath):
        try:
            return RutaPath.relative_to(self.RutaManualesUsuario).as_posix()
        except ValueError:
            return RutaPath.name

    def _LeerMarca(self, Prefijo, RutaRel, RutaPath):
        if self.BaseDatos is not None:
            try:
                return self.BaseDatos.LeerAjuste(f"{Prefijo}:{RutaRel}") == "1"
            except Exception:
                logging.exception("No se pudo leer la marca %s", Prefijo)
        return RutaPath.with_name(f"{RutaPath.name}.{Prefijo}").exists()

    def _GuardarMarca(self, Prefijo, RutaRel, RutaPath, Activo):
        if self.BaseDatos is not None:
            try:
                self.BaseDatos.GuardarAjuste(
                    f"{Prefijo}:{RutaRel}", "1" if Activo else "0")
                return
            except Exception:
                logging.exception("No se pudo guardar la marca %s", Prefijo)
        Sidecar = RutaPath.with_name(f"{RutaPath.name}.{Prefijo}")
        try:
            if Activo:
                Sidecar.touch(exist_ok=True)
            elif Sidecar.exists():
                Sidecar.unlink()
        except OSError:
            logging.exception("No se pudo guardar la marca %s en %s", Prefijo, Sidecar)

    def _EsGenerado(self, RutaRel, RutaPath):
        return self._LeerMarca("manual_generado", RutaRel, RutaPath)

    def _AvisoVisto(self, RutaRel, RutaPath):
        return self._LeerMarca("aviso_manual_visto", RutaRel, RutaPath)

    def _AvisarInicio(self):
        Inicio = getattr(self.VentanaPadre, "Inicio", None)
        if Inicio is not None:
            try:
                Inicio.refrescar()
            except Exception:
                logging.exception("No se pudo refrescar Inicio tras cambiar manuales")

    def _ListarManuales(self):
        Archivos = {}
        Carpeta = self.RutaManualesUsuario
        if Carpeta.is_dir():
            for P in Carpeta.rglob("*"):
                if P.is_file() and P.suffix.lower() in Extensiones:
                    Archivos[P.relative_to(Carpeta).as_posix()] = P
        return sorted(Archivos.items(), key=lambda Par: Par[0].lower())

    def MostrarVentanaManuales(self):
        if self.VentanaManuales is not None and self.VentanaManuales.winfo_exists():
            self.VentanaManuales.lift()
            self._RefrescarLista()
            return
        self.VentanaManuales = tk.Toplevel(self.VentanaPadre)
        self.VentanaManuales.title("Manuales")
        self.VentanaManuales.geometry("700x640")
        self.VentanaManuales.minsize(700, 640)
        self.VentanaManuales.configure(bg=tokens.Paleta()["fondo"])
        try:
            if self.VentanaPadre.winfo_viewable():
                self.VentanaManuales.transient(self.VentanaPadre)
        except tk.TclError:
            pass
        self.Lienzo = Lienzo(self.VentanaManuales, width=700, height=640)
        self.Lienzo.pack(fill=tk.BOTH, expand=True)
        Pal = tokens.Paleta()
        texto(self.Lienzo, 28, 22, "Manuales", "tituloGrande", Pal["texto"])
        texto(self.Lienzo, 28, 60,
              "Venus busca por fragmentos en estos archivos cuando son relevantes.",
              "pequeno", Pal["medio"])
        AnchoCerrar = tokens.AnchoTexto(self.Lienzo, "Cerrar", "pequeno")
        Enlace(self.Lienzo, "Cerrar", 672 - AnchoCerrar, 28,
               self.VentanaManuales.destroy, Rol="pequeno", Color=Pal["medio"],
               ColorHover=Pal["oro"], ColorLinea=Pal["oro"], LineaSiempre=False)
        linea(self.Lienzo, 28, 88, 672, 88, Pal["borde"])

        self._ContadorId = texto(self.Lienzo, 28, 106, "", "dato", Pal["bajo"])
        self._TodoId = None
        Enlace(self.Lienzo, "Seleccionar todo", 540, 106, self._MarcarTodos,
               Rol="pequeno", Color=Pal["medio"], ColorHover=Pal["oro"],
               ColorLinea=Pal["oro"], LineaSiempre=False)

        self.Lista = tk.Canvas(self.VentanaManuales, bg=Pal["fondo"],
                               highlightthickness=0, bd=0)
        self.Lista.place(x=28, y=136, width=644, height=396)
        self.Lista.bind("<MouseWheel>", self._Rueda)
        self.Lista.bind("<Button-4>", self._Rueda)
        self.Lista.bind("<Button-5>", self._Rueda)

        BotonCanvas(self.Lienzo, "Agregar manual", 28, 552, 170, 40,
                    self.AgregarManual, Variante="primario")
        BotonCanvas(self.Lienzo, "Borrar seleccionados", 210, 552, 200, 40,
                    self.BorrarSeleccionados, Variante="secundario")
        texto(self.Lienzo, 28, 606, "Click derecho sobre un manual para renombrar o borrar.",
              "dato", Pal["bajo"])
        self.VentanaManuales.protocol("WM_DELETE_WINDOW", self.VentanaManuales.destroy)
        self._RefrescarLista()
        # Marcar varios manuales arrastrando el ratón por la lista.
        self._ArrastreLista = ArrastreSeleccionCanvas(
            self.Lista,
            Filas=lambda: [(Ruta, 8 + Indice * 44, 44)
                           for Indice, Ruta in enumerate(
                               getattr(self, "_FilasLista", []))],
            Valor=lambda Ruta: bool(
                self._SeleccionManuales.get(Ruta, False)),
            AlMarcar=lambda Ruta, Valor: self._SeleccionManuales.__setitem__(
                Ruta, Valor),
            AlRefrescar=self._RefrescarLista,
            AlClick=self._ClicFilaManual,
            CheckboxX=30,
            AlMenuDer=self._MenuRaton,
        )
        # Arrastrar archivos .txt/.docx a la ventana para agregarlos.
        aceptar_archivos_en_ventana(self.VentanaManuales, self._SoltarArchivos)

    @staticmethod
    def _Rueda(Evento):
        Widget = Evento.widget
        Arriba = getattr(Evento, "num", None) == 4 or getattr(Evento, "delta", 0) > 0
        Widget.yview_scroll(-3 if Arriba else 3, "units")
        return "break"

    def _RefrescarLista(self):
        if self.VentanaManuales is None or not self.VentanaManuales.winfo_exists():
            return
        Pal = tokens.Paleta()
        self.Lista.delete("all")
        Manuales = self._ListarManuales()
        self._FilasLista = [Ruta for _Etiqueta, Ruta in Manuales]
        self._SeleccionManuales = {
            Ruta: self._SeleccionManuales.get(Ruta, False)
            for _Etiqueta, Ruta in Manuales
        }
        self.Lienzo.itemconfigure(self._ContadorId,
                                  text=f"{len(Manuales)} manual(es) en el archivo")
        Y = 8
        for Indice, (Etiqueta, Ruta) in enumerate(Manuales):
            Generado = self._EsGenerado(Etiqueta, Ruta)
            Nombre = NombreCortoManual(Etiqueta) if Generado else Path(Etiqueta).stem
            Tag = f"fila:{Indice}"
            self.Lista.create_rectangle(6, Y + 6, 638, Y + 40,
                                        fill=Pal["fondo"], outline="",
                                        tags=(Tag,))
            self.Lista.create_rectangle(6, Y + 10, 22, Y + 26,
                                        fill=Pal["fondo"],
                                        outline=Pal["bordeFuerte"], width=1,
                                        tags=(f"chk:{Indice}",))
            if self._SeleccionManuales.get(Ruta):
                self.Lista.create_rectangle(9, Y + 13, 19, Y + 23,
                                            fill=Pal["oro"], outline="",
                                            tags=(f"chk:{Indice}",))
            self.Lista.create_text(36, Y + 18, anchor="w",
                                   text=("[IA] " if Generado else "") + Nombre,
                                   fill=Pal["oro"] if Generado else Pal["texto"],
                                   font=tokens.Fuente("cuerpoFuerte"),
                                   tags=(Tag,))
            self.Lista.create_text(620, Y + 18, anchor="e",
                                   text=self._Tamano(Ruta), fill=Pal["bajo"],
                                   font=tokens.Fuente("dato"), tags=(Tag,))
            self.Lista.create_line(6, Y + 40, 638, Y + 40, fill=Pal["borde"],
                                   tags=(Tag,))
            self.Lista.tag_bind(Tag, "<Enter>",
                                lambda E: self.Lista.configure(cursor="hand2"))
            self.Lista.tag_bind(Tag, "<Leave>",
                                lambda E: self.Lista.configure(cursor=""))
            Y += 44
        if not Manuales:
            self.Lista.create_text(320, 60, anchor="center",
                                   text="No hay manuales agregados todavía.",
                                   fill=Pal["bajo"], font=tokens.Fuente("cuerpo"))
        self.Lista.configure(scrollregion=(0, 0, 644, max(396, Y)))
        self._AvisarInicio()

    @staticmethod
    def _Tamano(Ruta):
        try:
            Bytes = Ruta.stat().st_size
        except OSError:
            return ""
        return f"{max(1, round(Bytes / 1024))} KB"

    def _Alternar(self, Ruta):
        self._SeleccionManuales[Ruta] = not self._SeleccionManuales.get(Ruta, False)
        self._RefrescarLista()
        return "break"

    def _MarcarTodos(self):
        self._Todo = not self._Todo
        for Ruta in self._SeleccionManuales:
            self._SeleccionManuales[Ruta] = self._Todo
        self._RefrescarLista()

    def _MenuRaton(self, Ruta, X, Y):
        MenuContexto(self.VentanaManuales, [
            ("Renombrar", lambda: self.RenombrarManual(Ruta)),
            ("Borrar", lambda: self.BorrarManual(Ruta)),
        ], X, Y)
        return "break"

    def RenombrarManual(self, RutaPath):
        if not RutaPath.exists():
            return
        RelOrigen = self._RutaRelativa(RutaPath)
        Marcas = {Prefijo: self._LeerMarca(Prefijo, RelOrigen, RutaPath)
                  for Prefijo in ("manual_generado", "aviso_manual_visto")}
        Nuevo = PedirTextoDialogo(
            self.VentanaManuales, "Renombrar manual",
            "Escribe el nuevo nombre del manual:", Inicial=RutaPath.stem,
            LargoMaximo=90)
        if Nuevo is None:
            return
        Nombre = re.sub(r'[\\/:*?"<>|]+', " ", Nuevo)
        Nombre = re.sub(r"\s+", " ", Nombre).strip(" .")
        if not Nombre:
            messagebox.showinfo("Renombrar manual", "El nombre no puede estar vacío.",
                                parent=self.VentanaManuales)
            return
        Destino = RutaPath.with_name(f"{Nombre}{RutaPath.suffix.lower()}")
        if Destino == RutaPath:
            return
        if Destino.exists():
            messagebox.showerror("Renombrar manual",
                                 f"Ya existe un manual llamado '{Destino.name}'.",
                                 parent=self.VentanaManuales)
            return
        try:
            RutaPath.rename(Destino)
        except OSError as E:
            logging.exception("No se pudo renombrar el manual %s", RutaPath)
            messagebox.showerror("Error", f"No se pudo renombrar el manual:\n{E}",
                                 parent=self.VentanaManuales)
            return
        self._GuardarMarca("manual_generado", RelOrigen, RutaPath, False)
        self._GuardarMarca("aviso_manual_visto", RelOrigen, RutaPath, False)
        RelDestino = self._RutaRelativa(Destino)
        for Prefijo, Activo in Marcas.items():
            if Activo:
                self._GuardarMarca(Prefijo, RelDestino, Destino, True)
        self._RefrescarLista()

    def BorrarSeleccionados(self):
        Rutas = [R for R, Activo in self._SeleccionManuales.items() if Activo]
        if not Rutas:
            messagebox.showinfo("Borrar manuales", "No has marcado ningún manual.",
                                parent=self.VentanaManuales)
            return
        Nombres = ", ".join(R.stem for R in Rutas[:5])
        if len(Rutas) > 5:
            Nombres += f" y {len(Rutas) - 5} más"
        if not messagebox.askyesno(
            "Borrar manuales",
            f"¿Borrar {len(Rutas)} manual(es)?\n\n{Nombres}\n\n"
            "Esta acción no se puede deshacer.", parent=self.VentanaManuales):
            return
        Errores = []
        for Ruta in Rutas:
            try:
                Ruta.unlink()
            except OSError as E:
                Errores.append(f"{Ruta.name}: {E}")
                continue
            Rel = self._RutaRelativa(Ruta)
            self._GuardarMarca("manual_generado", Rel, Ruta, False)
            self._GuardarMarca("aviso_manual_visto", Rel, Ruta, False)
        self._RefrescarLista()
        if Errores:
            messagebox.showerror("Error", "No se pudieron borrar:\n\n" + "\n".join(Errores),
                                 parent=self.VentanaManuales)

    def BorrarManual(self, RutaPath):
        if not messagebox.askyesno(
            "Borrar manual",
            f"¿Seguro que quieres borrar '{RutaPath.stem}'?\n"
            "Esta acción no se puede deshacer.", parent=self.VentanaManuales):
            return
        try:
            RutaPath.unlink()
        except OSError as E:
            logging.exception("No se pudo borrar el manual %s", RutaPath)
            messagebox.showerror("Error", f"No se pudo borrar el manual:\n{E}",
                                 parent=self.VentanaManuales)
            return
        Rel = self._RutaRelativa(RutaPath)
        self._GuardarMarca("manual_generado", Rel, RutaPath, False)
        self._GuardarMarca("aviso_manual_visto", Rel, RutaPath, False)
        self._RefrescarLista()

    def AgregarManual(self):
        Ruta = filedialog.askopenfilename(
            filetypes=[("Manuales", "*.pdf *.txt *.md *.csv *.json *.html *.htm *.docx *.xlsx *.pptx *.odt *.epub *.mm")],
            title="Selecciona el manual que quieres agregar",
            parent=self.VentanaManuales)
        if not Ruta:
            return
        Origen = Path(Ruta)
        Destino = self.RutaManualesUsuario / Origen.name
        if Destino.exists() and not messagebox.askyesno(
            "Agregar manual", f"Ya existe '{Origen.name}'.\n¿Quieres reemplazarlo?",
            parent=self.VentanaManuales):
            return
        try:
            self.RutaManualesUsuario.mkdir(parents=True, exist_ok=True)
            shutil.copy2(Origen, Destino)
        except OSError as E:
            logging.exception("No se pudo agregar el manual %s", Origen)
            messagebox.showerror("Error", f"No se pudo agregar el manual:\n{E}",
                                 parent=self.VentanaManuales)
            return
        self._RefrescarLista()

    def AbrirManual(self, RutaPath):
        RutaRel = self._RutaRelativa(RutaPath)
        if self._EsGenerado(RutaRel, RutaPath) and not self._AvisoVisto(RutaRel, RutaPath):
            self._GuardarMarca("aviso_manual_visto", RutaRel, RutaPath, True)
            messagebox.showinfo(
                "Aviso",
                "Venus es una IA y puede contener errores.\n\n"
                "Este manual fue generado por IA y no pasó por revisión humana.",
                parent=self.VentanaManuales)
        if RutaPath.suffix.lower() in (".docx", ".xlsx", ".pptx", ".odt", ".epub",
                                   ".pdf", ".html", ".htm"):
            try:
                AbrirConSistema(RutaPath)
            except Exception as E:
                logging.exception("No se pudo abrir %s", RutaPath)
                messagebox.showerror("Error", f"No se pudo abrir el manual:\n{E}",
                                     parent=self.VentanaManuales)
            return
        try:
            Contenido = LeerTextoArchivo(RutaPath)
        except Exception as E:
            logging.exception("No se pudo abrir el manual %s", RutaPath)
            messagebox.showerror("Error", f"No se pudo abrir el manual:\n{E}",
                                 parent=self.VentanaManuales)
            return
        V = tk.Toplevel(self.VentanaManuales)
        V.title(RutaPath.stem)
        V.geometry("820x700")
        V.configure(bg=tokens.Paleta()["fondo"])
        try:
            V.transient(self.VentanaManuales)
        except tk.TclError:
            pass
        C = Lienzo(V, width=820, height=700)
        C.pack(fill=tk.BOTH, expand=True)
        Pal = tokens.Paleta()
        texto(C, 28, 20, NombreCortoManual(RutaPath.name), "tituloGrande", Pal["texto"])
        AnchoCerrar = tokens.AnchoTexto(C, "Cerrar", "pequeno")
        Enlace(C, "Cerrar", 792 - AnchoCerrar, 28, V.destroy, Rol="pequeno",
               Color=Pal["medio"], ColorHover=Pal["oro"], ColorLinea=Pal["oro"],
               LineaSiempre=False)
        linea(C, 28, 64, 792, 64, Pal["borde"])
        T = tk.Text(C, wrap="word", font=tokens.Fuente("cuerpo"), bd=0,
                    highlightthickness=0, bg=Pal["fondo"], fg=Pal["texto"],
                    padx=8, pady=8)
        C.create_window(28, 78, window=T, anchor="nw", width=764, height=598)
        T.insert("1.0", Contenido)
        T.config(state="disabled")
        instalar_texto(T, Editable=False)

    def _ClicFilaManual(self, Ruta, EsCheck):
        if EsCheck:
            return self._Alternar(Ruta)
        self.AbrirManual(Ruta)
        return "break"

    def _SoltarArchivos(self, Rutas):
        """Agrega los archivos arrastrados desde el sistema."""
        Agregados = []
        Rechazados = []
        for Ruta in Rutas:
            Origen = Path(Ruta)
            if (not Origen.is_file()
                    or Origen.suffix.lower() not in Extensiones):
                Rechazados.append(Origen.name)
                continue
            Destino = self.RutaManualesUsuario / Origen.name
            if Destino.exists() and not messagebox.askyesno(
                    "Agregar manual",
                    f"Ya existe '{Origen.name}'.\n¿Quieres reemplazarlo?",
                    parent=self.VentanaManuales):
                continue
            try:
                self.RutaManualesUsuario.mkdir(parents=True, exist_ok=True)
                shutil.copy2(Origen, Destino)
                Agregados.append(Origen.name)
            except OSError as E:
                logging.exception("No se pudo agregar %s", Origen)
                messagebox.showerror(
                    "Manuales", f"No se pudo agregar '{Origen.name}':\n{E}",
                    parent=self.VentanaManuales)
        self._RefrescarLista()
        if Agregados:
            messagebox.showinfo(
                "Manuales",
                "Se agregó:\n" + "\n".join(Agregados[:8]) +
                ("\n…" if len(Agregados) > 8 else "") +
                "\n\nVenus buscará en sus fragmentos cuando sea relevante.",
                parent=self.VentanaManuales)
        elif Rechazados:
            messagebox.showinfo(
                "Manuales", "Formato no compatible. Se aceptan PDF, TXT, MD, CSV, JSON, HTML, DOCX, XLSX, PPTX, ODT, EPUB y MM.",
                parent=self.VentanaManuales)