import re
from datetime import datetime

_Ampm = r"([ap])\.?\s?m\.?"
EtiquetaHora = re.compile(
    r"\(\s*(\d{1,2})\s*[:/h]\s*(\d{2})\s*(?:" + _Ampm + r")?\s*\)"
    r"(?:\s*\(\s*" + _Ampm + r"\s*\))?",
    re.IGNORECASE,
)



_Hora24 = re.compile(r"^\s*(\d{1,2}):(\d{2})\s*$")
_Hora12 = re.compile(
    r"^\s*(\d{1,2})(?::(\d{2}))?\s*([ap])\.?\s*m\.?\s*$",
    re.IGNORECASE,
)


def NormalizarHora(Valor):
    """Acepta ``18:30`` o ``6:30 pm`` y devuelve (minutos, ``HH:MM``).

    Lanza ``ValueError`` si el texto no es una hora válida.
    """
    Texto = str(Valor or "").strip()
    Coincidencia = _Hora24.match(Texto)
    if Coincidencia:
        Hora, Minuto = int(Coincidencia.group(1)), int(Coincidencia.group(2))
        if Hora > 23 or Minuto > 59:
            raise ValueError(f"Hora inválida: {Valor!r}")
        return Hora * 60 + Minuto, f"{Hora:02d}:{Minuto:02d}"
    Coincidencia = _Hora12.match(Texto)
    if Coincidencia:
        Hora = int(Coincidencia.group(1))
        Minuto = int(Coincidencia.group(2) or 0)
        Sufijo = Coincidencia.group(3).lower()
        if not 1 <= Hora <= 12 or Minuto > 59:
            raise ValueError(f"Hora inválida: {Valor!r}")
        Hora = Hora % 12 + (12 if Sufijo == "p" else 0)
        return Hora * 60 + Minuto, f"{Hora:02d}:{Minuto:02d}"
    raise ValueError(f"Hora inválida: {Valor!r}")


def FormatearHora(Valor):
    """Devuelve una hora como ``6:30 pm``; acepta ``HH:MM`` o minutos."""
    if isinstance(Valor, (int, float)):
        Minutos = int(Valor)
    else:
        Minutos, _ = NormalizarHora(Valor)
    Hora, Minuto = divmod(Minutos, 60)
    Sufijo = "am" if Hora < 12 else "pm"
    return f"{Hora % 12 or 12}:{Minuto:02d} {Sufijo}"


def FormatearRango(Inicio, Fin):
    """Formato compacto de rango: ``6:30–7:10 pm`` o con ambos sufijos."""
    if Inicio in (None, "") or Fin in (None, ""):
        return ""
    MinutosInicio, _ = NormalizarHora(Inicio)
    MinutosFin, _ = NormalizarHora(Fin)
    SufijoInicio = "am" if MinutosInicio < 720 else "pm"
    SufijoFin = "am" if MinutosFin < 720 else "pm"
    DoceInicio = MinutosInicio // 60 % 12 or 12
    DoceFin = MinutosFin // 60 % 12 or 12
    if SufijoInicio == SufijoFin:
        return (f"{DoceInicio}:{MinutosInicio % 60:02d}–"
                f"{DoceFin}:{MinutosFin % 60:02d} {SufijoFin}")
    return (f"{DoceInicio}:{MinutosInicio % 60:02d} {SufijoInicio}–"
            f"{DoceFin}:{MinutosFin % 60:02d} {SufijoFin}")


def ExtraerHoras(Texto):
    Horas = []
    for Coincidencia in EtiquetaHora.finditer(Texto):
        Hora, Minuto = int(Coincidencia.group(1)), int(Coincidencia.group(2))
        Sufijo = (Coincidencia.group(3) or Coincidencia.group(4) or "").lower()
        if Minuto > 59:
            continue
        if Sufijo:
            if not 1 <= Hora <= 12:
                continue
            Hora = Hora % 12 + (12 if Sufijo == "p" else 0)
        elif Hora > 23:
            continue
        if (Hora, Minuto) not in Horas:
            Horas.append((Hora, Minuto))
    return sorted(Horas)


def MomentosDeNota(Fecha, Contenido, Ahora=None):
    Ahora = (Ahora or datetime.now()).replace(second=0, microsecond=0)
    try:
        Dia = datetime.strptime(Fecha, "%d/%m/%Y")
    except ValueError:
        return [], []
    Futuros, Pasados = [], []
    for Hora, Minuto in ExtraerHoras(Contenido):
        Momento = Dia.replace(hour=Hora, minute=Minuto)
        (Futuros if Momento >= Ahora else Pasados).append(Momento.strftime("%Y-%m-%d %H:%M"))
    return Futuros, Pasados


def ResumenNota(Contenido, MaxCar=200):
    Limpio = " ".join(EtiquetaHora.sub(" ", Contenido).split())
    return Limpio if len(Limpio) <= MaxCar else Limpio[:MaxCar - 1].rstrip() + "…"


def ArmarAviso(Contenido, FechaHora, Ahora=None):
    Ahora = Ahora or datetime.now()
    Momento = datetime.strptime(FechaHora, "%Y-%m-%d %H:%M")
    if (Ahora - Momento).total_seconds() > 180:
        Titulo = f"Venus · atrasado ({Momento.strftime('%d/%m %H:%M')})"
    else:
        Titulo = f"Venus · {Momento.strftime('%H:%M')}"
    return Titulo, ResumenNota(Contenido) or "Tienes una nota programada."