"""Contrato de acciones: de la respuesta cruda del modelo al dict de acción.

El JSON es el formato preferente, no el único. Las IA por web (ChatGPT,
DeepSeek, Claude…) contestan a veces con el JSON pedido y a veces en prosa:
aquí se intenta rescatar la acción sin gastar otra llamada, y se distingue

- "la prosa ES la respuesta" (se acepta tal cual, sin reparación), de
- "la prosa ANUNCIA una acción" (merece una sola ronda de reparación).

Los marcadores de texto son la alternativa al JSON cuando la web no obedece:

    TERMINAL: ls -la ~/Descargas
    FOTO: pedir

Para un comando que contenga comillas, «__», «*», saltos de línea o barras
invertidas se prefiere el marcador con bloque de código:

    (-Venus)
    ```bash
    cat > __init__.py <<'EOF'
    ...
    EOF
    ```
    (Venus-)

El bloque preserva los caracteres literales y evita que el render Markdown de
la web convierta los guiones bajos en negritas.
"""
from __future__ import annotations

import json
import re

#: Una línea que pide ejecutar un comando (alternativa simple al JSON).
_TERMINAL_LINEA = re.compile(r"TERMINAL\s*:\s*(.+)$", re.IGNORECASE)
#: Una línea que pide la captura de pantalla.
_FOTO_LINEA = re.compile(r"FOTO\s*:\s*(?:pedir|s[ií]|yes)$", re.IGNORECASE)
#: Comando explícito: la IA decide cuándo pedir pantalla/ratón.
_PERMISO_LINEA = re.compile(r"^pedir\s*:\s*permiso$", re.IGNORECASE)
#: Marcador clásico de Venus: (-Venus)comando(Venus-).
_MARCADOR_VENUS = re.compile(r"\(-Venus\)(.*?)\(Venus-\)", re.DOTALL)
#: Línea de shell suelta.
_LINEA_SHELL = re.compile(r"^[ \t]*\$[ \t]+\S", re.MULTILINE)
#: Anuncios en primera persona: "voy a…", "procedo…", "ejecutaré…".
_ANUNCIO = re.compile(
    r"\b(voy a|procedo|ahora (?:abro|ejecuto|lanzo|hago)|d[eé]jame|"
    r"ejecutar[eé]|abrir[eé]|lanzo|intentando)\b",
    re.IGNORECASE)
#: Cerca de bloque de código con etiqueta json.
_CERCA = re.compile(r"^[ \t]*```(?:json)?[ \t]*\n(.*?)\n[ \t]*```[ \t]*$",
                    re.DOTALL | re.IGNORECASE)
#: Cerca de bloque de código con cualquier lenguaje (bash, sh, powershell…).
_CERCA_COMANDO = re.compile(
    r"^[ \t]*(`{3,}|~{3,})[ \t]*[A-Za-z0-9_+.-]*[ \t]*\n"
    r"(.*?)\n[ \t]*\1[ \t]*$",
    re.DOTALL)
#: Bloque de código aunque tenga cabecera/ruido de la web alrededor
#: (DeepSeek añade «bash», «Copy» y «Download» antes del <pre>).
_BLOQUE_COMANDO = re.compile(
    r"(`{3,}|~{3,})[ \t]*[A-Za-z0-9_+.-]*[ \t]*\n"
    r"(.*?)\n[ \t]*\1",
    re.DOTALL)
#: Comienza un JSON de acción (aunque esté mal escapado).
_JSON_ACCION = re.compile(r'"accion"\s*:', re.IGNORECASE)
#: Coma final antes de cierre: el error de JSON más común.
_COMA_FINAL = re.compile(r",(\s*[}\]])")

_MAX_Busqueda = 50  # llaves que se prueban antes de rendirse

def _Reparar(Texto):
    """Arreglos locales baratos: comas finales y comillas simples."""
    Arreglado = _COMA_FINAL.sub(r"\1", Texto)
    if "'" in Arreglado and '"' not in Arreglado:
        Arreglado = Arreglado.replace("'", '"')
    return Arreglado


def _Dict(Datos):
    """Solo vale un objeto con «accion»; el resto es ruido."""
    if isinstance(Datos, dict) and str(Datos.get("accion") or "").strip():
        return Datos
    return None


def _Candidatos(Texto):
    """Trozos del texto donde puede vivir el JSON, de más a menos limpio."""
    Base = (Texto or "").strip()
    if not Base:
        return []
    Trozos = [Base]
    Cerca = _CERCA.search(Base)
    if Cerca:
        Trozos.append(Cerca.group(1).strip())
    return Trozos


def ExtraerJson(Texto):
    """Primer objeto JSON de acción que aparezca en el texto, o None.

    Cascada sin llamar al modelo: JSON exacto, bloque ```json```, objeto
    incrustado en prosa, y una reparación local (comas finales, comillas
    simples). Es la misma puerta para todos los proveedores.
    """
    for Base in _Candidatos(Texto):
        for Variante in (Base, Base.replace("\\'", "'")):
            try:
                Datos = _Dict(json.loads(Variante))
            except (TypeError, ValueError):
                Datos = None
            if Datos is not None:
                return Datos
            Vistos = 0
            for Indice, Caracter in enumerate(Variante):
                if Caracter != "{":
                    continue
                Vistos += 1
                if Vistos > _MAX_Busqueda:
                    break
                for Trozo in (Variante[Indice:], _Reparar(Variante[Indice:])):
                    for Decoder in (json.JSONDecoder(),
                                    json.JSONDecoder(strict=False)):
                        try:
                            Datos, _ = Decoder.raw_decode(Trozo)
                        except ValueError:
                            continue
                        Datos = _Dict(Datos)
                        if Datos is not None:
                            return Datos
    return None


def DesenvolverComando(Texto):
    """Devuelve el comando limpio que hay dentro de un bloque de código.

    Acepta el bloque como único contenido o con texto extra alrededor: la web
    añade cabeceras como «bash», «Copy» y «Download» antes del <pre>. En ese
    caso se queda solo con el interior de la cerca. Si no hay cerca, quita
    unas comillas invertidas que envuelvan todo el texto.
    """
    Texto = (Texto or "").strip()
    if not Texto:
        return ""
    Cerca = _CERCA_COMANDO.fullmatch(Texto)
    if Cerca:
        return Cerca.group(2).strip()
    Bloque = _BLOQUE_COMANDO.search(Texto)
    if Bloque:
        return Bloque.group(2).strip()
    if (len(Texto) >= 2 and Texto.startswith("`") and Texto.endswith("`")
            and Texto.count("`") == 2):
        return Texto[1:-1].strip()
    return Texto


def ComandoDeMarcador(Texto):
    """Comando de un marcador ``(-Venus)...(Venus-)``, ya sin cerca externa.

    No acepta prosa suelta: el marcador debe ser explícito. Devuelve "" si no
    hay marcador o si está vacío.
    """
    Coincidencia = _MARCADOR_VENUS.search(Texto or "")
    if not Coincidencia:
        return ""
    return DesenvolverComando(Coincidencia.group(1))


def ComandoExplicito(Texto):
    """Comando de un marcador que ocupa TODA la respuesta.

    Se usa para dar prioridad al marcador sobre el JSON: un comando puede
    contener por dentro un texto que parezca JSON y no debe confundirse con
    una acción. Si hay prosa alrededor, no es explícito y devuelve "".
    """
    Base = (Texto or "").strip()
    if not (Base.startswith("(-Venus)") and Base.endswith("(Venus-)")):
        # Un bloque de código puede envolver TODO el marcador. No se busca un
        # bloque interno: ahí estaría el comando, no el marcador.
        Cerca = _CERCA_COMANDO.fullmatch(Base)
        if not Cerca:
            return ""
        Base = Cerca.group(2).strip()
    if not (Base.startswith("(-Venus)") and Base.endswith("(Venus-)")):
        return ""
    return ComandoDeMarcador(Base)


def PareceAccionJSON(Texto):
    """True si el texto intenta ser un JSON de acción aunque sea inválido."""
    return bool(_JSON_ACCION.search(Texto or ""))


def _Lineas(Texto):
    return [Linea.strip() for Linea in (Texto or "").splitlines()
            if Linea.strip()]


def AccionDeTexto(Texto):
    """Acción a partir de marcadores de texto, sin pasar por JSON.

    Es estricto a propósito: solo se acepta cuando la respuesta es
    *únicamente* el marcador (una o tres líneas como mucho). Así no se
    ejecuta un «TERMINAL: …» que aparezca como ejemplo dentro de una prosa.
    """
    Lineas = _Lineas(Texto)
    if not Lineas or len(Lineas) > 3:
        return None
    Comandos = []
    PideFoto = False
    for Linea in Lineas:
        Coincidencia = _TERMINAL_LINEA.fullmatch(Linea)
        if Coincidencia:
            Comando = Coincidencia.group(1).strip().strip("`").strip()
            if Comando:
                Comandos.append(Comando)
            continue
        if _FOTO_LINEA.fullmatch(Linea):
            PideFoto = True
            continue
        if _PERMISO_LINEA.fullmatch(Linea):
            return {"accion": "solicitar_permiso"}
        return None  # hay texto de más: no es un marcador puro
    if Comandos:
        if len(Comandos) > 1:
            return None  # varios comandos sueltos: ambigüedad, no se ejecuta
        return {"accion": "terminal", "comando": Comandos[0]}
    if PideFoto:
        return {"accion": "pedir_vision"}
    return None


def EsPermiso(Texto):
    """True solo si la respuesta pide permiso de forma explícita."""
    Datos = ExtraerJson(Texto) or AccionDeTexto(Texto)
    return bool(Datos and str(Datos.get("accion", "")).lower()
                in ("solicitar_permiso", "pedir_vision"))


def PareceAccion(Texto):
    """True si la prosa *anuncia* una acción en vez de responder.

    Se usa para decidir si merece la pena una ronda de reparación. Ante la
    duda responde False: aceptar la prosa es más barato que otra llamada.
    """
    Texto = (Texto or "").strip()
    if not Texto:
        return False
    if _MARCADOR_VENUS.search(Texto) or _LINEA_SHELL.search(Texto):
        return True
    if AccionDeTexto(Texto):
        return True
    return bool(_ANUNCIO.search(Texto))


def Resolver(Texto):
    """(Datos, origen) donde origen es ``json``, ``marcador`` o ``prosa``."""
    Datos = ExtraerJson(Texto)
    if Datos is not None:
        return Datos, "json"
    Datos = AccionDeTexto(Texto)
    if Datos is not None:
        return Datos, "marcador"
    return None, "prosa"


def MarcadorATexto(Texto):
    """Convierte un «TERMINAL: cmd» de respuesta única al marcador de Venus.

    El resto del flujo ya sabe ejecutar y auditar ``(-Venus)cmd(Venus-)``;
    así la web tiene una segunda vía cuando no obedece el JSON.
    """
    Datos = AccionDeTexto(Texto)
    if not Datos or Datos.get("accion") != "terminal":
        return Texto
    return f"(-Venus){Datos['comando']}(Venus-)"


def TieneBloqueCodigo(Texto):
    """True si el texto trae una cerca de código (``` o ~~~).

    La web debe devolver los comandos dentro de una cerca: el render Markdown
    puede borrar «__» y la indentación si el comando va en texto plano.
    """
    Base = Texto or ""
    return "```" in Base or "~~~" in Base


def AccionTieneTerminal(Datos):
    """True si la acción (o alguna de sus subacciones) es de terminal."""
    if not isinstance(Datos, dict):
        return False
    Accion = str(Datos.get("accion", "")).lower()
    if Accion == "terminal":
        return True
    if Accion == "actuar":
        Acciones = Datos.get("acciones")
        return isinstance(Acciones, list) and any(
            isinstance(Elemento, dict)
            and str(Elemento.get("tipo", "")).lower() == "terminal"
            for Elemento in Acciones)
    return False


def MarcadoresWebSinBloque(Texto):
    """True si hay un marcador de comando web sin bloque de código.

    La comprobación es deliberadamente estricta: si falta la cerca, Venus no
    sabe qué guiones bajos o espacios borró el render de la web. No se debe
    ejecutar ese comando; se pide de nuevo en bloque de código.
    """
    Base = MarcadorATexto(Texto or "")
    for Coincidencia in _MARCADOR_VENUS.finditer(Base):
        Contenido = Coincidencia.group(1) or ""
        if not TieneBloqueCodigo(Contenido):
            return True
    return False
