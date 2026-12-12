"""Protección temporal de botones de Venus durante un clic del agente.

El agente corre en un hilo aparte. Tk no es thread-safe, así que las ventanas
transparentes se crean y destruyen en el hilo principal mediante una cola.
"""
import queue
import threading
import time
import tkinter as tk

from ia.codigo import control as Controlador


class GuardianClics:
    """Pone overlays transparentes sobre las zonas protegidas antes de un clic."""

    def __init__(self, Ventana, Zonas):
        self.Ventana = Ventana
        self.Zonas = Zonas
        self._Cola = queue.Queue()
        self._Overlays = []
        self._After = None
        self._Cerrado = False
        self._Programar()

    def _Programar(self):
        if self._After is None and not self._Cerrado:
            try:
                self._After = self.Ventana.after(20, self._Procesar)
            except tk.TclError:
                self._After = None

    def _Procesar(self):
        self._After = None
        if self._Cerrado:
            return
        while True:
            try:
                Orden, Evento, Resultado = self._Cola.get_nowait()
            except queue.Empty:
                break
            try:
                if Orden == "crear":
                    Resultado[0] = self._Crear()
                elif Orden == "quitar":
                    self._Quitar()
                    Resultado[0] = True
            except Exception:
                Resultado[0] = False
            finally:
                Evento.set()
        self._Programar()

    def _Crear(self):
        self._Quitar()
        Zonas = list(self.Zonas() or [])
        if not Zonas:
            return True
        for Zona in Zonas:
            X, Y, Ancho, Alto = Zona.get("rect", (0, 0, 0, 0))
            if Ancho <= 0 or Alto <= 0:
                continue
            try:
                Top = tk.Toplevel(self.Ventana)
                Top.overrideredirect(True)
                Top.attributes("-topmost", True)
                Top.attributes("-alpha", 0.01)
                Top.configure(bg="black")
                Top.geometry(f"{int(Ancho)}x{int(Alto)}+{int(X)}+{int(Y)}")
                Top.bind("<Button-1>", lambda E: "break")
                Top.bind("<ButtonRelease-1>", lambda E: "break")
                Top.lift()
                self._Overlays.append(Top)
            except tk.TclError:
                self._Quitar()
                return False
        try:
            self.Ventana.update_idletasks()
        except tk.TclError:
            pass
        return bool(self._Overlays)

    def _Quitar(self):
        for Top in self._Overlays:
            try:
                Top.destroy()
            except tk.TclError:
                pass
        self._Overlays = []

    def preparar(self):
        """Desde el hilo del agente: crea los overlays y espera."""
        Controlador.CierreBloqueado = True
        Evento = threading.Event()
        Resultado = [False]
        self._Cola.put(("crear", Evento, Resultado))
        if not Evento.wait(1.0) or not Resultado[0]:
            Controlador.CierreBloqueado = False
            return False
        time.sleep(0.03)
        return True

    def quitar(self):
        """Desde el hilo del agente: destruye los overlays."""
        Evento = threading.Event()
        Resultado = [False]
        self._Cola.put(("quitar", Evento, Resultado))
        Evento.wait(1.0)
        Controlador.CierreBloqueado = False

    def cerrar(self):
        Controlador.CierreBloqueado = False
        self._Cerrado = True
        self._Quitar()
        if self._After is not None:
            try:
                self.Ventana.after_cancel(self._After)
            except tk.TclError:
                pass
            self._After = None
