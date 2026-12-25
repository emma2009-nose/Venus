"""Cliente de una IA (un nodo del sistema multiagente).

Cada nodo usa su propio proveedor (URL, clave y modelo). Los prompts propios
viven en ~/.venus/ias/<id>/prompts/; si son copias exactas de un prompt de
fábrica del catálogo, los agentes los ignoran para no duplicarlos (el sistema
oficial ya los compone). Si la carpeta no tiene prompts, el nodo no recibe
mensajes de sistema propios.
"""
import hashlib
import json
import os
import logging
import re
import threading
import time
from pathlib import Path

from openai import OpenAI

from . import limites
from .proveedores import LeerPrompts

MaxReintentos = 5

# Cupo de la API gratuita (dos llamadas a la vez) y caché protegida.
_CupoApiGratis = threading.Semaphore(2)
_Cache = {}
_CerrojoCache = threading.Lock()
_CacheMaximo = 200
_CacheSegundos = 3600
FactoresNivel = {"alto": 1.5, "medio": 1.0, "bajo": 0.5}


def _NivelGuardado():
    try:
        from venus.database import BaseDatos
        Nivel = (BaseDatos().LeerAjuste("modo_ia_nivel") or "medio").lower()
        return Nivel if Nivel in FactoresNivel else "medio"
    except Exception:
        return "medio"

Continuacion = (
    "Continúa exactamente donde te quedaste. No repitas lo anterior, no "
    "reinicies la respuesta ni vuelvas a poner el título. Termina la frase o "
    "sección pendiente y sigue hasta completar la respuesta."
)


class ErrorIA(Exception):
    pass


class ErrorIAConfiguracion(ErrorIA):
    """Error de autenticación/permisos (401, 403) o clave/modelo rechazado.

    Es distinto de un fallo transitorio (red, 429, 503…): no se puede saltar
    en silencio, porque la IA nunca va a responder mientras no se corrija la
    configuración. El orquestador lo propaga tal cual al usuario.
    """


def clasificarError(Error):
    """Clasifica un fallo de la API sin mirar subcadenas del mensaje.

    Devuelve: auth, limite, contexto, sobrecarga, timeout, red u otro.
    """
    Codigo = getattr(Error, "status_code", None)
    Nombre = type(Error).__name__.lower()
    Texto = str(Error or "").lower()
    if Codigo in (401, 403) or "authentication" in Nombre or "permission" in Nombre:
        return "auth"
    if Codigo == 429 or "ratelimit" in Nombre or "rate limit" in Texto:
        return "limite"
    if Codigo in (400, 413, 422) and any(
            Pista in Texto for Pista in (
                "context length", "context_length", "maximum context",
                "too many tokens", "token limit", "prompt is too long")):
        return "contexto"
    if Codigo in (500, 502, 503, 504) or "overloaded" in Texto:
        return "sobrecarga"
    if "timeout" in Nombre or "timed out" in Texto:
        return "timeout"
    if ("connection" in Nombre or "connection error" in Texto
            or "network" in Texto or "errno" in Texto):
        return "red"
    return "otro"


class NodoIA:
    """Una de las 4 IAs, con su proveedor y sus 2 prompts."""

    def __init__(self, Proveedor):
        self.Proveedor = Proveedor
        self.Nombre = f"{Proveedor.Rol} · {Proveedor.Nombre}"
        self.EsWeb = Proveedor.Tipo == "web"
        self.Motor = None
        if self.EsWeb:
            from .web.motor_web import MotorWeb, CargarAdaptador, SitioDeUrl
            self.Cliente = None
            UrlWeb = (getattr(Proveedor, "SitioWeb", "")
                      or getattr(Proveedor, "BaseUrl", ""))
            self.Motor = MotorWeb(Proveedor, CargarAdaptador(SitioDeUrl(UrlWeb)))
        else:
            self.Cliente = OpenAI(
                api_key=Proveedor.ApiKey or "ollama",
                base_url=Proveedor.BaseUrl,
                max_retries=0,
            )
        self.Prompts = LeerPrompts(Proveedor.Id)
        self.Nivel = limites.nivelDeProveedor(Proveedor)
        self.AdmiteImagenes = self._AdmiteImagenes()
        self.EsLocal = limites.esLocal(self.Nivel)
        self.Timeout = 300 if self.EsLocal else 120
        self.KeepAlive = os.environ.get("VENUS_KEEP_ALIVE", "30m")
        self.Turno = 0
        self.NivelIA = (Proveedor.Modo if Proveedor.Modo in FactoresNivel
                        else _NivelGuardado())
        BaseTokens = Proveedor.MaxTokens or 8000
        self.MaxTokens = max(1000, int(BaseTokens * FactoresNivel[self.NivelIA]))
        self.MaxContinuaciones = 2
        self.ModeloPrimario = Proveedor.Modelo
        self.ModeloRespaldo = (Proveedor.ModeloRespaldo
                               if Proveedor.Rol == "P" else "")
        self.BaseUrlRespaldo = (Proveedor.BaseUrlRespaldo
                                if Proveedor.Rol == "P" else "")
        self.ApiKeyRespaldo = (Proveedor.ApiKeyRespaldo
                               if Proveedor.Rol == "P" else "")
        self.ClienteRespaldo = None
        if self.ModeloRespaldo and self.BaseUrlRespaldo and self.ApiKeyRespaldo:
            self.ClienteRespaldo = OpenAI(
                api_key=self.ApiKeyRespaldo, base_url=self.BaseUrlRespaldo,
                max_retries=0)
        try:
            from venus.database import BaseDatos
            Forzar = BaseDatos().LeerAjuste("modelo_respaldo") == "1"
        except Exception:
            Forzar = False
        self.ModeloActivo = (self.ModeloRespaldo
                             if (Forzar and self.ModeloRespaldo and self.ClienteRespaldo)
                             else self.ModeloPrimario)
        self.ClienteActivo = (self.ClienteRespaldo
                              if self.ModeloActivo == self.ModeloRespaldo
                              and self.ClienteRespaldo is not None
                              else self.Cliente)
        self._ModelosProbados = set()

    def RecargarPrompts(self):
        self.Prompts = LeerPrompts(self.Proveedor.Id)

    def _AdmiteImagenes(self):
        if self.EsWeb:
            Motor = getattr(self, "Motor", None)
            Adaptador = getattr(Motor, "A", {}) or {}
            return bool(Adaptador.get("subir") or Adaptador.get("pasos_subir"))
        Vision = str(getattr(self.Proveedor, "Vision", "auto") or "auto").lower()
        if Vision == "no":
            return False
        if Vision == "si":
            return True
        return True

    def MensajesSistema(self):
        """Sus prompts como mensajes de sistema, siempre en el mismo orden.

        El orden fijo permite que Ollama y las APIs reutilicen el prefijo en
        caché. Lo variable (contexto, historial) va al final del mensaje.
        """
        return [{"role": "system", "content": P} for P in self.Prompts]

    def Completar(self, Mensajes, MaxTokens=None, SistemaExtra=None,
                  IgnorarPrompts=False, AlFragmento=None, SinCache=False,
                  Adjuntos=None):
        """Devuelve el texto de la respuesta, pidiendo continuación si se corta.

        SistemaExtra se añade después de los prompts de la IA para que una
        instrucción de modo (por ejemplo, el prompt de inglés de Venus) tenga
        prioridad sobre el prompt base.
        """
        Sistema = [] if IgnorarPrompts else self.MensajesSistema()
        if SistemaExtra:
            Sistema.append({"role": "system", "content": SistemaExtra})
        self.Turno += 1
        Conversacion = Sistema + [dict(M) for M in Mensajes]
        Tokens = MaxTokens or self.MaxTokens
        TokensEntrada = self._TokensEntrada(Conversacion)
        logging.info("→ %s | %s | %s | %d tok de entrada",
                     self.Nombre, self.Nivel, self.ModeloActivo, TokensEntrada)
        Inicio = time.perf_counter()

        if self.Nivel == "apiGratis" and not SinCache:
            Clave = self._ClaveCache(Conversacion)
            Guardado = _LeerCache(Clave)
            if Guardado is not None:
                logging.info("%s: respuesta desde caché", self.Nombre)
                if AlFragmento is not None:
                    AlFragmento(Guardado)
                self._TrazaFin(Inicio, Guardado, "caché")
                return Guardado
            with _CupoApiGratis:
                Unido, Fin = self._BucleContinuacion(
                    Conversacion, Tokens, AlFragmento, Adjuntos=Adjuntos)
            # Solo se cachea una respuesta completa, no un corte.
            if Fin == "stop":
                _GuardarCache(Clave, Unido)
            self._TrazaFin(Inicio, Unido)
            return Unido
        if self.Nivel == "apiGratis":
            with _CupoApiGratis:
                Unido, _Fin = self._BucleContinuacion(
                    Conversacion, Tokens, AlFragmento, Adjuntos=Adjuntos)
        else:
            Unido, _Fin = self._BucleContinuacion(
                Conversacion, Tokens, AlFragmento, Adjuntos=Adjuntos)
        self._TrazaFin(Inicio, Unido)
        return Unido

    @staticmethod
    def _TokensEntrada(Conversacion):
        Total = 0
        for Mensaje in Conversacion:
            Contenido = Mensaje.get("content")
            if isinstance(Contenido, str):
                Total += limites.contarTokens(Contenido)
            elif isinstance(Contenido, list):
                for Parte in Contenido:
                    if isinstance(Parte, dict) and Parte.get("type") == "text":
                        Total += limites.contarTokens(Parte.get("text", ""))
        return Total

    def _TrazaFin(self, Inicio, Texto, Nota=""):
        logging.info("← %s | %.1f s | %d tok de salida%s",
                     self.Nombre, time.perf_counter() - Inicio,
                     limites.contarTokens(Texto), f" ({Nota})" if Nota else "")

    def _ClaveCache(self, Conversacion):
        Datos = json.dumps(
            {"modelo": self.ModeloActivo,
             "temperatura": getattr(self.Proveedor, "Temperatura", None),
             "mensajes": Conversacion},
            ensure_ascii=False, sort_keys=True, default=str)
        return hashlib.sha256(Datos.encode("utf-8")).hexdigest()

    def _BucleContinuacion(self, Conversacion, Tokens, AlFragmento=None,
                           Adjuntos=None):
        Partes = []
        Finish = None
        for Intento in range(self.MaxContinuaciones + 1):
            Texto, Finish = self._Llamar(
                Conversacion, Tokens, AlFragmento,
                Adjuntos=(Adjuntos if Intento == 0 else None))
            Partes.append(Texto)
            if (Finish not in ("length", "max_tokens")
                    or Intento >= self.MaxContinuaciones or not Texto):
                break
            Conversacion.append({"role": "assistant", "content": Texto})
            Conversacion.append({"role": "user", "content": Continuacion})

        # La continuación debe pegarse sin separador: el modelo sigue
        # exactamente donde se cortó (puede ser a media línea de código).
        Unido = "".join(P for P in Partes if P).strip()
        if len(Partes) > 1 and Finish in ("length", "max_tokens"):
            Unido += ("\n\n[La respuesta se cortó por el límite del modelo. "
                      "Pide «continúa» para seguir.]")
        return Unido, Finish

    @staticmethod
    def _TextoRespuesta(Mensaje):
        """Texto visible del mensaje; respaldo para modelos de razonamiento.

        Algunos modelos locales (deepseek-r1, qwen con thinking...) devuelven
        el razonamiento en `reasoning`/`reasoning_content` y dejan `content`
        vacío si se quedan sin tokens. Si no hay contenido, se usa el
        razonamiento; si el contenido trae <think>...</think>, se quita.
        """
        Contenido = (getattr(Mensaje, "content", None) or "").strip()
        Razonamiento = (getattr(Mensaje, "reasoning_content", None)
                        or getattr(Mensaje, "reasoning", None) or "")
        if not isinstance(Razonamiento, str):
            Razonamiento = ""

        if "<think" in Contenido.lower():
            Contenido = re.sub(
                r"<think.*?</think>", "", Contenido,
                flags=re.DOTALL | re.IGNORECASE).strip()
        elif "</think>" in Contenido.lower():
            Contenido = re.split(
                r"</think>", Contenido, maxsplit=1,
                flags=re.IGNORECASE)[-1].strip()

        if not Contenido and Razonamiento.strip():
            Contenido = Razonamiento.strip()
        return Contenido

    def _Llamar(self, Mensajes, Tokens, AlFragmento=None, Adjuntos=None):
        if self.EsWeb:
            from .web.motor_web import ErrorWeb
            try:
                return self.Motor.Llamar(Mensajes, Tokens, AlFragmento,
                                         Adjuntos=Adjuntos)
            except ErrorWeb as E:
                if E.Tipo == "sesion":
                    raise ErrorIAConfiguracion(f"{self.Nombre}: {E}") from E
                raise ErrorIA(f"{self.Nombre}: {E}") from E
        Extra = {}
        EsLocal = self.EsLocal
        if EsLocal:
            # Ollama lo acepta en el endpoint compatible con OpenAI.
            Extra["keep_alive"] = self.KeepAlive
        if not EsLocal:
            if self.Proveedor.Razonamiento == "off":
                Extra["thinking"] = {"type": "disabled"}
            elif self.Proveedor.Razonamiento == "on":
                Extra["thinking"] = {"type": "enabled"}
        Opciones = {
            "model": self.ModeloActivo,
            "messages": Mensajes,
            "max_tokens": Tokens,
            "timeout": self.Timeout,
        }
        Temperatura = getattr(self.Proveedor, "Temperatura", None)
        if Temperatura is not None:
            Opciones["temperature"] = float(Temperatura)
        if Extra:
            Opciones["extra_body"] = Extra
        if AlFragmento is not None:
            Opciones["stream"] = True

        UltimoError = None
        for Intento in range(MaxReintentos):
            Opciones["model"] = self.ModeloActivo
            Opciones["max_tokens"] = Tokens
            try:
                if AlFragmento is not None:
                    return self._LeerStream(Opciones, AlFragmento)
                Respuesta = self.ClienteActivo.chat.completions.create(**Opciones)
                Eleccion = Respuesta.choices[0]
                return (self._TextoRespuesta(Eleccion.message),
                        getattr(Eleccion, "finish_reason", None))
            except Exception as E:
                UltimoError = E
                logging.warning("Fallo %s | URL=%r | error=%r | causa=%r", self.Nombre, self.Proveedor.BaseUrl, E, E.__cause__)
                Codigo = getattr(E, "status_code", None)
                TextoError = str(E).lower()
                TipoError = clasificarError(E)
                LimiteSalida = (Codigo == 413 or (
                    TipoError == "limite" and ("output token" in TextoError
                                               or "max_tokens" in TextoError)))
                if LimiteSalida and Tokens > 1000:
                    Tokens = max(1000, Tokens // 2)
                    continue
                if TipoError == "contexto" and Intento < MaxReintentos - 1:
                    Tokens = max(1000, Tokens // 2)
                    continue
                if (self.ModeloRespaldo and self.ClienteRespaldo
                        and Codigo not in (413,)
                        and not LimiteSalida):
                    Alternativo = (self.ModeloRespaldo
                                   if self.ModeloActivo != self.ModeloRespaldo
                                   else self.ModeloPrimario)
                    if (Alternativo and Alternativo != self.ModeloActivo
                            and Alternativo not in self._ModelosProbados):
                        self._ModelosProbados.add(self.ModeloActivo)
                        self.ModeloActivo = Alternativo
                        if Alternativo == self.ModeloRespaldo and self.ClienteRespaldo is not None:
                            self.ClienteActivo = self.ClienteRespaldo
                        else:
                            self.ClienteActivo = self.Cliente
                        logging.warning(
                            "%s: cambiando al modelo de respaldo %r",
                            self.Nombre, Alternativo)
                        continue
                if Codigo in (400, 422) and Tokens > 4000:
                    Tokens = 4000
                    continue
                if TipoError == "auth":
                    raise ErrorIAConfiguracion(
                        f"{self.Nombre}: la clave o el modelo fueron rechazados. "
                        "Revisa la configuración de esa IA."
                    ) from E
                if (TipoError in ("limite", "sobrecarga")
                        and Intento < MaxReintentos - 1):
                    Espera = self._EsperaRetryAfter(E)
                    if Espera is None:
                        from venus import config
                        Espera = min(60, config.Espera429 * (2 ** Intento))
                    logging.warning("%s: límite o sobrecarga; espero %.1f s",
                                    self.Nombre, Espera)
                    time.sleep(Espera)
                    continue
                if TipoError == "sobrecarga" and Intento < MaxReintentos - 1:
                    time.sleep(min(60, 3 * (2 ** Intento)))
                    continue
                if TipoError == "timeout":
                    raise ErrorIA(
                        f"{self.Nombre}: no respondió en {self.Timeout} s. "
                        "El modelo local puede estar cargando; reintenta o "
                        "usa la API.") from E
                if TipoError == "red":
                    raise ErrorIA(
                        f"{self.Nombre}: no se pudo conectar. Revisa internet y la URL "
                        "del proveedor."
                    ) from E
                raise ErrorIA(f"{self.Nombre}: {E}") from E
        raise ErrorIA(f"{self.Nombre}: {UltimoError}")

    @staticmethod
    def _EsperaRetryAfter(Error):
        """Segundos de Retry-After de la respuesta, si la API lo manda."""
        try:
            Cabeceras = Error.response.headers
        except Exception:
            return None
        if not Cabeceras:
            return None
        Valor = (Cabeceras.get("retry-after")
                 or Cabeceras.get("Retry-After"))
        if not Valor:
            return None
        try:
            return max(0.0, min(60.0, float(Valor)))
        except (TypeError, ValueError):
            return None

    def _LeerStream(self, Opciones, AlFragmento):
        Partes = []
        Finish = None
        Estado = {"EnThink": False, "Resto": ""}
        for Trozo in self.ClienteActivo.chat.completions.create(**Opciones):
            Elecciones = getattr(Trozo, "choices", None) or []
            if not Elecciones:
                continue
            Eleccion = Elecciones[0]
            Delta = getattr(Eleccion, "delta", None)
            Texto = getattr(Delta, "content", None) or ""
            if Texto:
                Partes.append(Texto)
                Visible = self._FragmentoVisible(Texto, Estado)
                if Visible:
                    AlFragmento(Visible)
            if getattr(Eleccion, "finish_reason", None):
                Finish = Eleccion.finish_reason
        Visible = self._FragmentoVisible("", Estado, Final=True)
        if Visible:
            AlFragmento(Visible)
        return "".join(Partes), Finish

    @staticmethod
    def _FragmentoVisible(Texto, Estado, Final=False):
        """Quita <think>...</think> antes de mandar el trozo a la interfaz."""
        Datos = Estado["Resto"] + (Texto or "")
        Estado["Resto"] = ""
        Salida = []
        Indice = 0
        while Indice < len(Datos):
            if Estado["EnThink"]:
                Cierre = Datos.lower().find("</think", Indice)
                if Cierre == -1:
                    if not Final:
                        Estado["Resto"] = Datos[-8:]
                    return "".join(Salida)
                Fin = Datos.find(">", Cierre)
                if Fin == -1:
                    if not Final:
                        Estado["Resto"] = Datos[Cierre:]
                    return "".join(Salida)
                Indice = Fin + 1
                Estado["EnThink"] = False
            else:
                Apertura = Datos.lower().find("<think", Indice)
                if Apertura == -1:
                    Corte = len(Datos) if Final else max(Indice, len(Datos) - 7)
                    Salida.append(Datos[Indice:Corte])
                    if not Final:
                        Estado["Resto"] = Datos[Corte:]
                    return "".join(Salida)
                Salida.append(Datos[Indice:Apertura])
                Fin = Datos.find(">", Apertura)
                if Fin == -1:
                    if not Final:
                        Estado["Resto"] = Datos[Apertura:]
                    return "".join(Salida)
                Indice = Fin + 1
                Estado["EnThink"] = True
        return "".join(Salida)


def CargarImagenes():
    """Imágenes que la app puede mostrar con [imagen:NOMBRE]."""
    from venus.config import RutaInstrucciones
    from venus.images import ListarImagenes
    from venus.resources import RutaRecurso

    Imagenes = {}
    for Carpeta in (RutaRecurso("instrucciones"), Path(RutaInstrucciones)):
        try:
            if Carpeta.is_dir():
                Imagenes.update(ListarImagenes(Carpeta))
        except Exception:
            logging.exception("No se pudieron listar las imágenes de %s", Carpeta)
    return Imagenes

def _LeerCache(Clave):
    with _CerrojoCache:
        Dato = _Cache.get(Clave)
        if not Dato:
            return None
        Texto, Cuando = Dato
        if time.time() - Cuando > _CacheSegundos:
            _Cache.pop(Clave, None)
            return None
        return Texto


def _GuardarCache(Clave, Texto):
    if not Texto:
        return
    with _CerrojoCache:
        if len(_Cache) >= _CacheMaximo:
            Vieja = min(_Cache, key=lambda K: _Cache[K][1])
            _Cache.pop(Vieja, None)
        _Cache[Clave] = (Texto, time.time())
