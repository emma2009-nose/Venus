import json
import logging
import re
import threading
import tkinter as tk
from pathlib import Path
from tkinter import messagebox

from ia.codigo.ai import ErrorIA, NodoIA
from ia.codigo.proveedores import CargarTodas
from ia.codigo.promptos import catalogo, kernel
from ..config import DirDatos, FuenteLectura, TamanoFuente
from .acciones import MenuContexto, instalar_texto
from .dialogs import PedirTextoDialogo
from .kit import BotonCanvas, Enlace, Lienzo, tokens
from .kit.lienzo import linea, rect_redondeado, texto

PROMPT_POR_DEFECTO = catalogo.LeerOficial("subsistemas/cuadernos_revisor")

#: Compatibilidad con quien importe el contrato de fábrica.
PROMPT = PROMPT_POR_DEFECTO


def RutaPromptRevision():
    """Override declarado de la revisión de Cuadernos."""
    return catalogo.RutaOverride("subsistemas/cuadernos_revisor")


def RutaPromptRevisionLegado():
    return Path(DirDatos) / "cuadernos_revisor.txt"


def _MigrarRevisorLegado():
    """Copia una sola vez el archivo antiguo al override nuevo."""
    Legado = RutaPromptRevisionLegado()
    Nuevo = RutaPromptRevision()
    if not Legado.is_file() or Nuevo.is_file():
        return
    try:
        Texto = Legado.read_text(encoding="utf-8").strip()
        if Texto:
            Nuevo.parent.mkdir(parents=True, exist_ok=True)
            Nuevo.write_text(Texto + "\n", encoding="utf-8")
        Legado.rename(Legado.with_name(Legado.name + ".migrado"))
    except OSError:
        logging.exception("No se pudo migrar el revisor de Cuadernos")


def PromptRevision(Ruta=None):
    """Reglas activas: override declarado o prompt oficial de la ruta."""
    if Ruta is not None:
        try:
            Texto = Path(Ruta).read_text(encoding="utf-8").strip()
        except OSError:
            return PROMPT_POR_DEFECTO
        return Texto or PROMPT_POR_DEFECTO
    _MigrarRevisorLegado()
    return kernel.Compilar("cuadernos.revision").Texto


def GuardarPromptRevision(Texto, Ruta=None):
    """Guarda las reglas. Con texto vacío se vuelve al prompt oficial."""
    if Ruta is not None:
        Ruta = Path(Ruta)
        try:
            if not (Texto or "").strip():
                Ruta.unlink(missing_ok=True)
                return True
            Ruta.parent.mkdir(parents=True, exist_ok=True)
            Ruta.write_text(Texto.strip() + "\n", encoding="utf-8")
            return True
        except OSError:
            return False
    if not (Texto or "").strip():
        catalogo.BorrarOverride("subsistemas/cuadernos_revisor")
        return True
    try:
        catalogo.GuardarOverride("subsistemas/cuadernos_revisor", Texto)
        return True
    except OSError:
        return False


class VentanaNotasProfesor:
    def __init__(self, VentanaPadre):
        self.Ventana = tk.Toplevel(VentanaPadre)
        self.Ventana.title("Cuadernos")
        self.Ventana.configure(bg=tokens.Paleta()["fondo"])
        self.Ventana.geometry("900x740")
        self.Ventana.minsize(900, 740)
        try:
            if VentanaPadre.winfo_viewable():
                self.Ventana.transient(VentanaPadre)
        except tk.TclError:
            pass
        self.Ruta = Path(DirDatos) / "bibliotecas.json"
        self.Preferencia = self._LeerPreferencia()
        self._Migrado = False
        self.Bibliotecas = self._CargarBibliotecas()
        Preferida = self.Preferencia.get("biblioteca")
        self.Biblioteca = (
            Preferida if any(B["nombre"] == Preferida for B in self.Bibliotecas)
            else (self.Bibliotecas[0]["nombre"] if self.Bibliotecas else ""))
        Cuadernos = self._Cuadernos(self.Biblioteca) if self.Biblioteca else []
        Preferido = self.Preferencia.get("cuaderno")
        self.Cuaderno = (Preferido if Preferido in Cuadernos
                         else (Cuadernos[0] if Cuadernos else None))
        self._Ocupado = False
        self._AutosaveId = None
        self._Resultados = None
        self.Lienzo = Lienzo(self.Ventana, width=900, height=740)
        self.Lienzo.pack(fill=tk.BOTH, expand=True)
        self._Construir()
        self.Ventana.protocol("WM_DELETE_WINDOW", self.Cerrar)
        # Al cambiar de tema se cierran las ventanas: guardar antes.
        self.Ventana.cerrarGuardando = self.Cerrar
        self._Centrar()

    def _Construir(self):
        C = self.Lienzo
        Pal = tokens.Paleta()
        texto(C, 28, 24, "Cuadernos", "tituloGrande", Pal["texto"])
        texto(C, 28, 60, "Bibliotecas y cuadernos; Venus revisa lo que escribes.",
              "pequeno", Pal["medio"])
        Enlace(C, "Cerrar", 840, 30, self.Cerrar, Rol="pequeno",
               Color=Pal["medio"], ColorHover=Pal["oro"],
               ColorLinea=Pal["oro"], LineaSiempre=False)
        linea(C, 28, 92, 872, 92, Pal["borde"])
        texto(C, 28, 108, "Biblioteca", "dato", Pal["bajo"])
        texto(C, 318, 108, "Cuaderno", "dato", Pal["bajo"])
        self._DibujarSelectores()
        BotonCanvas(C, "+ Biblioteca", 620, 120, 130, 32,
                    self._NuevaBiblioteca, Variante="secundario")
        BotonCanvas(C, "+ Cuaderno", 760, 120, 110, 32,
                    self._NuevoCuaderno, Variante="secundario")
        rect_redondeado(C, 28, 168, 872, 600, 9,
                        Pal["superficie"], Pal["borde"], 1)
        self.Texto = tk.Text(
            C, wrap="word", undo=True, bd=0, highlightthickness=0,
            bg=Pal["superficie"], fg=Pal["texto"],
            insertbackground=Pal["oro"], font=(FuenteLectura, TamanoFuente - 3),
            padx=12, pady=10,
        )
        self.Texto.tag_configure("error", background="#F3C6C6", foreground="#5A1010")
        C.create_window(30, 170, window=self.Texto, anchor="nw", width=840, height=428)
        self.Texto.insert("1.0", self._TextoCuaderno())
        self.Texto.edit_modified(False)
        instalar_texto(self.Texto, Editable=True)
        self.Texto.bind("<<Modified>>", self._TextoModificado)
        self._HabilitarEditor(self.Cuaderno is not None)
        BotonCanvas(C, "Revisar con Venus", 28, 620, 190, 40,
                    self.Revisar, Variante="primario")
        BotonCanvas(C, "Guardar", 230, 620, 110, 40,
                    self.Guardar, Variante="secundario")
        BotonCanvas(C, "Reglas", 350, 620, 110, 40,
                    self._EditarReglas, Variante="secundario")
        self.Estado = tk.Label(
            C, text="", fg=Pal["bajo"], bg=Pal["fondo"],
            font=(FuenteLectura, max(8, TamanoFuente - 5)),
        )
        self.Estado.place(x=480, y=630)

    def _DibujarSelectores(self):
        C = self.Lienzo
        Pal = tokens.Paleta()
        C.delete("sel")
        for X, Etiqueta, Actual, Tag, Comando in (
                (28, "biblioteca", self.Biblioteca or "Sin biblioteca",
                 "sel:bib", self._AbrirMenuBiblioteca),
                (318, "cuaderno", self.Cuaderno or "Sin cuaderno",
                 "sel:cuad", self._AbrirMenuCuaderno)):
            rect_redondeado(C, X, 124, X + 270, 158, 8,
                            Pal["superficie"], Pal["borde"], 1,
                            ("sel", Tag))
            # pequeño dibujo distinto según el tema
            C.create_line(X + 15, 136, X + 15, 147,
                          fill=Pal["oro"], width=1, tags=("sel", Tag))
            C.create_line(X + 19, 136, X + 19, 147,
                          fill=Pal["oro"], width=1, tags=("sel", Tag))
            C.create_line(X + 15, 136, X + 19, 136,
                          fill=Pal["oro"], width=1, tags=("sel", Tag))
            Mostrado = Actual if len(Actual) <= 24 else Actual[:23] + "…"
            C.create_text(X + 32, 141, anchor="w", text=Mostrado,
                          fill=Pal["texto"], font=tokens.Fuente("datoFuerte"),
                          tags=("sel", Tag))
            C.create_text(X + 226, 141, anchor="e", text="⌄",
                          fill=Pal["medio"], font=tokens.Fuente("dato"),
                          tags=("sel", Tag))
            C.tag_bind(Tag, "<ButtonRelease-1>", lambda E, Co=Comando: Co(E))
            C.tag_bind(Tag, "<Enter>", lambda E: C.configure(cursor="hand2"))
            C.tag_bind(Tag, "<Leave>", lambda E: C.configure(cursor=""))
        self._HabilitarEditor(self.Cuaderno is not None)

    def _HabilitarEditor(self, Activo):
        if not hasattr(self, "Texto"):
            return
        try:
            self.Texto.configure(state=("normal" if Activo else "disabled"))
        except tk.TclError:
            return
        try:
            self.Lienzo.delete("vacio")
        except tk.TclError:
            pass
        if not Activo:
            self.Lienzo.create_text(
                409, 380, text="Selecciona o crea un cuaderno para escribir.",
                fill=tokens.Paleta()["bajo"], font=tokens.Fuente("pequeno"),
                tags=("vacio",))

    def _AbrirMenuBiblioteca(self, _Evento=None):
        Items = [(Biblioteca["nombre"],
                  lambda N=Biblioteca["nombre"]: self._CambiarBiblioteca(N))
                 for Biblioteca in self.Bibliotecas]
        if not Items:
            Items = [("Sin bibliotecas", None)]
        MenuContexto(self.Ventana, Items,
                     self.Ventana.winfo_rootx() + 45,
                     self.Ventana.winfo_rooty() + 158)

    def _AbrirMenuCuaderno(self, _Evento=None):
        Cuadernos = self._Cuadernos(self.Biblioteca)
        Items = [(Cuaderno,
                  lambda N=Cuaderno: self._CambiarCuaderno(N))
                 for Cuaderno in Cuadernos]
        if not Items:
            Items = [("Sin cuadernos", None)]
        MenuContexto(self.Ventana, Items,
                     self.Ventana.winfo_rootx() + 335,
                     self.Ventana.winfo_rooty() + 158)

    def _SiguienteBiblioteca(self):
        Nombres = [B["nombre"] for B in self.Bibliotecas]
        if not Nombres:
            return
        self._CambiarBiblioteca(
            Nombres[(Nombres.index(self.Biblioteca) + 1) % len(Nombres)])

    def _SiguienteCuaderno(self):
        Nombres = self._Cuadernos(self.Biblioteca)
        if not Nombres:
            return
        Actual = self.Cuaderno if self.Cuaderno in Nombres else Nombres[0]
        self._CambiarCuaderno(Actual) if self.Cuaderno is None else self._CambiarCuaderno(
            Nombres[(Nombres.index(Actual) + 1) % len(Nombres)])

    def _Cuadernos(self, Biblioteca):
        for B in self.Bibliotecas:
            if B["nombre"] == Biblioteca:
                return [Q["nombre"] for Q in B["cuadernos"]]
        return []

    def _TextoCuaderno(self):
        for B in self.Bibliotecas:
            if B["nombre"] == self.Biblioteca:
                for Q in B["cuadernos"]:
                    if Q["nombre"] == self.Cuaderno:
                        return Q.get("texto", "")
        return ""

    def _LeerPreferencia(self):
        try:
            Datos = json.loads(self.Ruta.read_text(encoding="utf-8"))
            Ultima = Datos.get("ultima") if isinstance(Datos, dict) else None
            return Ultima if isinstance(Ultima, dict) else {}
        except (OSError, ValueError):
            return {}

    def _CargarBibliotecas(self):
        try:
            Datos = json.loads(self.Ruta.read_text(encoding="utf-8"))
            if isinstance(Datos, dict) and isinstance(Datos.get("bibliotecas"), list):
                Bibliotecas = [B for B in Datos["bibliotecas"]
                               if isinstance(B, dict) and B.get("nombre")]
                if Bibliotecas:
                    for B in Bibliotecas:
                        if not isinstance(B.get("cuadernos"), list):
                            B["cuadernos"] = []
                    if not Datos.get("sin_default"):
                        # Quitar una sola vez el antiguo valor por defecto vacío.
                        Bibliotecas = [
                            B for B in Bibliotecas
                            if not (B["nombre"] == "Profesor"
                                    and len(B["cuadernos"]) == 1
                                    and B["cuadernos"][0].get("nombre") == "General"
                                    and not str(B["cuadernos"][0].get("texto", "")).strip())
                        ]
                        self._Migrado = True
                    return Bibliotecas
        except (OSError, ValueError):
            pass
        return []

    def _GuardarBibliotecas(self):
        self._GuardarActual()
        try:
            self.Ruta.parent.mkdir(parents=True, exist_ok=True)
            self.Ruta.write_text(json.dumps(
                {"bibliotecas": self.Bibliotecas,
                 "sin_default": True,
                 "ultima": {"biblioteca": self.Biblioteca,
                            "cuaderno": self.Cuaderno}},
                ensure_ascii=False, indent=2), encoding="utf-8")
        except OSError:
            pass

    def _GuardarActual(self):
        if not hasattr(self, "Texto"):
            return
        if not self.Cuaderno:
            return
        for B in self.Bibliotecas:
            if B["nombre"] == self.Biblioteca:
                for Q in B["cuadernos"]:
                    if Q["nombre"] == self.Cuaderno:
                        Q["texto"] = self.Texto.get("1.0", "end-1c")
                        return

    def _CambiarBiblioteca(self, Nombre):
        self._GuardarActual()
        self.Biblioteca = Nombre
        Cuadernos = self._Cuadernos(Nombre)
        self.Cuaderno = Cuadernos[0] if Cuadernos else None
        self.Texto.configure(state="normal")
        self.Texto.delete("1.0", "end")
        self.Texto.insert("1.0", self._TextoCuaderno())
        self.Texto.edit_modified(False)
        self._DibujarSelectores()

    def _CambiarCuaderno(self, Nombre):
        self._GuardarActual()
        self.Cuaderno = Nombre
        self.Texto.configure(state="normal")
        self.Texto.delete("1.0", "end")
        self.Texto.insert("1.0", self._TextoCuaderno())
        self.Texto.edit_modified(False)
        self._DibujarSelectores()

    def _TextoModificado(self, _Evento=None):
        try:
            self.Texto.edit_modified(False)
        except tk.TclError:
            return
        if self._AutosaveId is not None:
            try:
                self.Ventana.after_cancel(self._AutosaveId)
            except tk.TclError:
                pass
        self._AutosaveId = self.Ventana.after(800, self._Autosave)

    def _Autosave(self):
        self._AutosaveId = None
        try:
            if not self.Ventana.winfo_exists():
                return
            self._GuardarBibliotecas()
            if getattr(self, "Estado", None) is not None:
                self.Estado.config(text="Guardado automático.")
        except tk.TclError:
            pass

    def _NuevaBiblioteca(self):
        Nombre = PedirTextoDialogo(
            self.Ventana, "Nueva biblioteca", "Nombre de la biblioteca:", Inicial="")
        if not Nombre:
            return
        Nombre = Nombre.strip()
        if not Nombre or any(B["nombre"] == Nombre for B in self.Bibliotecas):
            messagebox.showinfo("Biblioteca", "Ese nombre ya existe.", parent=self.Ventana)
            return
        self._GuardarActual()
        self.Bibliotecas.append({"nombre": Nombre, "cuadernos": []})
        self.Biblioteca, self.Cuaderno = Nombre, None
        self.Texto.configure(state="normal")
        self.Texto.delete("1.0", "end")
        self._GuardarBibliotecas()
        self._DibujarSelectores()

    def _NuevoCuaderno(self):
        if not self.Biblioteca:
            messagebox.showinfo(
                "Cuaderno", "Primero crea una biblioteca.",
                parent=self.Ventana)
            return
        Nombre = PedirTextoDialogo(
            self.Ventana, "Nuevo cuaderno", "Nombre del cuaderno:", Inicial="")
        if not Nombre:
            return
        Nombre = Nombre.strip()
        if not Nombre or Nombre in self._Cuadernos(self.Biblioteca):
            messagebox.showinfo("Cuaderno", "Ese nombre ya existe.", parent=self.Ventana)
            return
        self._GuardarActual()
        for B in self.Bibliotecas:
            if B["nombre"] == self.Biblioteca:
                B["cuadernos"].append({"nombre": Nombre, "texto": ""})
                break
        self.Cuaderno = Nombre
        self.Texto.configure(state="normal")
        self.Texto.delete("1.0", "end")
        self._GuardarBibliotecas()
        self._DibujarSelectores()

    def Guardar(self):
        if self._AutosaveId is not None:
            try:
                self.Ventana.after_cancel(self._AutosaveId)
            except tk.TclError:
                pass
            self._AutosaveId = None
        self._GuardarBibliotecas()
        self.Estado.config(text="Guardado.")

    def _EditarReglas(self):
        """Espacio para que el usuario escriba sus reglas de revisión."""
        V = tk.Toplevel(self.Ventana)
        V.title("Reglas de revisión")
        V.configure(bg=tokens.Paleta()["fondo"])
        V.geometry("720x560")
        try:
            V.transient(self.Ventana)
        except tk.TclError:
            pass
        C = Lienzo(V, width=720, height=560)
        C.pack(fill=tk.BOTH, expand=True)
        Pal = tokens.Paleta()
        texto(C, 20, 18, "Reglas de revisión", "titulo", Pal["texto"])
        texto(C, 20, 52,
              "Venus las usa al pulsar «Revisar con Venus». Si lo dejas "
              "vacío vuelven las de fábrica. Debe devolver SOLO JSON con "
              'la forma {"errores": [...], "resumen": "..."}.',
              "pequeno", Pal["medio"])
        T = tk.Text(C, wrap="word", undo=True, bd=0, highlightthickness=0,
                    bg=Pal["superficie"], fg=Pal["texto"],
                    insertbackground=Pal["oro"],
                    font=(FuenteLectura, TamanoFuente - 4), padx=10, pady=8)
        C.create_window(20, 82, window=T, anchor="nw", width=680, height=400)
        T.insert("1.0", PromptRevision())
        instalar_texto(T, Editable=True)

        def GuardarReglas():
            GuardarPromptRevision(T.get("1.0", "end-1c"))
            self.Estado.config(text="Reglas guardadas.")
            V.destroy()

        def ReglasDeFabrica():
            GuardarPromptRevision("")
            self.Estado.config(text="Reglas de fábrica restauradas.")
            V.destroy()

        BotonCanvas(C, "Guardar", 20, 496, 130, 40, GuardarReglas,
                    Variante="primario")
        BotonCanvas(C, "Usar de fábrica", 162, 496, 160, 40,
                    ReglasDeFabrica, Variante="secundario")
        BotonCanvas(C, "Cerrar", 334, 496, 110, 40, V.destroy,
                    Variante="secundario")

    def Revisar(self):
        if self.Cuaderno is None:
            messagebox.showinfo("Cuaderno", "Primero crea o selecciona un cuaderno.",
                                parent=self.Ventana)
            return
        if self._Ocupado:
            return
        Texto = self.Texto.get("1.0", "end-1c").strip()
        if not Texto:
            messagebox.showinfo("Cuaderno", "Escribe o pega algo primero.",
                                parent=self.Ventana)
            return
        self._Ocupado = True
        self.Estado.config(text="Venus está revisando…")
        threading.Thread(target=self._RevisarEnHilo, args=(Texto,), daemon=True).start()

    def _RevisarEnHilo(self, Texto):
        try:
            Proveedor = next((P for P in CargarTodas(ParaUso=True)
                              if P.Rol == "P" and P.Lista()), None)
            if Proveedor is None:
                raise RuntimeError("Falta Venus (P) configurada.")
            Nodo = NodoIA(Proveedor)
            Salida = Nodo.Completar([{
                "role": "user",
                "content": PromptRevision() + "\n\nTEXTO:\n" + Texto,
            }])
        except (ErrorIA, Exception) as Error:
            self.Ventana.after(0, lambda E=Error: self._Error(E))
            return
        self.Ventana.after(0, lambda S=Salida: self._PintarResultado(S))

    def _Error(self, Error):
        self._Ocupado = False
        self.Estado.config(text="")
        messagebox.showerror("Cuaderno", f"No se pudo revisar:\n{Error}",
                             parent=self.Ventana)

    def _PintarResultado(self, Salida):
        self._Ocupado = False
        self.Estado.config(text="")
        self.Texto.tag_remove("error", "1.0", "end")
        Datos = None
        Coincidencia = re.search(r"\{.*\}", Salida or "", re.DOTALL)
        if Coincidencia:
            try:
                Datos = json.loads(Coincidencia.group(0))
            except ValueError:
                Datos = None
        Errores = Datos.get("errores") if isinstance(Datos, dict) else None
        if not isinstance(Errores, list):
            messagebox.showinfo("Cuaderno", Salida.strip()[:2000],
                                parent=self.Ventana)
            return
        TextoActual = self.Texto.get("1.0", "end-1c")
        LineasTexto = TextoActual.splitlines()
        Vistos = set()
        Validos = []
        for Error in Errores:
            if not isinstance(Error, dict):
                continue
            Fragmento = str(Error.get("texto", "")).strip()
            Sugerencia = str(Error.get("sugerencia", "")).strip()
            if not Fragmento or not Sugerencia:
                continue
            # El fragmento debe existir de verdad en el texto.
            Ubicacion = TextoActual.find(Fragmento)
            if Ubicacion < 0:
                continue
            LineaReal = TextoActual.count("\n", 0, Ubicacion) + 1
            LineaTexto = LineasTexto[LineaReal - 1] if LineasTexto else ""
            if Fragmento not in LineaTexto:
                continue
            Clave = (Fragmento, Sugerencia)
            if Clave in Vistos:
                continue
            Vistos.add(Clave)
            Validos.append((LineaReal, Fragmento, Sugerencia,
                            str(Error.get("explicacion", "")).strip()))
        if not Validos:
            messagebox.showinfo("Cuaderno", "No encontré errores demostrables.",
                                parent=self.Ventana)
            return
        Lineas = []
        for Linea, Fragmento, Sugerencia, Explicacion in Validos:
            self.Texto.tag_add("error", f"{Linea}.0", f"{Linea}.end")
            Lineas.append(
                f"Línea {Linea}: {Fragmento}\n"
                f"  → {Sugerencia}\n"
                f"  {Explicacion}"
            )
        self._MostrarResultados(Lineas)

    def _MostrarResultados(self, Lineas):
        if self._Resultados is not None and self._Resultados.winfo_exists():
            self._Resultados.destroy()
        V = tk.Toplevel(self.Ventana)
        V.title("Errores encontrados")
        V.configure(bg=tokens.Paleta()["fondo"])
        V.geometry("520x360")
        try:
            V.transient(self.Ventana)
        except tk.TclError:
            pass
        C = Lienzo(V, width=520, height=360)
        C.pack(fill=tk.BOTH, expand=True)
        Pal = tokens.Paleta()
        texto(C, 18, 16, "Venus encontró esto", "titulo", Pal["texto"])
        T = tk.Text(C, wrap="word", bd=0, highlightthickness=0,
                    bg=Pal["superficie"], fg=Pal["texto"],
                    font=(FuenteLectura, TamanoFuente - 4), padx=10, pady=8)
        C.create_window(18, 52, window=T, anchor="nw", width=484, height=240)
        T.insert("1.0", "\n\n".join(Lineas))
        T.configure(state="disabled")
        instalar_texto(T, Editable=False)
        BotonCanvas(C, "Cerrar", 18, 306, 120, 36, V.destroy,
                    Variante="secundario")
        self._Resultados = V

    def _Centrar(self):
        self.Ventana.update_idletasks()
        Ancho = self.Ventana.winfo_width()
        Alto = self.Ventana.winfo_height()
        X = max(0, (self.Ventana.winfo_screenwidth() - Ancho) // 2)
        Y = max(0, (self.Ventana.winfo_screenheight() - Alto) // 2)
        self.Ventana.geometry(f"+{X}+{Y}")

    def Cerrar(self):
        if self._AutosaveId is not None:
            try:
                self.Ventana.after_cancel(self._AutosaveId)
            except tk.TclError:
                pass
            self._AutosaveId = None
        self._GuardarBibliotecas()
        try:
            self.Ventana.destroy()
        except tk.TclError:
            pass
