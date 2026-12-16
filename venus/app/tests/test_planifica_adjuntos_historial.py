"""Adjuntos, visión e historial de Planifica."""
import datetime
import json
import os

import pytest

from venus import planificacion as P
from venus.adjuntos_planifica import (CopiarAdjunto, DataUrlImagen,
                                      DatosAdjunto, EsDocumento, EsImagen,
                                      TextoDocumentos)
from venus.database import BaseDatos


def test_copiar_y_describir_adjunto(tmp_path):
    Origen = tmp_path / "horario.txt"
    Origen.write_text("Clases de 9 a 11 y gimnasio a las 6.", encoding="utf-8")
    Destino = CopiarAdjunto(Origen, tmp_path / "adjuntos")
    assert Destino.is_file()
    assert Destino != Origen
    Datos = DatosAdjunto(Destino, Nombre=Origen.name)
    assert Datos["n"] == "horario.txt"
    assert Datos["t"] == ".txt"
    assert Datos["r"].endswith(Destino.name)


def test_texto_documentos_incluye_archivos_cortos(tmp_path):
    Corto = tmp_path / "corto.txt"
    Corto.write_text("Clases a las 9.", encoding="utf-8")
    Largo = tmp_path / "largo.txt"
    Largo.write_text("A" * 100 + "\n\n" + "B" * 100, encoding="utf-8")
    Texto = TextoDocumentos([Corto, Largo])
    assert "Clases a las 9." in Texto
    assert "AAAA" in Texto
    assert "\n\n---\n\n" in Texto


def test_data_url_imagen(tmp_path):
    from PIL import Image
    Ruta = tmp_path / "foto.jpg"
    Image.new("RGB", (40, 30), (200, 50, 10)).save(Ruta)
    Url = DataUrlImagen(Ruta)
    assert Url.startswith("data:image/jpeg;base64,")


def test_motor_ia_envia_imagen_como_multimodal(tmp_path):
    from PIL import Image
    Ruta = tmp_path / "foto.jpg"
    Image.new("RGB", (40, 30), (200, 50, 10)).save(Ruta)

    class Nodo:
        EsWeb = False
        AdmiteImagenes = True

        def __init__(self):
            self.Mensajes = None
            self.Kw = None

        def Completar(self, Mensajes, **Kw):
            self.Mensajes = Mensajes
            self.Kw = Kw
            return '{"mensaje": "ok"}'

    Motor = P.MotorIA()
    NodoFalso = Nodo()
    Motor._Nodo = NodoFalso
    Adjunto = DatosAdjunto(Ruta, Nombre="foto.jpg")
    Respuesta = Motor.Llamar(
        [{"role": "user", "content": "Mira esto", "adjuntos": [Adjunto]}],
        "instrucción")
    assert Respuesta == '{"mensaje": "ok"}'
    Contenido = NodoFalso.Mensajes[-1]["content"]
    assert isinstance(Contenido, list)
    assert Contenido[0] == {"type": "text", "text": "Mira esto"}
    assert Contenido[1]["type"] == "image_url"
    assert Contenido[1]["image_url"]["url"].startswith("data:image/jpeg;base64,")
    assert NodoFalso.Mensajes[-1].get("adjuntos") is None


def test_motor_ia_avisa_si_el_modelo_no_ve_imagenes(tmp_path):
    from PIL import Image
    Ruta = tmp_path / "foto.jpg"
    Image.new("RGB", (40, 30), (200, 50, 10)).save(Ruta)

    class Nodo:
        EsWeb = False
        AdmiteImagenes = False

        def Completar(self, *A, **K):
            raise AssertionError("no debe llamar a la IA sin visión")

    Motor = P.MotorIA()
    Motor._Nodo = Nodo()
    Adjunto = DatosAdjunto(Ruta, Nombre="foto.jpg")
    with pytest.raises(P.ErrorPlanificacion, match="no admite imágenes"):
        Motor.Llamar(
            [{"role": "user", "content": "Mira", "adjuntos": [Adjunto]}],
            "instrucción")


def test_motor_ia_web_pasa_adjuntos_sin_campos_internos(tmp_path):
    class MotorWeb:
        Directo = False

    class Nodo:
        EsWeb = True
        AdmiteImagenes = True
        Motor = MotorWeb()

        def __init__(self):
            self.Mensajes = None
            self.Kw = None

        def Completar(self, Mensajes, **Kw):
            self.Mensajes = Mensajes
            self.Kw = Kw
            return '{"mensaje": "ok"}'

    Motor = P.MotorIA()
    NodoFalso = Nodo()
    Motor._Nodo = NodoFalso
    Adjunto = DatosAdjunto(tmp_path / "foto.jpg", Nombre="foto.jpg")
    Motor.Llamar(
        [{"role": "user", "content": "Mira", "adjuntos": [Adjunto]}],
        "instrucción", Adjuntos=[Adjunto])
    assert NodoFalso.Kw["Adjuntos"] == [Adjunto["r"]]
    assert NodoFalso.Mensajes[-1] == {"role": "user", "content": "Mira"}
    assert NodoFalso.Motor.Directo is True


def test_sesion_guarda_adjuntos_en_el_historial():
    Llamadas = []

    def Llamar(Mensajes, Instruccion):
        Llamadas.append(Mensajes)
        return json.dumps({"mensaje": "Vale.", "opciones": [],
                           "bloques": [], "repeticiones": []})

    S = P.SesionPlanificacion(
        "Emma", Fecha=datetime.date(2026, 12, 15),
        Eventos=[], Reloj=lambda: datetime.datetime(2026, 12, 15, 8, 0),
        LlamarIA=Llamar)
    Adjunto = {"n": "foto.jpg", "t": ".jpg", "s": 12, "r": "/tmp/foto.jpg"}
    Datos = S.Responder("", Adjuntos=[Adjunto])
    assert Datos["mensaje"] == "Vale."
    assert S.Historial[-2]["role"] == "user"
    assert S.Historial[-2]["adjuntos"] == [Adjunto]
    assert Llamadas[-1][-1]["adjuntos"] == [Adjunto]


def test_revalidar_plan_largo_desde_su_estructura_original():
    FechaBase = datetime.date(2026, 12, 15)
    FechaMax = P.FechaMaxima(FechaBase)
    Reps = []
    for Inicio, Fin, Nombre in (("6:00 pm", "7:00 pm", "Uno"),
                                ("7:00 pm", "8:00 pm", "Dos")):
        Reps.append({
            "dias": ["lunes", "martes", "miércoles", "jueves", "viernes",
                     "sábado", "domingo"],
            "desde": "2026-12-16", "hasta": "2027-01-31",
            "inicio": Inicio, "fin": Fin, "actividad": Nombre,
            "alarma": False,
        })
    Plan = P.ValidarPlan(
        [], Reps, FechaBase, FechaMax,
        Ahora=datetime.datetime(2026, 12, 15, 8, 0))
    assert len(Plan["ocurrencias"]) > P.MaxBloques
    # La lista ya expandida no debe reutilizarse como entrada cruda: así era
    # el error al guardar que mostraba «máximo 80».
    with pytest.raises(P.ErrorPlanificacion, match="máximo 80"):
        P.ValidarPlan(
            Plan["ocurrencias"], [], FechaBase, FechaMax,
            Ahora=datetime.datetime(2026, 12, 15, 8, 0))
    Revalidado = P.ValidarPlan(
        Plan["bloques"], Plan["repeticiones"], FechaBase, FechaMax,
        Ahora=datetime.datetime(2026, 12, 15, 8, 0))
    assert len(Revalidado["ocurrencias"]) == len(Plan["ocurrencias"])


def test_historial_de_planificaciones_es_independiente(tmp_path):
    BD = BaseDatos(tmp_path / "venus.db")
    try:
        Id = BD.GuardarPlanificacion("Primera", '{"version": 1}')
        assert BD.ListarPlanificaciones()[0][0] == Id
        assert BD.ObtenerPlanificacion(Id) == '{"version": 1}'
        assert BD.ListarConversaciones() == []
        BD.ActualizarPlanificacion(Id, '{"version": 1, "x": 2}')
        BD.RenombrarPlanificacion(Id, "Renombrada")
        assert BD.ListarPlanificaciones()[0][1] == "Renombrada"
        assert BD.ExistePlanificacion(Id)
        BD.EliminarPlanificacion(Id)
        assert not BD.ExistePlanificacion(Id)
    finally:
        BD.Cerrar()


@pytest.mark.skipif(not os.environ.get("DISPLAY"),
                    reason="necesita un servidor gráfico")
def test_planifica_sigue_editable_despues_de_guardar():
    import tkinter as tk
    from venus.ui.planifica import VentanaPlanifica

    try:
        Raiz = tk.Tk()
    except tk.TclError:
        pytest.skip("no se pudo abrir Tk")
    Raiz.withdraw()

    class CalendarioFalso:
        def __init__(self):
            self.Ventana = Raiz
            self.BaseDatos = None
            self.Eventos = []

        def AgregarEventos(self, Eventos, _Fecha):
            self.Eventos.extend(Eventos)
            return True

    Calendario = CalendarioFalso()
    Plan = VentanaPlanifica(Calendario)
    Plan.Ventana.withdraw()
    try:
        FechaPlan = Plan.Fecha + datetime.timedelta(days=1)
        Datos = P.ValidarPlan([
            {"fecha": FechaPlan.isoformat(), "inicio": "09:00",
             "fin": "10:00", "actividad": "Estudiar", "alarma": False},
        ], [], Plan.Fecha, Plan.FechaMax, Plan.Reloj(), [])
        Plan._Propuesta = Datos
        Plan._MeGusta()
        Raiz.update_idletasks()
        assert len(Calendario.Eventos) == 1
        assert Plan._Aprobado is False
        assert Plan._Ocupado is False
        assert str(Plan.Entrada.cget("state")) == "normal"
        assert Plan._Estado.cget("text").startswith("Plan guardado.")
    finally:
        try:
            Plan.Cerrar()
        finally:
            Raiz.destroy()


@pytest.mark.skipif(not os.environ.get("DISPLAY"),
                    reason="necesita un servidor gráfico")
def test_planifica_pide_confirmacion_al_reemplazar(monkeypatch):
    import tkinter as tk
    import venus.ui.planifica as Modulo
    from venus.ui.planifica import VentanaPlanifica

    try:
        Raiz = tk.Tk()
    except tk.TclError:
        pytest.skip("no se pudo abrir Tk")
    Raiz.withdraw()
    FechaPlan = datetime.date.today() + datetime.timedelta(days=1)
    FechaISO = FechaPlan.isoformat()

    class CalendarioFalso:
        def __init__(self):
            self.Ventana = Raiz
            self.BaseDatos = None
            self.Eventos = [
                {"id": "viejo", "fecha": FechaISO, "titulo": "Viejo",
                 "hora": "09:00", "hora_fin": "10:00",
                 "origen": "planifica"},
                {"id": "manual", "fecha": FechaISO, "titulo": "Manual",
                 "hora": "11:00", "hora_fin": "12:00", "origen": "manual"},
            ]
            self.Reemplazos = 0

        def AgregarEventos(self, Eventos, _Fecha):
            self.Eventos.extend(Eventos)
            return True

        def ReemplazarEventosPlan(self, Eventos, Desde, Hasta, Fecha=None):
            self.Reemplazos += 1
            self.Eventos = [
                E for E in self.Eventos if not (
                    E.get("origen") == "planifica"
                    and Desde.isoformat() <= str(E.get("fecha") or "")
                    <= Hasta.isoformat())
            ] + list(Eventos)
            return True

    Calendario = CalendarioFalso()
    Plan = VentanaPlanifica(Calendario)
    Plan.Ventana.withdraw()
    Preguntas = []
    monkeypatch.setattr(
        Modulo.messagebox, "askyesno",
        lambda *A, **K: Preguntas.append(A[1]) or True)
    try:
        Datos = P.ValidarPlan([
            {"fecha": FechaISO, "inicio": "09:00",
             "fin": "10:00", "actividad": "Nuevo", "alarma": False},
        ], [], Plan.Fecha, Plan.FechaMax, Plan.Reloj(),
            list(Calendario.Eventos), Reemplazar=True)
        Datos["reemplazar"] = True
        Plan._Propuesta = Datos
        Plan._MeGusta()
        Raiz.update_idletasks()
        assert Preguntas and "reemplazarán 1 bloque" in Preguntas[0]
        assert Calendario.Reemplazos == 1
        Ids = [E["id"] for E in Calendario.Eventos]
        assert "manual" in Ids
        assert "viejo" not in Ids
        assert any(E.get("titulo") == "Nuevo" for E in Calendario.Eventos)
        assert Plan._Aprobado is False
    finally:
        try:
            Plan.Cerrar()
        finally:
            Raiz.destroy()
