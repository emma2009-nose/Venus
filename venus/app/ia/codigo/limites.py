"""Presupuesto de tokens y niveles de ejecución.

Cuatro niveles según dónde corra la IA:

    local8      IA local con 8 GB de RAM (contexto recomendado 2048)
    local16     IA local con 16 GB de RAM (contexto recomendado 4096)

    El contexto real de Ollama no se fija desde aquí: se configura en el
    servidor/Modelfile. Estos topes son solo el presupuesto de prompt.
    apiGratis   API gratuita, con cuota
    apiPago     API de pago

Cada nivel tiene un tope de tokens de prompt. `armarCuerpo()` compone el
mensaje y recorta las piezas de menor prioridad hasta caber; si ni el texto
fijo cabe, lanza `errorPresupuesto` para que quien llama baje de variante.

Se cuenta con tiktoken si está instalado; si no, con len(texto) // 4.
"""
import os

presupuestos = {
    "local8": 800,
    "local16": 1800,
    "apiGratis": 12000,
    "apiPago": 32000,
    "web": 12000,
}

niveles = tuple(presupuestos)

# Con menos de esto no vale la pena recortar: se descarta la pieza.
minimoTokensPieza = 24

_Encoder = None
_EncoderProbado = False


def _encoder():
    global _Encoder, _EncoderProbado
    if not _EncoderProbado:
        _EncoderProbado = True
        try:
            import tiktoken
            _Encoder = tiktoken.get_encoding("cl100k_base")
        except Exception:
            _Encoder = None
    return _Encoder


def contarTokens(texto):
    """Tokens aproximados del texto."""
    texto = texto or ""
    if not texto:
        return 0
    Encoder = _encoder()
    if Encoder is not None:
        try:
            return len(Encoder.encode(texto))
        except Exception:
            pass
    return max(1, len(texto) // 4)


def recortarATokens(texto, tokens, conservar="inicio"):
    """Devuelve el texto recortado a `tokens`.

    conservar="inicio" (por defecto) deja el principio y marca el final.
    conservar="final" deja el final y marca el principio; sirve para
    historial, salidas de comandos y seguimientos, donde lo reciente importa.
    """
    texto = texto or ""
    if tokens <= 0 or not texto:
        return ""
    if contarTokens(texto) <= tokens:
        return texto
    Marca = "[…recortado…]"
    if conservar == "final":
        if contarTokens(Marca) >= tokens:
            return ""
        Limite = max(1, int(tokens * 4))
        Recorte = texto[-Limite:].lstrip()
        while Recorte and contarTokens(Marca + "\n" + Recorte) > tokens:
            Recorte = Recorte[max(1, int(len(Recorte) * 0.1)):].lstrip()
        return (Marca + "\n" + Recorte).strip() if Recorte else ""
    Sufijo = "\n" + Marca
    if contarTokens(Sufijo) >= tokens:
        return ""
    Limite = max(1, int(tokens * 4))
    Recorte = texto[:Limite].rstrip()
    while Recorte and contarTokens(Recorte + Sufijo) > tokens:
        Recorte = Recorte[:max(1, int(len(Recorte) * 0.9))].rstrip()
    return (Recorte + Sufijo).strip() if Recorte else ""


class errorPresupuesto(Exception):
    """El texto fijo ya supera el tope del nivel."""

    def __init__(self, nivel, tokens, tope):
        self.nivel = nivel
        self.tokens = tokens
        self.tope = tope
        super().__init__(
            f"El prompt fijo de {nivel} ocupa {tokens} tokens y el tope es {tope}.")


def presupuestoDe(nivel):
    return presupuestos.get(nivel, presupuestos["local8"])


def ajustarTope(nivel, tope):
    """Permite subir el tope por entorno (VENUS_TOPE_APIPAGO=6000)."""
    Valor = os.environ.get(f"VENUS_TOPE_{nivel.upper()}")
    if Valor:
        try:
            return max(100, int(Valor))
        except ValueError:
            pass
    return tope


def varianteDe(nivel):
    """Variante de prompt: corta para local y API gratuita; completa para pago."""
    return "completa" if nivel == "apiPago" else "corta"


def turnosHistorial(nivel):
    """Turnos recientes que se mandan a P (el resto se resume)."""
    return {"local8": 4, "local16": 4, "apiGratis": 6, "apiPago": 10,
            "web": 6}.get(nivel, 4)


def esLocal(nivel):
    return nivel in ("local8", "local16")


# Hosts de API que se consideran de pago. Groq y similares quedan como
# gratuitos salvo que el proveedor tenga un nivel explícito.
HostsPago = ("deepseek.com", "openai.com", "anthropic.com", "mistral.ai",
             "x.ai", "googleapis.com", "azure.com", "cohere.com")

_RamGB = None


def ramGB():
    """RAM total aproximada del equipo, en GB."""
    global _RamGB
    if _RamGB is None:
        _RamGB = 0.0
        try:
            _RamGB = (os.sysconf("SC_PHYS_PAGES")
                      * os.sysconf("SC_PAGE_SIZE")) / (1024 ** 3)
        except (ValueError, OSError, AttributeError):
            try:
                with open("/proc/meminfo", encoding="utf-8") as Archivo:
                    for Linea in Archivo:
                        if Linea.startswith("MemTotal:"):
                            _RamGB = int(Linea.split()[1]) / (1024 ** 2)
                            break
            except OSError:
                pass
    return _RamGB


def esApiPago(BaseUrl):
    Bajo = (BaseUrl or "").lower()
    return any(Host in Bajo for Host in HostsPago)


def nivelDeProveedor(proveedor):
    """Nivel del proveedor: explícito, por entorno o automático.

    Automático:
      - local: local16 si el equipo tiene 13 GB o más; si no, local8.
      - API de pago conocida: apiPago.
      - cualquier otra API: apiGratis.
    """
    Mapa = {N.lower(): N for N in niveles}
    Explicito = str(getattr(proveedor, "Nivel", "auto") or "auto").strip()
    if Explicito.lower() in Mapa:
        return Mapa[Explicito.lower()]
    Forzado = (os.environ.get("VENUS_NIVEL") or "").strip()
    if Forzado.lower() in Mapa:
        return Mapa[Forzado.lower()]
    if getattr(proveedor, "Tipo", "") == "web":
        return "web"
    BaseUrl = (getattr(proveedor, "BaseUrl", "") or "").strip().lower()
    Base = BaseUrl + " " + (getattr(proveedor, "Tipo", "") or "").lower()
    # "local" se decide por la URL real, no solo por la etiqueta Tipo: un
    # proveedor mal marcado como local pero con URL de Groq no debe recibir
    # keep_alive ni presupuesto local.
    EsLocal = ("localhost" in BaseUrl or "127.0.0.1" in BaseUrl
               or "11434" in BaseUrl or "0.0.0.0" in BaseUrl
               or (getattr(proveedor, "Tipo", "") == "local" and not BaseUrl))
    if EsLocal:
        Preferido = (os.environ.get("VENUS_NIVEL_LOCAL") or "").strip()
        if Preferido in ("local8", "local16"):
            return Preferido
        return "local16" if ramGB() >= 13 else "local8"
    Preferido = (os.environ.get("VENUS_NIVEL_API") or "").strip()
    if Preferido in ("apiGratis", "apiPago"):
        return Preferido
    return "apiPago" if esApiPago(Base) else "apiGratis"


def configurarOllama():
    """Ajustes de Ollama para no recargar modelos entre pasos.

    Son variables del servidor: si Ollama ya está corriendo no cambian; si
    la app lo arranca, se aplican. Se dejan puestas sin pisar lo del usuario.
    """
    os.environ.setdefault("OLLAMA_KEEP_ALIVE", "30m")
    os.environ.setdefault("OLLAMA_MAX_LOADED_MODELS", "1")
    os.environ.setdefault("OLLAMA_NUM_PARALLEL", "1")


def armarCuerpo(fijo, piezas, nivel, reservaSalida=0, tokensSistema=0):
    """Compone el mensaje del turno dentro del presupuesto.

    fijo    texto que siempre va (prompt de sistema + instrucción del paso).
    piezas  [(titulo, texto, prioridad)]: mayor prioridad se incluye antes.
            Algunas pueden quedar fuera si no caben.
    Devuelve el texto final del mensaje (sin el prompt de sistema).
    """
    nivel = nivel if nivel in presupuestos else "local8"
    # 8 tokens de margen por separadores y por el marcador de recorte.
    tope = (ajustarTope(nivel, presupuestoDe(nivel))
            - max(0, reservaSalida) - max(0, tokensSistema) - 8)
    tokensFijo = contarTokens(fijo)
    if tokensFijo > tope:
        raise errorPresupuesto(nivel, tokensFijo + tokensSistema,
                               tope + tokensSistema)

    Restante = tope - tokensFijo
    Incluidas = {}
    # Las piezas de mayor prioridad entran primero; el resultado se renderiza
    # en el orden original para conservar la lectura natural.
    Orden = sorted(
        range(len(piezas)),
        key=lambda I: (-(piezas[I][2] if len(piezas[I]) > 2 else 0), I))
    for Indice in Orden:
        if Restante <= minimoTokensPieza:
            break
        Pieza = piezas[Indice]
        Titulo, Texto = Pieza[0], Pieza[1]
        Conservar = Pieza[3] if len(Pieza) > 3 else "inicio"
        Texto = (Texto or "").strip()
        if not Texto:
            continue
        Cabecera = f"[{Titulo}]\n"
        Tokens = contarTokens(Cabecera + Texto)
        if Tokens <= Restante:
            Incluidas[Indice] = Cabecera + Texto
            Restante -= Tokens
        else:
            Recorte = recortarATokens(
                Texto, Restante - contarTokens(Cabecera), conservar=Conservar)
            if Recorte:
                Incluidas[Indice] = Cabecera + Recorte
                Restante = 0
            break
    Partes = [fijo] if fijo else []
    Partes.extend(Incluidas[I] for I in sorted(Incluidas))
    return "\n\n".join(Partes)


def limitarTexto(texto, nivel, tokensReservados=0):
    """Recorta un texto suelto al presupuesto del nivel."""
    tope = ajustarTope(nivel, presupuestoDe(nivel)) - max(0, tokensReservados)
    return recortarATokens(texto, max(minimoTokensPieza, tope))
