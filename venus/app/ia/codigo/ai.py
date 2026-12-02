"""Cliente de una IA (un nodo del sistema multiagente).

Cada nodo usa su propio proveedor (URL, clave y modelo) y sus propios prompts,
que viven en ~/.venus/ias/<id>/prompts/. Aquí no hay ningún prompt escrito:
si la carpeta no tiene prompts, el nodo no recibe mensajes de sistema.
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

# Cola de la API gratuita: una llamada a la vez y caché de respuestas.
_TurnoApiGratis = threading.Lock()
_Cache = {}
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


class NodoIA:
    """Una de las 4 IAs, con su proveedor y sus 2 prompts."""

    def __init__(self, Proveedor):
        self.Proveedor = Proveedor
        self.Nombre = f"{Proveedor.Rol} · {Proveedor.Nombre}"
        self.Cliente = OpenAI(
            api_key=Proveedor.ApiKey or "ollama",
            base_url=Proveedor.BaseUrl,
        )
        self.Prompts = LeerPrompts(Proveedor.Id)
        self.Nivel = limites.nivelDeProveedor(Proveedor)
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
                api_key=self.ApiKeyRespaldo, base_url=self.BaseUrlRespaldo)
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

    def MensajesSistema(self):
        """Sus prompts como mensajes de sistema (intercalados entre llamadas)."""
        Prompts = list(self.Prompts)
        if len(Prompts) >= 2 and self.Turno % 2 == 1:
            Prompts.reverse()
        return [{"role": "system", "content": P} for P in Prompts]

    def Completar(self, Mensajes, MaxTokens=None, SistemaExtra=None,
                  IgnorarPrompts=False):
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

        if self.Nivel == "apiGratis":
            Clave = self._ClaveCache(Conversacion)
            with _TurnoApiGratis:
                Guardado = _LeerCache(Clave)
                if Guardado is not None:
                    logging.info("%s: respuesta desde caché", self.Nombre)
                    return Guardado
                Unido = self._BucleContinuacion(Conversacion, Tokens)
                _GuardarCache(Clave, Unido)
                self._TrazaFin(Inicio, Unido, "caché")
                return Unido
        Unido = self._BucleContinuacion(Conversacion, Tokens)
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
            {"modelo": self.ModeloActivo, "mensajes": Conversacion},
            ensure_ascii=False, sort_keys=True, default=str)
        return hashlib.sha256(Datos.encode("utf-8")).hexdigest()

    def _BucleContinuacion(self, Conversacion, Tokens):
        Partes = []
        Finish = None
        for Intento in range(self.MaxContinuaciones + 1):
            Respuesta = self._Llamar(Conversacion, Tokens)
            try:
                Eleccion = Respuesta.choices[0]
                Texto = self._TextoRespuesta(Eleccion.message)
                Finish = getattr(Eleccion, "finish_reason", None)
            except (AttributeError, IndexError, TypeError):
                Texto, Finish = "", None
            Partes.append(Texto)
            if (Finish not in ("length", "max_tokens")
                    or Intento >= self.MaxContinuaciones or not Texto):
                break
            Conversacion.append({"role": "assistant", "content": Texto})
            Conversacion.append({"role": "user", "content": Continuacion})

        Unido = "\n\n".join(P for P in Partes if P).strip()
        if len(Partes) > 1 and Finish in ("length", "max_tokens"):
            Unido += ("\n\n[La respuesta se cortó por el límite del modelo. "
                      "Pide «continúa» para seguir.]")
        return Unido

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

    def _Llamar(self, Mensajes, Tokens):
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
        if Extra:
            Opciones["extra_body"] = Extra

        UltimoError = None
        for Intento in range(MaxReintentos):
            Opciones["model"] = self.ModeloActivo
            Opciones["max_tokens"] = Tokens
            try:
                return self.ClienteActivo.chat.completions.create(**Opciones)
            except Exception as E:
                logging.warning("Fallo %s | URL=%r | error=%r | causa=%r", self.Nombre, self.Proveedor.BaseUrl, E, E.__cause__)
                Codigo = getattr(E, "status_code", None)
                TextoError = str(E).lower()
                LimiteSalida = (Codigo == 413 or (
                    Codigo == 429 and ("output token" in TextoError
                                       or "max_tokens" in TextoError)))
                if LimiteSalida and Tokens > 1000:
                    Tokens = max(1000, Tokens // 2)
                    self.MaxTokens = min(self.MaxTokens, Tokens)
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
                if Codigo == 401 or "401" in str(E):
                    raise ErrorIAConfiguracion(
                        f"{self.Nombre}: la clave o el modelo fueron rechazados. "
                        "Revisa la configuración de esa IA."
                    ) from E
                if Codigo == 403 or "403" in str(E):
                    raise ErrorIAConfiguracion(
                        f"{self.Nombre}: la API no autoriza este modelo o esta clave."
                    ) from E
                if ((Codigo == 429 or "429" in str(E)
                     or "rate limit" in TextoError
                     or "overloaded" in TextoError)
                        and Intento < MaxReintentos - 1):
                    from venus import config
                    Espera = min(60, config.Espera429 * (2 ** Intento))
                    logging.warning("%s: límite o sobrecarga; espero %.1f s",
                                    self.Nombre, Espera)
                    time.sleep(Espera)
                    continue
                if (Codigo == 503 or "503" in str(E)) and Intento < MaxReintentos - 1:
                    time.sleep(min(60, 3 * (2 ** Intento)))
                    continue
                if "timeout" in TextoError or "timed out" in TextoError:
                    raise ErrorIA(
                        f"{self.Nombre}: no respondió en {self.Timeout} s. "
                        "El modelo local puede estar cargando; reintenta o "
                        "usa la API.") from E
                if "Connection error" in str(E) or "timed out" in str(E).lower():
                    raise ErrorIA(
                        f"{self.Nombre}: no se pudo conectar. Revisa internet y la URL "
                        "del proveedor."
                    ) from E
                raise ErrorIA(f"{self.Nombre}: {E}") from E
        raise ErrorIA(f"{self.Nombre}: {UltimoError}")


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
    if len(_Cache) >= _CacheMaximo:
        Vieja = min(_Cache, key=lambda K: _Cache[K][1])
        _Cache.pop(Vieja, None)
    _Cache[Clave] = (Texto, time.time())
