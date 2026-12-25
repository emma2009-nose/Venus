"""Pruebas del temporizador nativo de avisos del calendario."""
import sys

import pytest

from venus import system


def test_instalar_temporizador_de_calendario(tmp_path, monkeypatch):
    if not sys.platform.startswith("linux"):
        pytest.skip("solo Linux/systemd")
    monkeypatch.setattr(system.shutil, "which", lambda _: "/usr/bin/systemctl")
    monkeypatch.setattr(
        system, "_ComandoAvisoCalendario",
        lambda: ("/venv/bin/python", ["/app/Venus.py", "--aviso-calendario"]))
    monkeypatch.setattr(system, "_CarpetaSystemdUsuario", lambda: tmp_path)
    Llamadas = []
    monkeypatch.setattr(
        system, "_Ejecutar",
        lambda Comando, **K: Llamadas.append(Comando) or True)
    assert system.InstalarAvisoCalendario() is True
    Servicio = (tmp_path / "venus-calendario.service").read_text()
    Timer = (tmp_path / "venus-calendario.timer").read_text()
    assert "ExecStart=" in Servicio
    assert "--aviso-calendario" in Servicio
    assert "OnCalendar=*:*:00/15" in Timer
    assert "Unit=venus-calendario.service" in Timer
    assert ["systemctl", "--user", "daemon-reload"] in Llamadas
    assert ["systemctl", "--user", "enable",
            "venus-calendario.timer"] in Llamadas
    assert ["systemctl", "--user", "restart",
            "venus-calendario.timer"] in Llamadas


def test_cli_de_calendario_no_abre_la_gui(monkeypatch):
    import venus.__main__ as Modulo
    Llamadas = []
    monkeypatch.setattr(Modulo, "ConfigurarLogging", lambda: None)
    monkeypatch.setattr(Modulo, "InstalarRegistroErroresUI", lambda: None)
    monkeypatch.setattr(
        Modulo, "RevisarEventosCalendario",
        lambda: Llamadas.append("calendario"))
    monkeypatch.setattr(sys, "argv", ["Venus.py", "--aviso-calendario"])
    Modulo.Main()
    assert Llamadas == ["calendario"]


def test_recordatorios_instalan_el_temporizador_al_iniciar(monkeypatch):
    from venus import reminders

    class HiloFalso:
        def __init__(self, target, args=(), daemon=False):
            Capturados.append(target)

        def start(self):
            pass

    Capturados = []
    monkeypatch.setattr(reminders.threading, "Thread", HiloFalso)
    Rec = reminders.Recordatorios.__new__(reminders.Recordatorios)
    Rec.BaseDatos = object()
    Rec._Revisar = lambda: None
    Rec.Iniciar()
    assert reminders.InstalarAvisoCalendario in Capturados
    assert reminders.SincronizarTareas in Capturados
