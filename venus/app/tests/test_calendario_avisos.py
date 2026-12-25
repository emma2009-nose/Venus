"""Pruebas del esquema de avisos de inicio, fin y transiciones del calendario."""
import datetime
import json

from venus import reminders


class HiloInmediato:
    def __init__(self, target, args=(), daemon=False):
        self.target = target
        self.args = args
        self.daemon = daemon

    def start(self):
        self.target(*self.args)


def _Evento(Id, Titulo, Hora, Fin, Alarma=False, Avisado=False, Nota=""):
    return {
        "id": Id, "fecha": "2026-12-16", "titulo": Titulo,
        "hora": Hora, "hora_fin": Fin, "nota": Nota,
        "avisado": Avisado, "alarma": Alarma, "origen": "planifica",
    }


def _Preparar(tmp_path, monkeypatch, Eventos, Inicio):
    Ruta = tmp_path / "calendario.json"
    RutaAv = tmp_path / "avisos.json"
    Ruta.write_text(json.dumps(Eventos), encoding="utf-8")
    RutaAv.write_text(
        json.dumps({"inicio": Inicio.isoformat()}), encoding="utf-8")
    monkeypatch.setattr(reminders, "RutaEventosCalendario", Ruta)
    monkeypatch.setattr(reminders, "RutaInicioAvisosCalendario", RutaAv)
    monkeypatch.setattr(reminders.threading, "Thread", HiloInmediato)
    Avisos = []
    monkeypatch.setattr(
        reminders, "EnviarNotificacion",
        lambda Titulo, Mensaje: Avisos.append((Titulo, Mensaje)))
    return Ruta, Avisos


def _Leer(Ruta):
    return json.loads(Ruta.read_text(encoding="utf-8"))


def test_avisos_encadenados_un_solo_aviso_por_frontera(tmp_path, monkeypatch):
    Eventos = [
        _Evento("a", "Trabajo", "09:45", "11:00"),
        _Evento("b", "Descanso", "11:00", "12:00"),
        _Evento("c", "Estudiar", "12:00", "13:30"),
    ]
    Ruta, Avisos = _Preparar(
        tmp_path, monkeypatch, Eventos,
        datetime.datetime(2026, 12, 16, 9, 44))

    assert reminders.RevisarEventosCalendario(
        datetime.datetime(2026, 12, 16, 9, 45)) is True
    assert Avisos == [(
        "Venus · calendario 9:45 am", "Inicio de Trabajo")]
    assert reminders.RevisarEventosCalendario(
        datetime.datetime(2026, 12, 16, 9, 45)) is False

    assert reminders.RevisarEventosCalendario(
        datetime.datetime(2026, 12, 16, 11, 0)) is True
    assert Avisos[-1] == (
        "Venus · calendario 11:00 am",
        "Fin de Trabajo - Inicio de Descanso")
    assert len(Avisos) == 2

    assert reminders.RevisarEventosCalendario(
        datetime.datetime(2026, 12, 16, 12, 0)) is True
    assert Avisos[-1] == (
        "Venus · calendario 12:00 pm",
        "Fin de Descanso - Inicio de Estudiar")

    assert reminders.RevisarEventosCalendario(
        datetime.datetime(2026, 12, 16, 13, 30)) is True
    assert Avisos[-1] == (
        "Venus · calendario 1:30 pm", "Fin de Estudiar")
    assert len(Avisos) == 4
    assert reminders.RevisarEventosCalendario(
        datetime.datetime(2026, 12, 16, 13, 30)) is False

    Datos = _Leer(Ruta)
    assert Datos[0]["avisado_inicio"] is True
    assert Datos[0]["avisado_fin"] is True
    assert Datos[1]["avisado_inicio"] is True
    assert Datos[1]["avisado_fin"] is True
    assert Datos[2]["avisado_inicio"] is True
    assert Datos[2]["avisado_fin"] is True


def test_hueco_genera_inicio_y_fin_propios(tmp_path, monkeypatch):
    Eventos = [
        _Evento("a", "Trabajo", "09:00", "10:00"),
        _Evento("b", "Estudiar", "11:00", "12:00"),
    ]
    _, Avisos = _Preparar(
        tmp_path, monkeypatch, Eventos,
        datetime.datetime(2026, 12, 16, 8, 59))
    for Ahora in (9, 10, 11, 12):
        assert reminders.RevisarEventosCalendario(
            datetime.datetime(2026, 12, 16, Ahora, 0)) is True
    assert [Mensaje for _, Mensaje in Avisos] == [
        "Inicio de Trabajo", "Fin de Trabajo",
        "Inicio de Estudiar", "Fin de Estudiar",
    ]


def test_aviso_anterior_de_inicio_se_respeta(tmp_path, monkeypatch):
    Eventos = [
        _Evento("a", "Trabajo", "09:00", "10:00", Avisado=True),
        _Evento("b", "Descanso", "10:00", "11:00"),
    ]
    _, Avisos = _Preparar(
        tmp_path, monkeypatch, Eventos,
        datetime.datetime(2026, 12, 16, 8, 59))
    assert reminders.RevisarEventosCalendario(
        datetime.datetime(2026, 12, 16, 9, 30)) is False
    assert reminders.RevisarEventosCalendario(
        datetime.datetime(2026, 12, 16, 10, 0)) is True
    assert Avisos[-1][1] == "Fin de Trabajo - Inicio de Descanso"


def test_no_se_dispara_el_historial_al_actualizar(tmp_path, monkeypatch):
    Eventos = [
        {"id": "a", "fecha": "2026-12-15", "titulo": "Viejo",
         "hora": "09:00", "hora_fin": "10:00", "nota": "",
         "avisado": False, "alarma": False},
        {"id": "b", "fecha": "2026-12-15", "titulo": "Viejo 2",
         "hora": "10:00", "hora_fin": "11:00", "nota": "",
         "avisado": False, "alarma": False},
    ]
    _, Avisos = _Preparar(
        tmp_path, monkeypatch, Eventos,
        datetime.datetime(2026, 12, 15, 0, 0))
    Inicio = tmp_path / "avisos.json"
    Inicio.unlink()
    assert reminders.RevisarEventosCalendario(
        datetime.datetime(2026, 12, 16, 11, 30)) is False
    assert Avisos == []
    assert json.loads(Inicio.read_text(encoding="utf-8"))["inicio"] == (
        "2026-12-16T09:30:00")


def test_recupera_avisos_recientes_al_actualizar(tmp_path, monkeypatch):
    Eventos = [
        _Evento("a", "Trabajo", "09:00", "10:00", Avisado=True),
        _Evento("b", "Descanso", "10:00", "11:00"),
    ]
    _, Avisos = _Preparar(
        tmp_path, monkeypatch, Eventos,
        datetime.datetime(2026, 12, 16, 0, 0))
    Inicio = tmp_path / "avisos.json"
    Inicio.unlink()
    assert reminders.RevisarEventosCalendario(
        datetime.datetime(2026, 12, 16, 10, 30)) is True
    assert Avisos[-1][1] == "Fin de Trabajo - Inicio de Descanso"


def test_evento_sin_fin_usa_una_hora_por_defecto(tmp_path, monkeypatch):
    Evento = {
        "id": "a", "fecha": "2026-12-16", "titulo": "Nota",
        "hora": "09:00", "avisado": False, "alarma": False,
    }
    _, Avisos = _Preparar(
        tmp_path, monkeypatch, [Evento],
        datetime.datetime(2026, 12, 16, 8, 59))
    assert reminders.RevisarEventosCalendario(
        datetime.datetime(2026, 12, 16, 9, 0)) is True
    assert Avisos[-1][1] == "Inicio de Nota"
    assert reminders.RevisarEventosCalendario(
        datetime.datetime(2026, 12, 16, 10, 0)) is True
    assert Avisos[-1][1] == "Fin de Nota"


def test_avisos_con_mas_de_dos_horas_se_marcan_sin_notificar(tmp_path, monkeypatch):
    Evento = _Evento("viejo", "Viejo", "09:00", "10:00")
    Ruta, Avisos = _Preparar(
        tmp_path, monkeypatch, [Evento],
        datetime.datetime(2026, 12, 16, 0, 0))
    assert reminders.RevisarEventosCalendario(
        datetime.datetime(2026, 12, 16, 15, 0)) is False
    assert Avisos == []
    Datos = _Leer(Ruta)
    assert Datos[0]["avisado_inicio"] is True
    assert Datos[0]["avisado_fin"] is True
    # Un segundo intento ya no vuelve a marcar nada ni notifica.
    assert reminders.RevisarEventosCalendario(
        datetime.datetime(2026, 12, 16, 15, 0)) is False
    assert Avisos == []


def test_bloqueo_de_calendario_crea_el_archivo(tmp_path, monkeypatch):
    Ruta = tmp_path / "calendario.json"
    monkeypatch.setattr(reminders, "RutaEventosCalendario", Ruta)
    with reminders._BloqueoCalendario():
        assert (tmp_path / "calendario_avisos.lock").exists()


def test_bloqueo_de_calendario_es_exclusivo(tmp_path, monkeypatch):
    import threading
    import time
    monkeypatch.setattr(reminders, "RutaEventosCalendario",
                        tmp_path / "calendario.json")
    Orden = []
    Barrera = threading.Barrier(2)

    def Trabajador(Id):
        Barrera.wait()
        with reminders._BloqueoCalendario():
            Orden.append(("entra", Id))
            time.sleep(0.05)
            Orden.append(("sale", Id))

    Hilos = [threading.Thread(target=Trabajador, args=(I,))
             for I in (1, 2)]
    for Hilo in Hilos:
        Hilo.start()
    for Hilo in Hilos:
        Hilo.join()
    assert len(Orden) == 4
    assert Orden[0][0] == "entra"
    assert Orden[1][0] == "sale"
    assert Orden[2][0] == "entra"
    assert Orden[3][0] == "sale"
