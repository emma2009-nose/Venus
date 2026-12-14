import tkinter.font as tkfont

from ... import config

ESPACIOS = (8, 16, 24, 32, 48, 64, 96)

_ROLES = {
    "marca": (("DejaVu Serif Condensed", "DejaVu Serif", "Georgia"), 16, "bold"),
    "hero": (("DejaVu Serif Condensed", "DejaVu Serif", "Georgia"), 34, "bold"),
    "saludo": (("DejaVu Serif Condensed", "DejaVu Serif", "Georgia"), 20, "bold"),
    "titulo": (("DejaVu Serif Condensed", "DejaVu Serif", "Georgia"), 16, "bold"),
    "tituloGrande": (("DejaVu Serif Condensed", "DejaVu Serif", "Georgia"), 22, "bold"),
    "subtitulo": (("DejaVu Sans", "Liberation Sans", "Segoe UI"), 10, "normal"),
    "cuerpo": (("DejaVu Sans", "Liberation Sans", "Segoe UI"), 10, "normal"),
    "cuerpoFuerte": (("DejaVu Sans", "Liberation Sans", "Segoe UI"), 10, "bold"),
    "pequeno": (("DejaVu Sans", "Liberation Sans", "Segoe UI"), 9, "normal"),
    "dato": (("DejaVu Sans Mono", "Cascadia Mono", "Consolas", "Liberation Mono"), 8, "normal"),
    "datoFuerte": (("DejaVu Sans Mono", "Cascadia Mono", "Consolas", "Liberation Mono"), 8, "bold"),
}

_Familias = None


def _familias():
    global _Familias
    if _Familias is None:
        try:
            _Familias = {F.lower(): F for F in tkfont.families()}
        except Exception:
            _Familias = {}
    return _Familias


def _familia(Candidatas):
    Familias = _familias()
    for Candidata in Candidatas:
        if Candidata.lower() in Familias:
            return Familias[Candidata.lower()]
    return Candidatas[0]


def Fuente(Rol="cuerpo"):
    Candidatas, Tamano, Peso = _ROLES.get(Rol, _ROLES["cuerpo"])
    return (_familia(Candidatas), Tamano, Peso)


def AnchoTexto(Widget, Texto, Rol="cuerpo"):
    FuenteTk = tkfont.Font(root=Widget, font=Fuente(Rol))
    return FuenteTk.measure(Texto)


def AltoTexto(Widget, Rol="cuerpo"):
    FuenteTk = tkfont.Font(root=Widget, font=Fuente(Rol))
    return FuenteTk.metrics("linespace")


def Recortar(Widget, Texto, Ancho, Rol="cuerpo"):
    """Recorta Texto con «…» para que quepa en Ancho píxeles."""
    Texto = str(Texto)
    if AnchoTexto(Widget, Texto, Rol) <= Ancho:
        return Texto
    while len(Texto) > 1 and AnchoTexto(Widget, Texto + "…", Rol) > Ancho:
        Texto = Texto[:-1]
    return Texto + "…"


def Paleta():
    Base = config.Paletas.get(config.TemaActivo, config.Paletas["oscuro"])
    return {
        "fondo": Base["fondo"],
        "superficie": Base.get("superficie", Base["panel"]),
        "borde": Base["borde"],
        "bordeFuerte": Base.get("bordeFuerte", Base["colorSeleccion"]),
        "texto": Base["colorTexto"],
        "medio": Base.get("textoMedio", Base["apagado"]),
        "bajo": Base.get("textoBajo", Base["apagado"]),
        "oro": Base.get("oro", Base["lila"]),
        "oroOscuro": Base.get("oroOscuro", Base["botonResaltado"]),
        "verde": Base.get("verde", Base["colorExito"]),
        "rojo": Base.get("rojo", Base["colorError"]),
        "oscuro": Base["oscuro"],
        "desactivado": Base["desactivado"],
        "tema": config.TemaActivo,
    }


def Escala(Widget):
    try:
        return max(1.0, Widget.winfo_fpixels("1i") / 96.0)
    except Exception:
        return 1.0


def u(Widget, Valor):
    return int(round(Valor * Escala(Widget)))
