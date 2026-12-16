import json
import logging
import threading
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import messagebox

from .config import DirDatos, RutaArchivoBd
from .database import BaseDatos
from .system import CancelarTarea, EnviarNotificacion, ProgramarTarea
from .times import ArmarAviso, FormatearHora

RutaEventosCalendario = Path(DirDatos) / "calendario.json"


def LeerEventosCalendarioConError():
    """Devuelve (eventos, error). Un archivo ausente es «sin eventos»."""
    try:
        Texto = RutaEventosCalendario.read_text(encoding="utf-8")
    except FileNotFoundError:
        return [], ""
    except OSError:
        logging.exception("No se pudo leer el archivo del calendario")
        return [], "No se pudo leer el archivo del calendario."
    if not Texto.strip():
        return [], ""
    try:
        Datos = json.loads(Texto)
    except ValueError:
        logging.warning("El archivo del calendario está dañado")
        return [], "El archivo del calendario está dañado."
    if not isinstance(Datos, list):
        logging.warning("El archivo del calendario no tiene una lista de eventos")
        return [], "El archivo del calendario tiene un formato inesperado."
    return [E for E in Datos if isinstance(E, dict)], ""


def LeerEventosCalendario():
    return LeerEventosCalendarioConError()[0]


def GuardarEventosCalendario(Eventos):
    try:
        RutaEventosCalendario.parent.mkdir(parents=True, exist_ok=True)
        RutaEventosCalendario.write_text(
            json.dumps(Eventos, ensure_ascii=False, indent=2), encoding="utf-8")
        return True
    except OSError:
        logging.exception("No se pudo guardar el calendario")
        return False


def TieneAlarma(Evento):
    """True si el evento debe avisar.

    Los eventos anteriores a Planifica no tienen el campo ``alarma``: para
    ellos se conserva el comportamiento de siempre (avisar si tienen hora).
    """
    if "alarma" not in Evento:
        return True
    Valor = Evento.get("alarma")
    if isinstance(Valor, str):
        return Valor.strip().lower() not in ("", "0", "false", "no", "off")
    return bool(Valor)


def RevisarEventosCalendario(Ahora=None):
    """Avisa de los eventos del calendario, aunque su ventana esté cerrada.

    Antes los avisos solo se lanzaban mientras la ventana de Calendario estaba
    abierta; ahora los revisa también el ciclo de recordatorios de la app.
    Devuelve True si marcó algún evento como avisado.
    """
    Ahora = Ahora or datetime.now()
    Eventos = LeerEventosCalendario()
    Pendientes = []
    for Evento in Eventos:
        if Evento.get("avisado") or not TieneAlarma(Evento):
            continue
        Fecha = str(Evento.get("fecha", "") or "")
        Hora = str(Evento.get("hora", "") or "")
        if not Fecha or not Hora:
            continue
        try:
            Cuando = datetime.strptime(f"{Fecha} {Hora}", "%Y-%m-%d %H:%M")
        except ValueError:
            continue
        if Cuando > Ahora:
            continue
        if Evento.get("origen") == "planifica":
            Titulo = f"Venus · calendario {FormatearHora(Cuando.strftime('%H:%M'))}"
        else:
            Titulo = f"Venus · calendario {Cuando.strftime('%H:%M')}"
        Mensaje = str(Evento.get("titulo") or "").strip() or "Tienes una nota."
        Nota = str(Evento.get("nota") or "").strip()
        if Nota:
            Mensaje += "\n" + Nota[:300]
        Evento["avisado"] = True
        Pendientes.append((Titulo, Mensaje))
    if Pendientes:
        GuardarEventosCalendario(Eventos)
        # La notificación puede tardar (o quedarse colgada si el escritorio no
        # responde): se lanza aparte para no congelar la interfaz.
        for Titulo, Mensaje in Pendientes:
            threading.Thread(target=EnviarNotificacion,
                             args=(Titulo, Mensaje), daemon=True).start()
    return bool(Pendientes)


class Recordatorios:
    IntervaloMs = 15000
    MaxIndividuales = 5

    def __init__(self, VentanaPadre, BaseDatos):
        self.VentanaPadre = VentanaPadre
        self.BaseDatos = BaseDatos
        self._TareaProgramada = None

    def Iniciar(self):
        threading.Thread(target=SincronizarTareas, args=(self.BaseDatos,), daemon=True).start()
        self._Revisar()

    def Detener(self):
        if self._TareaProgramada is not None:
            try:
                self.VentanaPadre.after_cancel(self._TareaProgramada)
            except tk.TclError:
                pass
            self._TareaProgramada = None

    def _Revisar(self):
        try:
            Ahora = datetime.now()
            Pendientes = self.BaseDatos.AvisosPendientes(Ahora.strftime("%Y-%m-%d %H:%M"))
            Propios = [(IdAviso, Contenido, FechaHora) for IdAviso, Contenido, FechaHora in Pendientes
                       if self.BaseDatos.ReclamarAviso(IdAviso)]
            for IdAviso, Contenido, FechaHora in Propios[:self.MaxIndividuales]:
                Titulo, Mensaje = ArmarAviso(Contenido, FechaHora, Ahora)
                self._Enviar(Titulo, Mensaje)
            Resto = len(Propios) - self.MaxIndividuales
            if Resto > 0:
                self._Enviar("Venus", f"Además tenías {Resto} recordatorios atrasados en tus notas.")
            if Propios:
                Ids = [IdAviso for IdAviso, _, _ in Propios]
                threading.Thread(target=lambda: [CancelarTarea(I) for I in Ids], daemon=True).start()
            RevisarEventosCalendario(Ahora)
        except Exception:
            logging.exception("Error al revisar los recordatorios")
        self._TareaProgramada = self.VentanaPadre.after(self.IntervaloMs, self._Revisar)

    def _Enviar(self, Titulo, Mensaje):
        def Tarea():
            if EnviarNotificacion(Titulo, Mensaje):
                return
            try:
                self.VentanaPadre.after(0, lambda: messagebox.showinfo(Titulo, Mensaje, parent=self.VentanaPadre))
            except (RuntimeError, tk.TclError):
                pass

        threading.Thread(target=Tarea, daemon=True).start()


def SincronizarTareas(BaseDatos):
    try:
        for IdAviso, FechaHora in BaseDatos.AvisosFuturos(datetime.now().strftime("%Y-%m-%d %H:%M")):
            ProgramarTarea(IdAviso, FechaHora)
    except Exception:
        logging.exception("No se pudieron sincronizar los avisos con el sistema")


def ActualizarTareas(IdsViejos, Nuevos):
    for IdAviso in IdsViejos:
        CancelarTarea(IdAviso)
    Resultados = [ProgramarTarea(IdAviso, Momento) for IdAviso, Momento in Nuevos]
    return all(Resultados)


def EjecutarAviso(IdAviso):
    try:
        IdAviso = int(IdAviso)
    except ValueError:
        return
    try:
        BaseDatosObj = BaseDatos(RutaArchivoBd)
        try:
            Fila = BaseDatosObj.ObtenerAviso(IdAviso)
            if Fila and BaseDatosObj.ReclamarAviso(IdAviso):
                Titulo, Mensaje = ArmarAviso(Fila[0], Fila[1])
                if not EnviarNotificacion(Titulo, Mensaje):
                    logging.warning("El sistema no pudo mostrar la notificación del aviso %s", IdAviso)
        finally:
            BaseDatosObj.Cerrar()
    except Exception:
        logging.exception("Falló el aviso %s", IdAviso)
    finally:
        CancelarTarea(IdAviso)