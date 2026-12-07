"""Navegadores instalados y sus perfiles.

Sirve para dos cosas:

- Elegir el navegador *real* que se va a conducir (modo ``navegador`` del
  puente web), reutilizando la sesión que el usuario ya tiene iniciada.
- Detectar qué ejecutable y qué carpeta de perfil usar sin preguntar.

El modo propio de Venus (Playwright con su propio Chromium) no pasa por aquí.
"""
from __future__ import annotations

import shutil
from pathlib import Path

CASA = Path.home()

#: Catálogo de navegadores conocidos. ``soportado`` = se puede conducir por
#: CDP con Playwright. Firefox no: Playwright necesita su propio build.
CATALOGO = [
    {
        "nombre": "opera-gx",
        "titulo": "Opera GX",
        "familia": "chromium",
        "soportado": True,
        "ejecutables": [
            "/snap/bin/opera-gx",
            str(CASA / "snap/opera-gx/current/usr/bin/opera"),
            "/usr/bin/opera-gx",
        ],
        "perfiles": [
            CASA / "snap/opera-gx/current/.config/opera-gx",
            CASA / ".config/opera-gx",
        ],
    },
    {
        "nombre": "opera",
        "titulo": "Opera",
        "familia": "chromium",
        "soportado": True,
        "ejecutables": [
            "/usr/bin/opera",
            str(CASA / "snap/opera/current/usr/bin/opera"),
            "/snap/bin/opera",
        ],
        "perfiles": [
            CASA / ".config/opera",
            CASA / "snap/opera/current/.config/opera",
        ],
    },
    {
        "nombre": "chrome",
        "titulo": "Google Chrome",
        "familia": "chromium",
        "soportado": True,
        "ejecutables": [
            "/usr/bin/google-chrome",
            "/usr/bin/google-chrome-stable",
            "/opt/google/chrome/google-chrome",
        ],
        "perfiles": [
            CASA / ".config/google-chrome",
            CASA / ".var/app/com.google.Chrome/config/google-chrome",
        ],
    },
    {
        "nombre": "chromium",
        "titulo": "Chromium",
        "familia": "chromium",
        "soportado": True,
        "ejecutables": ["/usr/bin/chromium", "/snap/bin/chromium",
                        "/usr/bin/chromium-browser"],
        "perfiles": [
            CASA / ".config/chromium",
            CASA / "snap/chromium/common/chromium",
        ],
    },
    {
        "nombre": "brave",
        "titulo": "Brave",
        "familia": "chromium",
        "soportado": True,
        "ejecutables": ["/usr/bin/brave-browser", "/snap/bin/brave"],
        "perfiles": [CASA / ".config/BraveSoftware/Brave-Browser"],
    },
    {
        "nombre": "edge",
        "titulo": "Microsoft Edge",
        "familia": "chromium",
        "soportado": True,
        "ejecutables": ["/usr/bin/microsoft-edge", "/usr/bin/microsoft-edge-stable"],
        "perfiles": [CASA / ".config/microsoft-edge"],
    },
    {
        "nombre": "vivaldi",
        "titulo": "Vivaldi",
        "familia": "chromium",
        "soportado": True,
        "ejecutables": ["/usr/bin/vivaldi", "/usr/bin/vivaldi-stable"],
        "perfiles": [CASA / ".config/vivaldi"],
    },
    {
        "nombre": "firefox",
        "titulo": "Firefox",
        "familia": "firefox",
        "soportado": False,  # Playwright no se engancha a un Firefox normal
        "ejecutables": ["/usr/bin/firefox", "/snap/bin/firefox"],
        "perfiles": [
            CASA / "snap/firefox/common/.mozilla/firefox",
            CASA / ".mozilla/firefox",
            CASA / ".var/app/org.mozilla.firefox/.mozilla/firefox",
        ],
    },
]

#: Orden de preferencia para el modo «auto».
PREFERENCIA = ["opera-gx", "chrome", "chromium", "brave", "edge", "vivaldi",
               "opera"]


def _PrimerEjecutable(Rutas):
    for Ruta in Rutas:
        if shutil.which(Ruta) or Path(Ruta).exists():
            return str(Ruta)
    return ""


def _Perfiles(Rutas, Familia):
    """Perfiles válidos (con datos de sesión) de un navegador."""
    Encontrados = []
    for Ruta in Rutas:
        Ruta = Path(Ruta)
        if not Ruta.is_dir():
            continue
        if Familia == "firefox":
            # Un perfil de Firefox guarda las cookies en cookies.sqlite.
            for Perfil in Ruta.glob("*/cookies.sqlite"):
                Encontrados.append(str(Perfil.parent))
        else:
            # Chromium: carpeta «Default» dentro del user-data-dir.
            if (Ruta / "Default").is_dir() or (Ruta / "Local State").exists():
                Encontrados.append(str(Ruta))
    return Encontrados


def Detectar():
    """Navegadores instalados con perfil, listos para elegir."""
    Detectados = []
    for Definicion in CATALOGO:
        Ejecutable = _PrimerEjecutable(Definicion["ejecutables"])
        if not Ejecutable:
            continue
        Perfiles = _Perfiles(Definicion["perfiles"], Definicion["familia"])
        if not Perfiles:
            continue
        Detectados.append({
            "nombre": Definicion["nombre"],
            "titulo": Definicion["titulo"],
            "familia": Definicion["familia"],
            "soportado": Definicion["soportado"],
            "ejecutable": Ejecutable,
            "perfiles": Perfiles,
            "perfil": Perfiles[0],
        })
    return Detectados


def Buscar(Nombre):
    """Navegador por nombre (``opera-gx``) o por título (``Opera GX``)."""
    Clave = (Nombre or "").strip().lower()
    if not Clave:
        return None
    for Navegador in Detectar():
        if Clave in (Navegador["nombre"], Navegador["titulo"].lower()):
            return Navegador
    return None


def ElegirAuto():
    """Primer navegador soportado por CDP, según preferencia."""
    Detectados = {N["nombre"]: N for N in Detectar() if N["soportado"]}
    for Nombre in PREFERENCIA:
        if Nombre in Detectados:
            return Detectados[Nombre]
    return None


def Etiquetas():
    """Opciones para la interfaz: [(texto, valor), ...]."""
    Opciones = [("Propio de Venus", ""), ("Automático", "auto")]
    for Navegador in Detectar():
        Texto = Navegador["titulo"]
        if not Navegador["soportado"]:
            Texto += " (sin CDP)"
        Opciones.append((Texto, Navegador["nombre"]))
    return Opciones
