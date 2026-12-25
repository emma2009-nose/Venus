import json
import logging
import threading
import tkinter as tk
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path
from tkinter import messagebox

from .config import DirDatos, RutaArchivoBd
from .database import BaseDatos
from .system import (CancelarTarea, EnviarNotificacion, InstalarAvisoCalendario,
                     ProgramarTarea)
from .times import ArmarAviso, FormatearHora, NormalizarHora

RutaEventosCalendario = Path(DirDatos) / "calendario.json"
RutaInicioAvisosCalendario = Path(DirDatos) / "calendario_avisos_inicio.json"
DuracionAvisoSinFin = 60
MaxAtrasoAvisos = timedelta(hours=2)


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
    """Compatibilidad con el campo histórico ``alarma``.

    Los avisos del calendario ya no dependen de este campo: todos los eventos
    con hora reciben avisos de inicio, fin y transiciones. Se conserva para
    descripciones y datos anteriores.
    """
    if "alarma" not in Evento:
        return True
    Valor = Evento.get("alarma")
    if isinstance(Valor, str):
        return Valor.strip().lower() not in ("", "0", "false", "no", "off")
    return bool(Valor)


def _GuardarInicioAvisos(Valor):
    try:
        RutaInicioAvisosCalendario.parent.mkdir(parents=True, exist_ok=True)
        RutaInicioAvisosCalendario.write_text(
            json.dumps({"inicio": Valor.isoformat()}, ensure_ascii=False),
            encoding="utf-8")
    except OSError:
        logging.exception("No se pudo guardar el inicio de los avisos")


def _InicioAvisos(Ahora):
    """Primer momento que se notifica con el esquema nuevo.

    La primera vez se fija en la instalación con una ventana de recuperación
    para no disparar de golpe el historial completo del calendario.
    """
    try:
        Texto = RutaInicioAvisosCalendario.read_text(encoding="utf-8")
        Datos = json.loads(Texto)
        return datetime.fromisoformat(str(Datos.get("inicio") or ""))
    except FileNotFoundError:
        Inicio = Ahora - MaxAtrasoAvisos
        _GuardarInicioAvisos(Inicio)
        return Inicio
    except (OSError, ValueError, TypeError, AttributeError):
        logging.warning("No se pudo leer el inicio de los avisos del calendario")
        Inicio = Ahora - MaxAtrasoAvisos
        _GuardarInicioAvisos(Inicio)
        return Inicio


@contextmanager
def _BloqueoCalendario():
    """Serializa el cálculo/guardado del calendario entre app y timer nativo."""
    Ruta = RutaEventosCalendario.with_name(
        RutaEventosCalendario.stem + "_avisos.lock")
    try:
        import fcntl
    except ImportError:
        yield
        return
    try:
        Ruta.parent.mkdir(parents=True, exist_ok=True)
        Archivo = open(Ruta, "a+", encoding="utf-8")
    except OSError:
        logging.exception("No se pudo abrir el bloqueo de avisos del calendario")
        yield
        return
    try:
        try:
            fcntl.flock(Archivo.fileno(), fcntl.LOCK_EX)
        except OSError:
            logging.exception("No se pudo bloquear el calendario")
        yield
    finally:
        try:
            fcntl.flock(Archivo.fileno(), fcntl.LOCK_UN)
        except OSError:
            pass
        Archivo.close()


def _HorarioEvento(Evento):
    FechaTexto = str(Evento.get("fecha", "") or "")
    HoraTexto = str(Evento.get("hora", "") or "")
    if not FechaTexto or not HoraTexto:
        return None
    try:
        Fecha = datetime.strptime(FechaTexto, "%Y-%m-%d").date()
        _, Hora = NormalizarHora(HoraTexto)
        Inicio = datetime.combine(
            Fecha, datetime.strptime(Hora, "%H:%M").time())
    except (TypeError, ValueError):
        return None
    Fin = Inicio + timedelta(minutes=DuracionAvisoSinFin)
    FinTexto = str(Evento.get("hora_fin", "") or "")
    if FinTexto:
        try:
            _, HoraFin = NormalizarHora(FinTexto)
            Fin = datetime.combine(
                Fecha, datetime.strptime(HoraFin, "%H:%M").time())
        except (TypeError, ValueError):
            pass
    if Fin <= Inicio:
        Fin = Inicio + timedelta(minutes=DuracionAvisoSinFin)
    return Inicio, Fin


def _AvisoInicioHecho(Evento):
    if "avisado_inicio" in Evento:
        return bool(Evento.get("avisado_inicio"))
    # Compatibilidad con los eventos anteriores al esquema de transiciones.
    return bool(Evento.get("avisado", False))


def _AvisoFinHecho(Evento):
    return bool(Evento.get("avisado_fin", False))


def _Unicos(Eventos):
    Vistos = set()
    Salida = []
    for Evento in Eventos:
        Clave = id(Evento)
        if Clave in Vistos:
            continue
        Vistos.add(Clave)
        Salida.append(Evento)
    return Salida


def _NombreEvento(Evento):
    return str(Evento.get("titulo") or "").strip() or "Nota"


def _NombresEventos(Eventos):
    Nombres = [_NombreEvento(Evento) for Evento in Eventos]
    if not Nombres:
        return ""
    if len(Nombres) == 1:
        return Nombres[0]
    return ", ".join(Nombres[:-1]) + " y " + Nombres[-1]


def _MensajeAviso(Fines, Inicios):
    Partes = []
    if Fines:
        Partes.append("Fin de " + _NombresEventos(Fines))
    if Inicios:
        Partes.append("Inicio de " + _NombresEventos(Inicios))
    Mensaje = " - ".join(Partes)
    ConNota = [
        (Evento, str(Evento.get("nota") or "").strip()[:300])
        for Evento in _Unicos(Fines + Inicios)
        if str(Evento.get("nota") or "").strip()
    ]
    if len(ConNota) == 1:
        Mensaje += "\n" + ConNota[0][1]
    elif ConNota:
        Mensaje += "\n" + "\n".join(
            f"{_NombreEvento(Evento)}: {Nota}"
            for Evento, Nota in ConNota)
    return Mensaje


def _AvisosCalendario(Eventos, Ahora, InicioAvisos, MarcarAtrasados=False):
    Grupos = {}
    for Evento in Eventos:
        Horario = _HorarioEvento(Evento)
        if Horario is None:
            continue
        Inicio, Fin = Horario
        Grupos.setdefault(Inicio, {"inicios": [], "fines": []})[
            "inicios"].append(Evento)
        Grupos.setdefault(Fin, {"inicios": [], "fines": []})[
            "fines"].append(Evento)
    Pendientes = []
    Cambios = False
    for Momento in sorted(Grupos):
        if Momento > Ahora:
            continue
        Grupo = Grupos[Momento]
        if Momento < InicioAvisos:
            if MarcarAtrasados:
                for Evento in Grupo["fines"]:
                    if not _AvisoFinHecho(Evento):
                        Evento["avisado_fin"] = True
                        Cambios = True
                for Evento in Grupo["inicios"]:
                    if not _AvisoInicioHecho(Evento):
                        Evento["avisado_inicio"] = True
                        Evento["avisado"] = True
                        Cambios = True
            continue
        Fines = [E for E in Grupo["fines"] if not _AvisoFinHecho(E)]
        Inicios = [E for E in Grupo["inicios"] if not _AvisoInicioHecho(E)]
        if not Fines and not Inicios:
            continue
        Mensaje = _MensajeAviso(Fines, Inicios)
        Titulo = ("Venus · calendario "
                  + FormatearHora(Momento.strftime("%H:%M")))
        for Evento in Fines:
            Evento["avisado_fin"] = True
            Cambios = True
        for Evento in Inicios:
            Evento["avisado_inicio"] = True
            Evento["avisado"] = True
            Cambios = True
        Pendientes.append((Titulo, Mensaje))
    return Pendientes, Cambios


def RevisarEventosCalendario(Ahora=None):
    """Avisa de los eventos del calendario, aunque su ventana esté cerrada.

    Cada cadena de bloques pegados tiene un solo aviso por frontera:
    «Fin de X - Inicio de Y». El primer bloque de la cadena recibe además su
    aviso de inicio. Los eventos que no se tocan reciben su propio inicio y su
    propio fin. Todos los eventos con hora participan, tengan o no el campo
    ``alarma``.
    """
    Ahora = Ahora or datetime.now()
    with _BloqueoCalendario():
        Eventos = LeerEventosCalendario()
        InicioAvisos = max(
            _InicioAvisos(Ahora), Ahora - MaxAtrasoAvisos)
        Pendientes, Cambios = _AvisosCalendario(
            Eventos, Ahora, InicioAvisos, MarcarAtrasados=True)
        if Pendientes or Cambios:
            GuardarEventosCalendario(Eventos)
    if Pendientes:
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
        threading.Thread(target=InstalarAvisoCalendario, daemon=True).start()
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