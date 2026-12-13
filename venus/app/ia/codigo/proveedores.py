import json
import logging
import os
import re
import unicodedata
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

Roles = {
    1: {
        "clave": "C",
        "nombre": "Amy",
        "descripcion": "Contexto / memoria / unificadora",
    },
    2: {
        "clave": "R1",
        "nombre": "Lost",
        "descripcion": "Revisora 1 / filtro / reglas",
    },
    3: {
        "clave": "R2",
        "nombre": "Vape",
        "descripcion": "Revisora 2 / filtro / reglas",
    },
    4: {
        "clave": "P",
        "nombre": "Venus",
        "descripcion": "Principal / integradora final (la que te responde)",
    },
    5: {
        "clave": "P2",
        "nombre": "Venus 2",
        "descripcion": "IA adicional 2 (no aparece en el mapa)",
    },
    6: {
        "clave": "P3",
        "nombre": "Venus 3",
        "descripcion": "IA adicional 3 (no aparece en el mapa)",
    },
    7: {
        "clave": "P4",
        "nombre": "Venus 4",
        "descripcion": "IA adicional 4 (no aparece en el mapa)",
    },
}

Ids = (1, 2, 3, 4, 5, 6, 7)
IdsObligatorios = (1, 2, 4)
MaximoCuaderno = 200_000
Leeme = """CARPETAS DE LAS 4 IAs
=====================

Cada IA de Venus tiene su carpeta, sus prompts y su cuaderno:

  1/  C   Amy  (Contexto / memoria / unificadora)
  2/  R1  Lost (Revisora 1)
  3/  R2  Vape (Revisora 2; OPCIONAL: si no la configuras, revisa solo Lost)
  4/  P   Venus (Principal; la que te responde)
  5/  P2  Venus 2 (IA adicional 2; no aparece en el mapa)
  6/  P3  Venus 3 (IA adicional 3; no aparece en el mapa)
  7/  P4  Venus 4 (IA adicional 4; no aparece en el mapa)

Dentro de cada carpeta:

  config.json     copia de la config del modo activo (no hace falta editarlo)
  prompts/
    prompt_1.txt  primer prompt de esa IA (vacío por defecto)
    prompt_2.txt  segundo prompt; se alterna con el primero
  cuaderno.md     cuaderno personal. La app anota el trabajo de la IA y tú
                  también puedes escribir tus notas.

La app lee los archivos de prompts/. Si una IA no tiene ninguno, usa la
biblioteca incluida (ia/prompts/): reglas base + modo + rol. En cuanto tú
escribas un prompt propio, el tuyo manda y la biblioteca no se añade.

PROMPTS Y PRESUPUESTO
Cada prompt tiene versión corta (para IA local y API gratuita) y completa
(para API de pago). La app arma el prompt por capas, cuenta los tokens y
recorta lo de menor prioridad para no pasar el tope del nivel:
local8 800 · local16 1800 · apiGratis 12000 · apiPago 32000.

El nivel se detecta solo, por IA:
  - local: local16 si el equipo tiene 13 GB de RAM o más; si no, local8.
  - API de pago conocida (DeepSeek, OpenAI, Anthropic, Mistral, Google…):
    apiPago.
  - cualquier otra API (Groq, OpenRouter…): apiGratis.
Puedes forzarlo por IA añadiendo "nivel" a su config.json
(auto / local8 / local16 / apiGratis / apiPago) o para todo el proceso con la
variable VENUS_NIVEL.
En modo Venus/generación se carga el núcleo y un solo bloque (la familia del
manual); R y C solo reciben el artefacto y lo que tienen que revisar.

El cuaderno de cada IA se incluye como contexto en el trabajo de las demás
(solo lectura), para que puedan compartir lo que han aprendido. Cada IA ve el
suyo como [TU CUADERNO] y los demás como [CUADERNO DE R1], etc.

PASOS QUE RECIBE CADA IA
------------------------
El orquestador envía un mensaje con etiquetas como [PASO: BORRADOR] y los
datos del paso ([PETICIÓN DEL USUARIO], [BORRADOR], [REVISION_R1], ...).
Tu prompt debe explicar qué hacer en cada paso.

Modo Venus (pipeline P/R1/R2/C):
  P       PLAN -> BORRADOR -> AMPLIAR (en paralelo con R) -> ENTREGAR
  C       CONSULTA (duda de P), VERIFICAR_1
  R1/R2   REVISION_1 (en paralelo, sin verse entre ellos)
  El agente de escritorio usa las mismas IAs: pide ayuda con "pedir_ayuda"
  y sigue trabajando; R y C discuten y devuelven un bloque AYUDA.

Modo Generación (una sola vuelta: P -> R -> C -> P -> usuario):
  P       BORRADOR -> ENTREGAR
  R1/R2   REVISION_1 (en paralelo, sin verse entre ellos)
  C       VERIFICAR_1

Modo Normal:
  Venus   NORMAL_RESPUESTA (solo Venus; con Inglés lleva [IDIOMA: INGLÉS]).

Modo Profesor:
  P PROFE_BASE -> R1/R2 PROFE_REVISION -> C PROFE_REVISAR ->
  P PROFE_ENTREGAR. Los datos llevan [IDIOMA: ESPAÑOL] o, con el botón
  Inglés, [IDIOMA: INGLÉS]. En PROFE_ENTREGAR, P recibe su explicación
  original [EXPLICACION_PROFE], lo que C validó [EXPLICACION_REVISADA] y las
  revisiones [REVISION_R1]/[REVISION_R2].

El usuario solo habla con Venus (P); Amy (C), Lost (R1) y Vape (R2)
trabajan por detrás.

Amy, Lost y Venus son obligatorias para poder usar el chat. Vape es opcional: si su
carpeta no tiene proveedor/clave/modelo, el pipeline revisa solo con R1.

IA LOCAL (OLLAMA, LM STUDIO, LLAMA.CPP...)
------------------------------------------
Cada slot puede ser "API" (remota) o "IA local". En la ventana de IAs elige
el modo del slot:
  API       -> URL, clave y modelo de un proveedor compatible con OpenAI.
  IA local  -> se configura con http://localhost:11434/v1 y la clave "ollama"
               (Ollama). Si usas otro servidor local (LM Studio, llama.cpp,
               LocalAI...), cambia la URL a la suya; "Ver modelos" prueba
               /api/tags y /v1/models.

Los slots son independientes: puedes tener C y P con una API y R1 con una IA
local, y trabajarán juntos en el mismo pipeline. A las IA locales no se les
manda el campo "thinking" de DeepSeek.

MODOS (PERFILES)
----------------
Un modo guarda las 4 configuraciones (APIs y modelos), no los prompts ni los
cuadernos. Se cambia desde Ajustes -> "Modo de IAs" o desde la ventana de IAs.

  perfiles/deepseek.json   Amy, Lost y Venus con DeepSeek; Vape vacío.
  perfiles/ollama.json     C qwen2.5:3b, R1 deepseek-r1:1.5b,
                           P deepseek-r1:8b; R2 vacío.
  perfiles/activo.txt      modo que usa Venus ahora.

Puedes añadir modos nuevos y borrar todas las IAs de un modo desde Ajustes
-> Modo de IAs o desde la ventana de IAs:
  "Nuevo perfil"  crea un modo vacío para otro proveedor.
  "Borrar todas las IAs de este modo"  limpia solo las APIs y modelos del
  modo activo. No se tocan los prompts, los cuadernos ni los otros modos.

"""


def CarpetaBase():
    """Carpeta raíz de las IAs (se lee en cada llamada para poder probarla)."""
    from venus import config
    return Path(config.DirIAs)


def CarpetaIA(IdIA):
    return CarpetaBase() / str(IdIA)


def RutaConfig(IdIA):
    return CarpetaIA(IdIA) / "config.json"


def RutaPrompts(IdIA):
    return CarpetaIA(IdIA) / "prompts"


def RutaCuaderno(IdIA):
    return CarpetaIA(IdIA) / "cuaderno.md"


def EtiquetaRol(IdIA):
    Rol = Roles[IdIA]
    return f'{Rol["clave"]} · {Rol["nombre"]} ({Rol["descripcion"]})'


@dataclass
class Proveedor:
    Id: int
    Rol: str
    Nombre: str
    Alias: str = ""
    BaseUrl: str = ""
    ApiKey: str = ""
    Modelo: str = ""
    BaseUrlRespaldo: str = ""
    ApiKeyRespaldo: str = ""
    ModeloRespaldo: str = ""
    Habilitada: bool = True
    MaxTokens: int = 8000
    Temperatura: float = 0.2
    Razonamiento: str = "auto"
    Tipo: str = "api"
    Modo: str = "auto"
    Nivel: str = "auto"
    Conductor: str = "local"
    TimeoutWeb: int = 180
    SitioWeb: str = ""
    NavegadorWeb: str = ""
    ChatWeb: str = ""
    Vision: str = "auto"

    def Lista(self):
        """True si tiene lo mínimo para llamar a la API o a la web."""
        if self.Tipo == "web":
            return bool((self.SitioWeb or self.BaseUrl).strip())
        return bool(self.BaseUrl.strip() and self.ApiKey.strip() and self.Modelo.strip())


def _Defecto(IdIA):
    Rol = Roles[IdIA]
    return {
        "rol": Rol["clave"],
        "alias": "",
        "base_url": "",
        "api_key": "",
        "modelo": "",
        "base_url_respaldo": "",
        "api_key_respaldo": "",
        "modelo_respaldo": "",
        "habilitada": True,
        "max_tokens": 8000,
        "temperatura": 0.2,
        "razonamiento": "auto",
        "tipo": "api",
        "modo": "auto",
        "nivel": "auto",
        "conductor": "local",
        "timeout_web": 180,
        "sitio_web": "",
        "navegador_web": "",
        "chat_web": "",
    }


def _LeerJson(Ruta):
    try:
        with open(Ruta, "r", encoding="utf-8") as F:
            Datos = json.load(F)
        return Datos if isinstance(Datos, dict) else {}
    except (OSError, ValueError):
        return {}


def _EscribirJson(Ruta, Datos):
    Ruta.parent.mkdir(parents=True, exist_ok=True)
    Temporal = Ruta.with_suffix(Ruta.suffix + ".tmp")
    try:
        os.unlink(Temporal)
    except FileNotFoundError:
        pass
    # El temporal nace ya con 0600: no hay ventana legible por otros.
    Descriptor = os.open(Temporal, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(Descriptor, "w", encoding="utf-8") as F:
        json.dump(Datos, F, ensure_ascii=False, indent=2)
        F.write("\n")
    os.replace(Temporal, Ruta)
    try:
        os.chmod(Ruta, 0o600)
    except OSError:
        pass


def CrearEstructura(IdIA):
    """Crea la carpeta, los 2 prompts vacíos y el cuaderno si no existen."""
    Rol = Roles[IdIA]
    Carpeta = CarpetaIA(IdIA)
    (Carpeta / "prompts").mkdir(parents=True, exist_ok=True)

    for Nombre in ("prompt_1.txt", "prompt_2.txt"):
        Ruta = Carpeta / "prompts" / Nombre
        if not Ruta.exists():
            Ruta.write_text("", encoding="utf-8")

    Cuaderno = RutaCuaderno(IdIA)
    if not Cuaderno.exists():
        Cuaderno.write_text(
            f"# Cuaderno de {Rol['clave']} — {Rol['nombre']} ({Rol['descripcion']})\n\n"
            "Aquí la app anota el trabajo de esta IA. También puedes escribir tus notas.\n",
            encoding="utf-8",
        )

    RutaLeeme = CarpetaBase() / "LEEME.txt"
    if not RutaLeeme.exists():
        RutaLeeme.parent.mkdir(parents=True, exist_ok=True)
        RutaLeeme.write_text(Leeme, encoding="utf-8")


def CrearTodas():
    for IdIA in Ids:
        CrearEstructura(IdIA)


def CarpetaPerfiles():
    return CarpetaBase() / "perfiles"


def RutaPerfil(Nombre):
    return CarpetaPerfiles() / f"{Nombre}.json"


def RutaPerfilActivo():
    return CarpetaPerfiles() / "activo.txt"


EtiquetasPerfil = {"deepseek": "DeepSeek", "ollama": "Ollama"}

ModelosOllama = {
    1: "qwen2.5:3b",
    2: "deepseek-r1:1.5b",
    3: "",
    4: "deepseek-r1:8b",
    5: "",
    6: "",
    7: "",
}


def _ConfigVacia():
    return {
        "base_url": "", "api_key": "", "modelo": "",
        "razonamiento": "auto", "tipo": "api",
        "habilitada": True, "max_tokens": 8000,
        "conductor": "local", "timeout_web": 180, "sitio_web": "",
        "navegador_web": "", "chat_web": "", "vision": "auto",
    }


def _ConfigAOllama(Modelo):
    return {
        "base_url": "http://localhost:11434/v1" if Modelo else "",
        "api_key": "ollama" if Modelo else "",
        "modelo": Modelo or "",
        "razonamiento": "auto",
        "tipo": "local" if Modelo else "api",
        "habilitada": True,
        "max_tokens": 8000,
        "vision": "auto",
    }


def _JsonDeProveedor(Proveedor):
    return {
        "alias": Proveedor.Alias,
        "base_url": Proveedor.BaseUrl,
        "api_key": Proveedor.ApiKey,
        "modelo": Proveedor.Modelo,
        "base_url_respaldo": Proveedor.BaseUrlRespaldo,
        "api_key_respaldo": Proveedor.ApiKeyRespaldo,
        "modelo_respaldo": Proveedor.ModeloRespaldo,
        "razonamiento": Proveedor.Razonamiento,
        "tipo": Proveedor.Tipo,
        "modo": Proveedor.Modo,
        "nivel": Proveedor.Nivel,
        "habilitada": Proveedor.Habilitada,
        "max_tokens": Proveedor.MaxTokens,
        "vision": Proveedor.Vision,
    }


def _ProveedorDesdeDict(IdIA, Datos):
    Rol = Roles[IdIA]
    Datos = Datos if isinstance(Datos, dict) else {}
    Razonamiento = str(Datos.get("razonamiento", "auto")).strip().lower()
    if Razonamiento not in ("off", "on", "auto"):
        Razonamiento = "auto"
    Tipo = str(Datos.get("tipo", "api")).strip().lower()
    if Tipo in ("ollama", "local"):
        Tipo = "local"
    elif Tipo == "web":
        Tipo = "web"
    else:
        Tipo = "api"
    try:
        MaxTokens = int(Datos.get("max_tokens", 8000) or 8000)
    except (TypeError, ValueError):
        MaxTokens = 8000
    try:
        Temperatura = float(Datos.get("temperatura", 0.2))
    except (TypeError, ValueError):
        Temperatura = 0.2
    Temperatura = max(0.0, min(2.0, Temperatura))
    Modo = str(Datos.get("modo", "auto")).strip().lower()
    if Modo not in ("auto", "alto", "medio", "bajo"):
        Modo = "auto"
    Niveles = {"auto": "auto", "local8": "local8", "local16": "local16",
               "apigratis": "apiGratis", "apipago": "apiPago"}
    Nivel = Niveles.get(str(Datos.get("nivel", "auto")).strip().lower(), "auto")
    Conductor = str(Datos.get("conductor", "local")).strip().lower()
    if Conductor not in ("local", "api"):
        Conductor = "local"
    Vision = str(Datos.get("vision", "auto")).strip().lower()
    if Vision not in ("auto", "si", "no"):
        Vision = "auto"
    try:
        TimeoutWeb = int(Datos.get("timeout_web", 180) or 180)
    except (TypeError, ValueError):
        TimeoutWeb = 180
    return Proveedor(
        Id=IdIA,
        Rol=Rol["clave"],
        Nombre=Rol["nombre"],
        Alias=str(Datos.get("alias", "")).strip(),
        BaseUrl=str(Datos.get("base_url", "")).strip(),
        ApiKey=str(Datos.get("api_key", "")).strip(),
        Modelo=str(Datos.get("modelo", "")).strip(),
        BaseUrlRespaldo=str(Datos.get("base_url_respaldo", "")).strip(),
        ApiKeyRespaldo=str(Datos.get("api_key_respaldo", "")).strip(),
        ModeloRespaldo=str(Datos.get("modelo_respaldo", "")).strip(),
        Habilitada=bool(Datos.get("habilitada", True)),
        MaxTokens=MaxTokens,
        Temperatura=Temperatura,
        Razonamiento=Razonamiento,
        Tipo=Tipo,
        Modo=Modo,
        Nivel=Nivel,
        Conductor=Conductor,
        TimeoutWeb=TimeoutWeb,
        SitioWeb=str(Datos.get("sitio_web", "")).strip(),
        NavegadorWeb=str(Datos.get("navegador_web", "")).strip(),
        ChatWeb=str(Datos.get("chat_web", "")).strip(),
        Vision=Vision,
    )


def _LeerConfigLegacy(IdIA):
    """Configuración antigua por slot (solo para migrar al perfil DeepSeek)."""
    Datos = _Defecto(IdIA)
    Datos.update(_LeerJson(RutaConfig(IdIA)))
    return _ProveedorDesdeDict(IdIA, Datos)


def _PerfilDeepSeek():
    Ias = {}
    for IdIA in Ids:
        if IdIA == 3:
            Ias[str(IdIA)] = _ConfigVacia()
        else:
            Ias[str(IdIA)] = _JsonDeProveedor(_LeerConfigLegacy(IdIA))
    return {"nombre": "deepseek", "etiqueta": "DeepSeek", "ias": Ias}


def _PerfilOllama():
    Ias = {str(IdIA): _ConfigAOllama(ModelosOllama[IdIA]) for IdIA in Ids}
    return {"nombre": "ollama", "etiqueta": "Ollama", "ias": Ias}


def AsegurarPerfiles():
    """Crea DeepSeek y Ollama solo la primera vez. Después se pueden borrar."""
    CarpetaPerfiles().mkdir(parents=True, exist_ok=True)
    Marca = CarpetaPerfiles() / ".iniciado"
    if Marca.is_file():
        return
    if not RutaPerfil("deepseek").is_file():
        _EscribirJson(RutaPerfil("deepseek"), _PerfilDeepSeek())
    if not RutaPerfil("ollama").is_file():
        _EscribirJson(RutaPerfil("ollama"), _PerfilOllama())
    if not RutaPerfilActivo().is_file():
        RutaPerfilActivo().write_text("deepseek", encoding="utf-8")
        try:
            os.chmod(RutaPerfilActivo(), 0o600)
        except OSError:
            pass
    try:
        Marca.write_text("1", encoding="utf-8")
    except OSError:
        logging.exception("No se pudo marcar los modos de IAs como creados")


def PerfilesDisponibles():
    AsegurarPerfiles()
    Disponibles = []
    for Ruta in sorted(CarpetaPerfiles().glob("*.json")):
        Nombre = Ruta.stem
        Datos = _LeerJson(Ruta)
        Etiqueta = str(Datos.get("etiqueta")
                       or EtiquetasPerfil.get(Nombre, Nombre.title()))
        Disponibles.append({"nombre": Nombre, "etiqueta": Etiqueta})
    Orden = {"deepseek": 0, "ollama": 1}
    Disponibles.sort(key=lambda P: (Orden.get(P["nombre"], 99), P["nombre"]))
    return Disponibles


def LeerPerfilActivo():
    """Modo activo; si no existe, el primero que quede ("" si no hay ninguno)."""
    AsegurarPerfiles()
    try:
        Nombre = RutaPerfilActivo().read_text(encoding="utf-8").strip()
    except OSError:
        Nombre = ""
    if Nombre and RutaPerfil(Nombre).is_file():
        return Nombre
    Disponibles = PerfilesDisponibles()
    return Disponibles[0]["nombre"] if Disponibles else ""


def EtiquetaPerfilActivo():
    Nombre = LeerPerfilActivo()
    if not Nombre:
        return "ninguno"
    Datos = _LeerJson(RutaPerfil(Nombre))
    return str(Datos.get("etiqueta")
               or EtiquetasPerfil.get(Nombre, Nombre.title()))


def LeerPerfil(Nombre):
    AsegurarPerfiles()
    Datos = _LeerJson(RutaPerfil(Nombre))
    Ias = Datos.get("ias") if isinstance(Datos.get("ias"), dict) else {}
    return {IdIA: _ProveedorDesdeDict(IdIA, Ias.get(str(IdIA), {}))
            for IdIA in Ids}


def RenombrarPerfil(Nombre, Etiqueta):
    """Cambia solo la etiqueta visible de un perfil; conserva su carpeta."""
    Etiqueta = " ".join(str(Etiqueta or "").split()).strip()
    if not Etiqueta or len(Etiqueta) > 48:
        return False
    Ruta = RutaPerfil(Nombre)
    Datos = _LeerJson(Ruta)
    if not Datos:
        return False
    Datos["etiqueta"] = Etiqueta
    try:
        _EscribirJson(Ruta, Datos)
    except OSError:
        return False
    return True


def CambiarPerfil(Nombre):
    AsegurarPerfiles()
    if not RutaPerfil(Nombre).is_file():
        return False
    try:
        RutaPerfilActivo().write_text(Nombre, encoding="utf-8")
        try:
            os.chmod(RutaPerfilActivo(), 0o600)
        except OSError:
            pass
    except OSError:
        logging.exception("No se pudo cambiar el modo de IAs a %s", Nombre)
        return False
    return True


def _SlugPerfil(Texto):
    """Convierte 'OpenRouter' en 'openrouter' (nombre de archivo seguro)."""
    Texto = unicodedata.normalize("NFKD", str(Texto or ""))
    Texto = "".join(C for C in Texto if not unicodedata.combining(C))
    Texto = re.sub(r"[^a-zA-Z0-9]+", "-", Texto).strip("-").lower()
    return Texto[:40]


def CrearPerfil(Etiqueta):
    """Crea un modo nuevo vacío. Devuelve el nombre o None si no es válido."""
    Etiqueta = str(Etiqueta or "").strip()
    Nombre = _SlugPerfil(Etiqueta)
    AsegurarPerfiles()
    if not Nombre or Nombre == "activo" or RutaPerfil(Nombre).is_file():
        return None
    Perfil = {
        "nombre": Nombre,
        "etiqueta": Etiqueta[:40] or Nombre.title(),
        "ias": {str(IdIA): _ConfigVacia() for IdIA in Ids},
    }
    _EscribirJson(RutaPerfil(Nombre), Perfil)
    return Nombre


def BorrarIAsPerfil(Nombre):
    """Borra solo las APIs/modelos de ese modo, no los prompts ni otros modos."""
    AsegurarPerfiles()
    if not RutaPerfil(Nombre).is_file():
        return False
    Perfil = _LeerJson(RutaPerfil(Nombre))
    Perfil["ias"] = {str(IdIA): _ConfigVacia() for IdIA in Ids}
    _EscribirJson(RutaPerfil(Nombre), Perfil)
    if LeerPerfilActivo() == Nombre:
        for IdIA in Ids:
            _EscribirJson(RutaConfig(IdIA), Perfil["ias"][str(IdIA)])
    return True


def BorrarPerfil(Nombre):
    """Borra un modo entero (su archivo). Todos se pueden borrar.

    Si era el activo, pasa a ser el primero que quede (o ninguno).
    No toca prompts ni cuadernos.
    """
    AsegurarPerfiles()
    if not RutaPerfil(Nombre).is_file():
        return False
    EraActivo = LeerPerfilActivo() == Nombre
    try:
        RutaPerfil(Nombre).unlink()
    except OSError:
        logging.exception("No se pudo borrar el modo de IAs %s", Nombre)
        return False
    if EraActivo:
        Quedan = PerfilesDisponibles()
        if Quedan:
            CambiarPerfil(Quedan[0]["nombre"])
        else:
            try:
                RutaPerfilActivo().unlink()
            except OSError:
                pass
    return True


def LeerConfig(IdIA):
    return LeerPerfil(LeerPerfilActivo())[IdIA]


def GuardarConfig(IdIA, BaseUrl=None, ApiKey=None, Modelo=None,
                  Alias=None, BaseUrlRespaldo=None, ApiKeyRespaldo=None,
                  ModeloRespaldo=None, Habilitada=None, MaxTokens=None,
                  Razonamiento=None, Tipo=None, Modo=None, Nivel=None,
                  Temperatura=None, Conductor=None, TimeoutWeb=None,
                  SitioWeb=None, NavegadorWeb=None, ChatWeb=None,
                  Vision=None):
    """Guarda la config en el modo activo. api_key=None conserva la clave."""
    AsegurarPerfiles()
    Nombre = LeerPerfilActivo()
    if not Nombre:
        Nombre = CrearPerfil("Principal") or "principal"
        CambiarPerfil(Nombre)
    Perfil = _LeerJson(RutaPerfil(Nombre))
    Ias = Perfil.get("ias") if isinstance(Perfil.get("ias"), dict) else {}
    Actual = _ProveedorDesdeDict(IdIA, Ias.get(str(IdIA), {}))
    Datos = _Defecto(IdIA)
    Datos["alias"] = Actual.Alias if Alias is None else str(Alias).strip()
    Datos["base_url"] = Actual.BaseUrl if BaseUrl is None else str(BaseUrl).strip()
    Datos["api_key"] = Actual.ApiKey if ApiKey is None else str(ApiKey).strip()
    Datos["modelo"] = Actual.Modelo if Modelo is None else str(Modelo).strip()
    Datos["base_url_respaldo"] = (Actual.BaseUrlRespaldo if BaseUrlRespaldo is None
                                  else str(BaseUrlRespaldo).strip())
    Datos["api_key_respaldo"] = (Actual.ApiKeyRespaldo if ApiKeyRespaldo is None
                                 else str(ApiKeyRespaldo).strip())
    Datos["modelo_respaldo"] = (Actual.ModeloRespaldo if ModeloRespaldo is None
                                else str(ModeloRespaldo).strip())
    Datos["habilitada"] = Actual.Habilitada if Habilitada is None else bool(Habilitada)
    Datos["max_tokens"] = Actual.MaxTokens if MaxTokens is None else int(MaxTokens)
    Datos["temperatura"] = (Actual.Temperatura if Temperatura is None
                            else max(0.0, min(2.0, float(Temperatura))))
    Datos["razonamiento"] = (Actual.Razonamiento if Razonamiento is None
                             else str(Razonamiento).strip().lower())
    if Datos["razonamiento"] not in ("off", "on", "auto"):
        Datos["razonamiento"] = "auto"
    Datos["tipo"] = Actual.Tipo if Tipo is None else str(Tipo).strip().lower()
    if Datos["tipo"] in ("ollama", "local"):
        Datos["tipo"] = "local"
    elif Datos["tipo"] == "web":
        Datos["tipo"] = "web"
    else:
        Datos["tipo"] = "api"
    Datos["modo"] = Actual.Modo if Modo is None else str(Modo).strip().lower()
    if Datos["modo"] not in ("auto", "alto", "medio", "bajo"):
        Datos["modo"] = "auto"
    Niveles = {"auto": "auto", "local8": "local8", "local16": "local16",
               "apigratis": "apiGratis", "apipago": "apiPago"}
    Datos["nivel"] = Niveles.get(
        (Actual.Nivel if Nivel is None else str(Nivel)).strip().lower(), "auto")
    ConductorVal = (Actual.Conductor if Conductor is None
                    else str(Conductor).strip().lower())
    Datos["conductor"] = ConductorVal if ConductorVal in ("local", "api") else "local"
    Datos["sitio_web"] = (Actual.SitioWeb if SitioWeb is None
                          else str(SitioWeb).strip())
    Datos["navegador_web"] = (Actual.NavegadorWeb if NavegadorWeb is None
                              else str(NavegadorWeb).strip())
    Datos["chat_web"] = (Actual.ChatWeb if ChatWeb is None
                         else str(ChatWeb).strip())
    VisionVal = (Actual.Vision if Vision is None
                 else str(Vision).strip().lower())
    Datos["vision"] = VisionVal if VisionVal in ("auto", "si", "no") else "auto"
    if TimeoutWeb is None:
        Datos["timeout_web"] = Actual.TimeoutWeb
    else:
        try:
            Datos["timeout_web"] = int(TimeoutWeb)
        except (TypeError, ValueError):
            Datos["timeout_web"] = 180
    Ias[str(IdIA)] = {
        "alias": Datos["alias"],
        "base_url": Datos["base_url"],
        "api_key": Datos["api_key"],
        "modelo": Datos["modelo"],
        "base_url_respaldo": Datos["base_url_respaldo"],
        "api_key_respaldo": Datos["api_key_respaldo"],
        "modelo_respaldo": Datos["modelo_respaldo"],
        "razonamiento": Datos["razonamiento"],
        "tipo": Datos["tipo"],
        "modo": Datos["modo"],
        "nivel": Datos["nivel"],
        "conductor": Datos["conductor"],
        "timeout_web": Datos["timeout_web"],
        "sitio_web": Datos["sitio_web"],
        "navegador_web": Datos["navegador_web"],
        "chat_web": Datos["chat_web"],
        "vision": Datos["vision"],
        "habilitada": Datos["habilitada"],
        "max_tokens": Datos["max_tokens"],
    }
    Perfil["nombre"] = Nombre
    Perfil["etiqueta"] = Perfil.get("etiqueta") or EtiquetasPerfil.get(
        Nombre, Nombre.title())
    Perfil["ias"] = Ias
    _EscribirJson(RutaPerfil(Nombre), Perfil)
    _EscribirJson(RutaConfig(IdIA), Ias[str(IdIA)])
    CrearEstructura(IdIA)
    return Ias[str(IdIA)]


Extras = (5, 6, 7)


def MarcarVision(IdIA, Valor):
    """Guarda si el modelo ve imágenes: auto, si o no."""
    Valor = str(Valor).strip().lower()
    if Valor not in ("auto", "si", "no"):
        return False
    try:
        GuardarConfig(IdIA, Vision=Valor)
        return True
    except Exception:
        logging.exception("No se pudo guardar la capacidad de visión")
        return False


def CargarTodas(ParaUso=False):
    Lista = [LeerConfig(IdIA) for IdIA in Ids]
    if not ParaUso:
        return Lista
    Principal = next((P for P in Lista if P.Rol == "P"), None)
    if Principal is None:
        return [P for P in Lista if P.Id not in Extras]
    try:
        from venus.database import BaseDatos
        DB = BaseDatos()
        Activa = (DB.LeerAjuste("ia_activa") or "").strip()
        if not Activa and DB.LeerAjuste("modelo_respaldo") == "1":
            Activa = "5"
    except Exception:
        Activa = ""
    try:
        IdActiva = int(Activa) if Activa else Principal.Id
    except ValueError:
        IdActiva = Principal.Id
    if IdActiva in Extras:
        Extra = next((P for P in Lista
                      if P.Id == IdActiva and P.Lista()), None)
        if Extra is not None:
            from dataclasses import replace
            Efectivo = replace(
                Extra, Id=Principal.Id, Rol="P",
                Nombre=(Extra.Alias or Principal.Nombre))
            # El Id visible sigue siendo el del principal, pero el chat
            # se guarda en la configuración de la IA extra real.
            Efectivo.IdConfig = Extra.Id
            return [Efectivo if P.Id == Principal.Id else P
                    for P in Lista if P.Id not in Extras]
    return [P for P in Lista if P.Id not in Extras]


def Faltantes(Obligatorias=None):
    """IAs obligatorias a las que les falta proveedor, clave o modelo.

    Sin argumento son C, R1 y P. El modo Normal solo necesita P: (4,).
    """
    if Obligatorias is None:
        Obligatorias = IdsObligatorios
    return [P for P in CargarTodas()
            if P.Id in Obligatorias and not P.Lista()]


def Completa(Obligatorias=None):
    return not Faltantes(Obligatorias)


def TextoFaltantes(Obligatorias=None):
    return ", ".join(f'{P.Rol} ({P.Nombre})' for P in Faltantes(Obligatorias))


def LeerPrompts(IdIA):
    """Devuelve los prompts no vacíos de la IA, en orden (máximo 2)."""
    Textos = []
    for Nombre in ("prompt_1.txt", "prompt_2.txt"):
        Ruta = RutaPrompts(IdIA) / Nombre
        try:
            Texto = Ruta.read_text(encoding="utf-8").strip()
        except OSError:
            continue
        if Texto:
            Textos.append(Texto)
    return Textos


def GuardarPrompts(IdIA, Prompt1, Prompt2):
    Ruta = RutaPrompts(IdIA)
    Ruta.mkdir(parents=True, exist_ok=True)
    (Ruta / "prompt_1.txt").write_text((Prompt1 or "").strip() + "\n", encoding="utf-8")
    (Ruta / "prompt_2.txt").write_text((Prompt2 or "").strip() + "\n", encoding="utf-8")


def LeerCuaderno(IdIA):
    try:
        return RutaCuaderno(IdIA).read_text(encoding="utf-8")
    except OSError:
        return ""


def GuardarCuaderno(IdIA, Texto):
    Ruta = RutaCuaderno(IdIA)
    Ruta.parent.mkdir(parents=True, exist_ok=True)
    Ruta.write_text((Texto or "").strip() + "\n", encoding="utf-8")


def _Recortar(Texto, Limite):
    """Recorta un texto largo conservando el final (lo más reciente)."""
    if len(Texto) <= Limite:
        return Texto
    return "…\n" + Texto[-Limite:]


def _RecortarCuaderno(Texto, Limite):
    if len(Texto) <= Limite:
        return Texto
    Lineas = Texto.splitlines()
    Cabecera = Lineas[0] if Lineas else "# Cuaderno"
    Cuerpo = "\n".join(Lineas[1:])
    return f"{Cabecera}\n\n[…cuaderno recortado…]\n\n" + Cuerpo[-Limite:]


def Anotar(IdIA, Paso, Texto, Maximo=MaximoCuaderno):
    """Añade una entrada al cuaderno de la IA (trabajo automático)."""
    Texto = (Texto or "").strip()
    if not Texto:
        return
    CrearEstructura(IdIA)
    Ruta = RutaCuaderno(IdIA)
    Entrada = f"\n\n## {datetime.now():%Y-%m-%d %H:%M} · {Paso}\n\n{Texto}\n"
    try:
        Actual = Ruta.read_text(encoding="utf-8") if Ruta.is_file() else ""
        Nuevo = Actual + Entrada
        if len(Nuevo) > Maximo:
            Nuevo = _RecortarCuaderno(Nuevo, int(Maximo * 0.85))
        Ruta.write_text(Nuevo, encoding="utf-8")
    except OSError:
        logging.exception("No se pudo anotar en el cuaderno de la IA %s", IdIA)


def ContextoCuadernos(IdPropio, MaxPropio=3500, MaxOtros=1200):
    """Cuadernos de las 4 IAs: el propio completo y los demás recortados."""
    Bloques = []
    for IdIA in Ids:
        Limite = MaxPropio if IdIA == IdPropio else MaxOtros
        Texto = _RecortarCuaderno(LeerCuaderno(IdIA), Limite).strip()
        if not Texto:
            continue
        Etiqueta = "TU CUADERNO" if IdIA == IdPropio else f"CUADERNO DE {Roles[IdIA]['clave']}"
        Bloques.append(f"[{Etiqueta}]\n{Texto}")
    return "\n\n".join(Bloques)