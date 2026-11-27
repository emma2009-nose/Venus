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
