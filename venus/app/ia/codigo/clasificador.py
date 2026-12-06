"""Clasifica el último mensaje como técnico o no técnico.

Técnico = matemáticas, programación, ciencias, redes, sistemas o cualquier
tema que use terminología formal, mecanismos internos o condiciones técnicas.
No técnico = conversación cotidiana, gustos, recetas, planes, emociones, etc.
"""
import re
import unicodedata

_TERMINOS_TECNICOS = {
    # Programación y sistemas
    "algoritmo": 3, "algoritmos": 3, "codigo": 3, "programa": 2,
    "programacion": 3, "funcion": 2, "funciones": 2, "variable": 2,
    "variables": 2, "clase": 2, "objeto": 2, "compilador": 3,
    "compilar": 3, "script": 2, "terminal": 2, "comando": 2,
    "python": 3, "java": 3, "javascript": 3, "c++": 3, "sql": 3,
    "base de datos": 3, "servidor": 2, "cliente": 2, "api": 3,
    "json": 3, "http": 3, "https": 3, "tcp": 3, "udp": 3, "ip": 3,
    "puerto": 2, "puertos": 2, "red": 2, "redes": 2, "host": 2,
    "dns": 3, "hash": 3, "hashes": 3, "contraseña": 2,
    "contraseñas": 2, "cifrado": 3, "cifrar": 3, "seguridad": 2,
    "vulnerabilidad": 3, "exploit": 3, "malware": 3, "firewall": 3,
    "linux": 2, "windows": 2, "kernel": 3, "memoria": 2, "cpu": 3,
    "gpu": 3, "proceso": 2, "hilo": 2, "concurrencia": 3,
    "compilacion": 3, "debug": 2, "error": 1, "bug": 2,
    "docker": 3, "contenedor": 2, "git": 2, "repositorio": 2,
    "nmap": 3, "wireshark": 3, "hashcat": 3, "metasploit": 3,
    # Matemáticas
    "matematica": 3, "matematicas": 3, "algebra": 3, "geometria": 3,
    "calculo": 2, "ecuacion": 3, "ecuaciones": 3, "teorema": 3,
    "demostracion": 3, "derivada": 3, "integral": 3, "matriz": 3,
    "vector": 2, "probabilidad": 3, "estadistica": 3, "media": 1,
    "varianza": 3, "hipotesis": 3, "logaritmo": 3, "funcion matematica": 3,
    # Ciencias
    "fisica": 3, "quimica": 3, "biologia": 3, "atomo": 3,
    "atomo": 3, "molecula": 3, "celula": 3, "adn": 3, "gen": 3,
    "energia": 2, "masa": 1, "velocidad": 2, "termodinamica": 3,
    "electricidad": 3, "voltaje": 3, "corriente": 2, "onda": 2,
    "ondas": 2, "vibracion": 2, "vibraciones": 2, "microfono": 2,
    "presion": 2, "sonido": 1, "luz": 1, "gravedad": 3,
    "experimento": 2, "hipotesis cientifica": 3,
    # Símbolos y código
    "```": 4, "</": 3, "()": 2, "==": 2, "!=": 2, "<=": 2, ">=": 2,
    "&&": 3, "||": 3, "0x": 3, "192.168": 3,
}

_COTIDIANO = {
    "hola": 1, "como estas": 1, "que haces": 1, "receta": 2,
    "cocina": 1, "comida": 1, "cafe": 1, "pizza": 2, "amor": 1,
    "familia": 1, "amigo": 1, "amigos": 1, "pelicula": 2, "serie": 1,
    "musica": 1, "cancion": 1, "juego": 1, "deporte": 1, "viaje": 1,
    "playa": 1, "perro": 1, "gato": 1, "vacaciones": 1, "chiste": 1,
}


def _Normalizar(Texto):
    Texto = unicodedata.normalize("NFKD", Texto or "")
    Texto = "".join(C for C in Texto if not unicodedata.combining(C))
    return Texto.lower()


_LENGUAJES_CODIGO = {
    "python": 4, "py": 3, "c++": 4, "cpp": 4, "c#": 4, "csharp": 4,
    "java": 3, "javascript": 4, "js": 3, "typescript": 4, "ts": 2,
    "rust": 4, "golang": 4, "go": 2, "php": 4, "ruby": 4, "swift": 4,
    "kotlin": 4, "sql": 3, "bash": 3, "shell": 3, "powershell": 4,
    "html": 3, "css": 3, "react": 4, "node": 3, "django": 4, "flask": 4,
    "tkinter": 4, "qt": 3, "ncurses": 4, "curses": 4, "asm": 4,
}

_NOUNS_CODIGO = {
    "codigo": 3, "programa": 2, "script": 2, "funcion": 2, "clase": 2,
    "metodo": 2, "algoritmo": 3, "compila": 3, "compilar": 3,
    "depura": 3, "debug": 3, "refactor": 3, "bug": 2, "sintaxis": 2,
    "calculadora": 2, "juego": 1, "app": 2, "aplicacion": 2, "bot": 2,
    "servidor": 2, "cliente": 2, "base de datos": 3, "endpoint": 3,
    "api": 2, "interfaz": 1, "ui": 1, "telegram": 2, "snake": 2,
    "pagina web": 3, "formulario": 2, "login": 2, "consulta": 2,
    "error": 2, "excepcion": 2, "typeerror": 3, "test": 2, "prueba": 2,
    "esto": 1, "este": 1,
}

_VERBOS_CODIGO = (
    "crea", "crear", "escribe", "escribir", "haz", "hacer", "hazme",
    "implementa", "corrige", "corregir", "arregla", "depura", "refactoriza",
    "completa", "convierte", "migra", "anade", "agrega", "genera",
    "compila", "compilar", "ejecuta", "prueba", "testea", "valida",
    "ayuda", "ayudame", "falla", "fallo", "optimiza", "pasalo", "pasa",
    "necesito", "tengo", "quiero", "dame",
)

_FUERTE_CODIGO = re.compile(
    r"```|#include|\bdef\s+\w+\s*\(|\bclass\s+\w+|\bimport\s+\w+|"
    r"\bfrom\s+\w+\s+import\b|\bpublic\s+(?:class|static)\b|"
    r"\bfunction\s+\w+|\bconsole\.log\b|\bprint\s*\(|"
    r"Traceback|\b\w+(?:Error|Exception)\b|Exception|"
    r"segmentation fault|undefined reference|npm ERR!|"
    r"\.py:\d+|line \d+",
    re.IGNORECASE,
)

_ERROR_CODIGO = re.compile(
    r"\b(traceback|typeerror|valueerror|syntaxerror|nameerror|indexerror|"
    r"keyerror|attributeerror|exception|segmentation fault|undefined reference|"
    r"npm err!|no funciona|no me funciona|da error|falla|fallo|error en|"
    r"error de|line \d+|\.py:\d+)\b",
    re.IGNORECASE,
)


def _contiene(Normal, Termino):
    return bool(re.search(rf"(?<!\w){re.escape(Termino)}(?!\w)", Normal))


def EsCodigo(Texto):
    """True si la petición pide generar, corregir o revisar código."""
    if _FUERTE_CODIGO.search(Texto or ""):
        return True
    Normal = _Normalizar(Texto)
    if not Normal.strip():
        return False
    Lenguajes = sum(Peso for Termino, Peso in _LENGUAJES_CODIGO.items()
                    if _contiene(Normal, Termino))
    Nouns = sum(Peso for Termino, Peso in _NOUNS_CODIGO.items()
                if _contiene(Normal, Termino))
    Verbos = any(_contiene(Normal, Verbo) for Verbo in _VERBOS_CODIGO)
    Error = bool(_ERROR_CODIGO.search(Normal))
    if Error and (Verbos or Nouns):
        return True
    if Lenguajes and (Verbos or Nouns):
        return True
    if Verbos and Nouns:
        return True
    if Verbos and _contiene(Normal, "esto"):
        return True
    return False


def EsSeguimientoCodigo(Texto):
    """True si un seguimiento corto cambia de lenguaje o continúa código."""
    Normal = _Normalizar(Texto)
    if not any(re.search(rf"(?<!\w){re.escape(Termino)}(?!\w)", Normal)
               for Termino in _LENGUAJES_CODIGO):
        return False
    return bool(re.search(
        r"\b(ahora|tambien|cambia|convierte|migra|pasalo|hazlo|en)\b", Normal))


def EsTecnico(Texto):
    """True si el contenido requiere explicación técnica."""
    Normal = _Normalizar(Texto)
    if not Normal.strip():
        return False
    Puntos = 0
    for Termino, Peso in _TERMINOS_TECNICOS.items():
        if Termino in Normal:
            Puntos += Peso
    # Señales de código o fórmulas.
    if re.search(r"\b(?:def|class|return|import|sudo|apt|pip|ssh|curl)\b", Normal):
        Puntos += 3
    if re.search(r"[{};=<>]", Texto or ""):
        Puntos += 1
    if "```" in (Texto or "") or "`" in (Texto or ""):
        Puntos += 2
    if re.search(r"\b\d+(?:\.\d+){2,}\b", Texto or ""):
        Puntos += 2
    Cotidiano = sum(Peso for Termino, Peso in _COTIDIANO.items()
                    if Termino in Normal)
    return Puntos >= 2 and Puntos >= Cotidiano
