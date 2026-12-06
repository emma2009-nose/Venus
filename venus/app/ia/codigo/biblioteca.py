"""Biblioteca de prompts incluida con Venus.

Los prompts viven en ia/prompts/ y se componen por capas:

    comun/reglas_base.txt
    modos/<modo>.txt
    roles/<rol>.txt
    herramientas/... (visión, ratón, terminal, ayuda)
    manuales/...     (solo modo generación)
    terminal/...     (guía de comandos por sistema operativo)
    archivo/...      (prompts antiguos, solo de referencia)

Los «activables» (resumir, explicar, inglés, razonamiento) viven en la raíz
de ia/prompts/ porque los lee prompt_especial.py y prompt_ingles.py.

El modo web no admite mensajes con rol system: `ReglasWeb()` y `CierreWeb()`
dan el envoltorio que se pega dentro del mismo mensaje.

La biblioteca NO escribe nada por su cuenta: `Sistema()` devuelve el texto
que el orquestador envía como mensaje de sistema cuando la IA del usuario no
tiene prompts propios. Para copiarla a las carpetas de ~/.venus/ias/ existe
`InstalarEnCarpetas()`, que se puede ejecutar a mano:

    python -m ia.codigo.biblioteca

Así el usuario puede editar sus prompts en la ventana de IAs sin perder el
origen, y la app nunca pisa lo que él haya escrito (salvo Sobrescribir=True).
"""
import re
import unicodedata
from pathlib import Path

Ruta = Path(__file__).resolve().parent.parent / "prompts"

Modos = ("normal", "profesor", "generacion", "generar", "venus")

# Nombre del archivo de cada modo (el pipeline usa "generacion").
ArchivosModo = {
    "normal": "normal.txt",
    "profesor": "profesor.txt",
    "generacion": "generar.txt",
    "generar": "generar.txt",
    "venus": "venus.txt",
}
Familias = ("universal", "red", "blue")

# Palabras que deciden la familia de un manual (el router es código, no prompt).
_Senales = {
    "red": (
        "pentest", "pentesting", "red team", "redteam", "explotacion",
        "explotar", "exploit", "metasploit", "nmap", "sqlmap", "hydra",
        "burp", "ffuf", "gobuster", "hashcat", "responder", "pivoting",
        "pivoteo", "post-explotacion", "reconocimiento", "payload",
        "cracking", "evil twin", "kerberoast", "bloodhound", "mimikatz",
    ),
    "blue": (
        "blue team", "blueteam", "defensa", "deteccion", "siem", "wazuh",
        "suricata", "zeek", "snort", "sysmon", "velociraptor", "dfir",
        "forense", "threat hunting", "hardening", "incidente", "mitre",
        "att&ck", "osquery", "auditd", "fail2ban",
    ),
}


def _Normalizar(Texto):
    Texto = unicodedata.normalize("NFKD", Texto or "")
    Texto = "".join(C for C in Texto if not unicodedata.combining(C))
    return Texto.lower()


def Leer(*Partes):
    """Texto de ia/prompts/<Partes...>; vacío si no existe."""
    Ruta_ = Ruta.joinpath(*Partes)
    try:
        return Ruta_.read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def Existe(*Partes):
    return Ruta.joinpath(*Partes).is_file()


def _leerVariante(Carpeta, Nombre, Variante):
    """Carga Nombre.<variante>.txt y, si no existe, Nombre.txt."""
    if Variante:
        Texto = Leer(Carpeta, f"{Nombre}.{Variante}.txt")
        if Texto:
            return Texto
    return Leer(Carpeta, f"{Nombre}.txt")


def ReglasBase(Variante="completa"):
    return _leerVariante("comun", "reglas_base", Variante)


def PromptRol(Rol, Variante="completa"):
    return _leerVariante("roles", Rol, Variante)


def PromptModo(Modo, Variante="completa"):
    Nombre = ArchivosModo.get(Modo or "")
    if not Nombre:
        return ""
    return _leerVariante("modos", Nombre[:-4], Variante)


def PromptHerramienta(Nombre, Variante="completa"):
    return _leerVariante("herramientas", Nombre, Variante)


def PromptCodigo(Variante="completa"):
    """Contrato de generación/validación de código (mini, corta o completa)."""
    return _leerVariante("herramientas", "EscribirCodigo", Variante)


def PromptAgenteTerminal(Variante="completa"):
    """Contrato del agente que ejecuta comandos en la terminal."""
    return _leerVariante("herramientas", "agente_terminal", Variante)


def PromptPermisoTerminal(Permiso, Variante="completa"):
    """Capa de permisos de la terminal: lectura, escritura o completo."""
    Nombre = {
        "lectura": "terminal_lectura",
        "escritura": "terminal_escritura",
        "completo": "terminal_completo",
    }.get(str(Permiso or "").lower())
    if not Nombre:
        return ""
    return _leerVariante("herramientas", Nombre, Variante)


def ReglasWeb(Variante="completa"):
    """Envoltorio de reglas para el modo web.

    En la web no se puede mandar un mensaje con rol ``system``: el puente pega
    un único texto en el cuadro de la página. Sin marca explícita el modelo
    lee las reglas como si las dijera el usuario, así que van dentro del
    mensaje, delimitadas.
    """
    return _leerVariante("comun", "reglas_web", Variante)


def CierreWeb():
    """Recordatorio final del mensaje pegado en el modo web."""
    return Leer("comun", "reglas_web_cierre.txt")


def FamiliaPorSenales(Texto):
    """Familia por palabras clave completas; None si no hay señales.

    Se compara por palabra/frase completa para no confundir «efectiva» con
    «cti» ni «pedro» con «edr».
    """
    T = _Normalizar(Texto)
    Puntos = {}
    for Familia, Palabras in _Senales.items():
        Puntos[Familia] = sum(
            1 for P in Palabras
            if re.search(rf"(?<!\w){re.escape(P)}(?!\w)", T))
    if Puntos["red"] == Puntos["blue"] == 0:
        return None
    if Puntos["red"] == Puntos["blue"]:
        return None
    return "red" if Puntos["red"] > Puntos["blue"] else "blue"


def FamiliaDe(Texto):
    """Familia de manual para una petición (universal si no hay señales)."""
    return FamiliaPorSenales(Texto) or "universal"


def Manual(Familia, Variante="completa"):
    """Módulo de la familia + núcleo (solo red/blue)."""
    Familia = Familia if Familia in Familias else "universal"
    if Familia == "universal":
        return _leerVariante("manuales", "universal", Variante)
    Nombre = "redTeam" if Familia == "red" else "blueTeam"
    Modulo = _leerVariante("manuales", Nombre, Variante)
    if Variante != "corta":
        # Las versiones completas ya traen sus propias reglas de rigor.
        return Modulo
    Nucleo = _leerVariante("manuales", "nucleo", Variante)
    return Modulo + "\n\n[NÚCLEO RED/BLUE]\n" + Nucleo


def Auditor(Familia, Variante="completa"):
    """Auditor de la familia: lo usa R en el modo generación."""
    if Familia == "red":
        return _leerVariante("manuales", "auditor_red", Variante)
    if Familia == "blue":
        return _leerVariante("manuales", "auditor_blue", Variante)
    return ""


def Capa(Rol, Modo=None, Familia=None, ConRol=True, Variante="completa"):
    """Capas de la biblioteca: base + modo + rol + familia.

    ConRol=False se usa cuando la IA ya tiene instalado su prompt de rol.
    El modo no se añade a R1/R2/C: su rol ya dice qué hacer en la revisión
    y así el prompt fijo no crece.
    """
    Partes = [ReglasBase(Variante)]
    if Modo in Modos and Rol not in ("R1", "R2", "C"):
        Partes.append(PromptModo(Modo, Variante))
    if ConRol:
        Partes.append(PromptRol(Rol, Variante))
    if Modo in ("generar", "generacion") and Familia in Familias:
        if Rol in ("R1", "R2"):
            Partes.append(Auditor(Familia, Variante))
        elif Rol in ("P", "C"):
            Partes.append(Manual(Familia, Variante))
    return "\n\n".join(P for P in Partes if P).strip()


def Sistema(Rol, Modo=None, Familia=None, Variante="completa"):
    """Prompt de sistema completo para una llamada."""
    return Capa(Rol, Modo, Familia, ConRol=True, Variante=Variante)


def _Huella(Texto):
    """Normaliza espacios para comparar prompts sin ruido de formato."""
    return " ".join((Texto or "").split())


def EsPromptBiblioteca(Texto, Rol=None):
    """True si el prompt instalado es una copia de fábrica.

    Se comparan también versiones con solo cambios de espacios/saltos de
    línea; un prompt realmente editado por el usuario se respeta.
    """
    Texto = _Huella(Texto)
    if not Texto:
        return False
    Candidatos = (Rol,) if Rol else ("P", "R1", "R2", "C")
    for Clave in Candidatos:
        for Variante in ("completa", "corta"):
            if Texto == _Huella(PromptRol(Clave, Variante)):
                return True
    return False


def SistemaAgente(Variante="completa"):
    """Prompt del agente de escritorio (visión + ratón + terminal).

    El manual largo (herramientas/habilidades.txt) solo entra en la variante
    completa: son ~2.4k tokens y en las cortas no cabe en el presupuesto
    (el modo venus ya trae lo esencial).
    """
    Partes = [PromptModo("venus", Variante)]
    if Variante == "completa":
        Partes.append(PromptHerramienta("habilidades", Variante))
    Partes.append(PromptHerramienta("agente", Variante))
    return "\n\n".join(P for P in Partes if P).strip()


def Version():
    return Leer("version.txt") or "1"


def _CarpetaPrompts(IdIA):
    from .proveedores import RutaPrompts
    return RutaPrompts(IdIA)


def InstalarEnCarpetas(Sobrescribir=False):
    """Copia los prompts de la biblioteca a ~/.venus/ias/<id>/prompts/.

    No toca una carpeta que ya tenga prompts, salvo Sobrescribir=True.
    Devuelve la lista de ids instalados.
    """
    from .proveedores import Ids, Roles
    Instalados = []
    for IdIA in Ids:
        Rol = Roles[IdIA]["clave"]
        if Rol not in ("P", "R1", "R2", "C"):
            continue
        Destino = _CarpetaPrompts(IdIA)
        Objetivo = Destino / "prompt_1.txt"
        try:
            Destino.mkdir(parents=True, exist_ok=True)
            if Objetivo.is_file() and Objetivo.read_text(encoding="utf-8").strip():
                if not Sobrescribir:
                    continue
            Texto = PromptRol(Rol)
            if not Texto:
                continue
            Objetivo.write_text(Texto + "\n", encoding="utf-8")
            Instalados.append(IdIA)
        except OSError:
            continue
    return Instalados


if __name__ == "__main__":
    import sys
    Sobrescribir = "--sobrescribir" in sys.argv
    print("Instalados:", InstalarEnCarpetas(Sobrescribir))
