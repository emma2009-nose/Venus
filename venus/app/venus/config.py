import os
from pathlib import Path

VersionApp = "BETA"
SinVentana = 0x08000000

FuenteTexto = "DejaVu Sans"
TamanoFuente = 14
FuenteLectura = "DejaVu Sans"
FuenteMono = "DejaVu Sans Mono"


def _RutaEntorno(Nombre, Defecto):
    return Path(os.environ.get(Nombre, str(Defecto)))


DirDatos = _RutaEntorno("VENUS_DIR_DATOS", Path.home() / ".venus")
RutaArchivoBd = _RutaEntorno("VENUS_RUTA_BD", DirDatos / "venus.db")
RutaLog = DirDatos / "venus.log"
RutaManuales = _RutaEntorno("VENUS_RUTA_MANUALES", DirDatos / "manuales")
RutaInstrucciones = _RutaEntorno("VENUS_DIR_INSTRUCCIONES", DirDatos / "instrucciones")
RutaTema = DirDatos / "tema.txt"

DirIAs = _RutaEntorno("VENUS_DIR_IAS", DirDatos / "ias")

Paletas = {
    "oscuro": {
        "nombre": "Observatorio",
        "fondo": "#0C0A0F",
        "panel": "#121016",
        "superficie": "#121016",
        "bordeFuerte": "#3A3345",
        "textoMedio": "#A79FA8",
        "textoBajo": "#827A88",
        "oro": "#D6AE5E",
        "oroOscuro": "#B98F45",
        "verde": "#7FA88F",
        "rojo": "#C97F7F",
        "botones": "#2A2431",
        "botonResaltado": "#B98F45",
        "colorTexto": "#F0EBE4",
        "rosa": "#B98F45",
        "lila": "#D6AE5E",
        "apagado": "#827A88",
        "oscuro": "#171208",
        "desactivado": "#3A3345",
        "borde": "#221E29",
        "colorSeleccion": "#2A2431",
        "colorVenus": "#D6AE5E",
        "colorUsuario": "#A79FA8",
        "colorExito": "#7FA88F",
        "colorError": "#C97F7F",
        "colorVersion": "#827A88",
        "colorTextoSeleccion": "#F0EBE4",
        "colorBordeVentana": "#221E29",
        "degradadoInicio": "#D6AE5E",
        "degradadoFin": "#B98F45",
        "burbujaUsuarioFondo": "#121016",
        "burbujaUsuarioBorde": "#221E29",
        "burbujaVenusFondo": "#121016",
        "burbujaVenusBorde": "#221E29",
        "burbujaSistemaFondo": "#0F0C13",
        "burbujaSistemaBorde": "#221E29",
    },
    "blueberry": {
        "nombre": "Meridiano",
        "fondo": "#FAF8F3",
        "panel": "#FFFFFF",
        "superficie": "#FFFFFF",
        "borde": "#E6DFD4",
        "bordeFuerte": "#D2C8B8",
        "textoMedio": "#5C5561",
        "textoBajo": "#746C78",
        "oro": "#7A5A16",
        "oroOscuro": "#8A651B",
        "verde": "#356B54",
        "rojo": "#A34646",
        "botones": "#F0E9DC",
        "botonResaltado": "#8A651B",
        "colorTexto": "#1E1A22",
        "rosa": "#8A651B",
        "lila": "#7A5A16",
        "apagado": "#746C78",
        "oscuro": "#FFFFFF",
        "desactivado": "#C9C0B2",
        "colorSeleccion": "#F0E7D6",
        "colorVenus": "#7A5A16",
        "colorUsuario": "#5C5561",
        "colorExito": "#356B54",
        "colorError": "#A34646",
        "colorVersion": "#746C78",
        "colorTextoSeleccion": "#1E1A22",
        "colorBordeVentana": "#E6DFD4",
        "degradadoInicio": "#7A5A16",
        "degradadoFin": "#9A7428",
        "burbujaUsuarioFondo": "#FFFFFF",
        "burbujaUsuarioBorde": "#E6DFD4",
        "burbujaVenusFondo": "#FFFFFF",
        "burbujaVenusBorde": "#E6DFD4",
        "burbujaSistemaFondo": "#F3ECE1",
        "burbujaSistemaBorde": "#E6DFD4",
    },
}


def _LeerTema():
    try:
        Tema = RutaTema.read_text(encoding="utf-8").strip().lower()
    except OSError:
        return "oscuro"
    return Tema if Tema in Paletas else "oscuro"


TemaActivo = _LeerTema()
_Paleta = Paletas[TemaActivo]

Fondo = _Paleta["fondo"]
Panel = _Paleta["panel"]
Botones = _Paleta["botones"]
BotonResaltado = _Paleta["botonResaltado"]
ColorTexto = _Paleta["colorTexto"]
Rosa = _Paleta["rosa"]
Lila = _Paleta["lila"]
Apagado = _Paleta["apagado"]
Oscuro = _Paleta["oscuro"]
Desactivado = _Paleta["desactivado"]
Borde = _Paleta["borde"]
ColorSeleccion = _Paleta["colorSeleccion"]
ColorVenus = _Paleta["colorVenus"]
ColorUsuario = _Paleta["colorUsuario"]
ColorExito = _Paleta["colorExito"]
ColorError = _Paleta["colorError"]
ColorVersion = _Paleta["colorVersion"]
ColorTextoSeleccion = _Paleta["colorTextoSeleccion"]
ColorBordeVentana = _Paleta["colorBordeVentana"]
DegradadoInicio = _Paleta["degradadoInicio"]
DegradadoFin = _Paleta["degradadoFin"]
BurbujaUsuarioFondo = _Paleta["burbujaUsuarioFondo"]
BurbujaUsuarioBorde = _Paleta["burbujaUsuarioBorde"]
BurbujaVenusFondo = _Paleta["burbujaVenusFondo"]
BurbujaVenusBorde = _Paleta["burbujaVenusBorde"]
BurbujaSistemaFondo = _Paleta["burbujaSistemaFondo"]
BurbujaSistemaBorde = _Paleta["burbujaSistemaBorde"]


NombrePredeterminado = "venus"
LargoMaxNombre = 20

MaxCaracteresInstruccion = 24_000

GuardarManualesAuto = os.environ.get("VENUS_GUARDAR_MANUALES_AUTO", "1").strip() != "0"

MensajeSinInternet = "No hay conexión a internet. Revisa tu Wi-Fi e inténtalo de nuevo."


# Memoria entre chats: apagada por defecto (cada chat usa solo su historial).
# El botón «memoria» de la consola la activa por chat; VENUS_COMPARTIR_CUADERNOS=1
# la fuerza en todas las conversaciones.
CompartirCuadernos = os.environ.get("VENUS_COMPARTIR_CUADERNOS", "0").strip() != "0"

Espera429 = float(os.environ.get("VENUS_ESPERA_429", "15"))



# En Venus el usuario habla con P y P responde directamente. R1/R2/C solo
# auditan en el modo Generación (o si P pide ayuda al agente). Se puede
# activar el pipeline P/R1/R2/C también en Venus con VENUS_PIPELINE_VENUS=1.
PipelineVenus = os.environ.get("VENUS_PIPELINE_VENUS", "0").strip() != "0"

# Usar ia/prompts/ cuando la IA no tiene prompts propios en ~/.venus/ias/.
PromptsBiblioteca = os.environ.get("VENUS_PROMPTS_BIBLIOTECA", "1").strip() != "0"
