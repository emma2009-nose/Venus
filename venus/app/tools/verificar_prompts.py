"""Verificador del catálogo de prompts (ia/prompts/).

No se fía de nadie: recorre las capas que el código pide de verdad, comprueba
que existen y no están vacías, mide tokens contra el presupuesto de cada nivel,
detecta variantes invertidas y texto repetido entre capas, y deja un manifiesto
con el sha256 de cada archivo para que un cambio posterior sea detectable.

    python tools/verificar_prompts.py              # informe
    python tools/verificar_prompts.py --dump       # + prompts montados en prompts_debug/
    python tools/verificar_prompts.py --manifest   # reescribe prompts.manifest.json

Sale con código 1 si falta una pieza, está vacía o tiene BOM/CRLF.
"""
import argparse
import hashlib
import json
import re
import sys
import unicodedata
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from ia.codigo import biblioteca, limites, prompt_especial, prompt_ingles  # noqa: E402
from ia.codigo.promptos import catalogo, kernel  # noqa: E402
from ia.codigo import terminal_guia  # noqa: E402

VARIANTES = ("corta", "completa")

# Cada pieza declarada aquí es una que el código puede pedir en tiempo de uso.
PIEZAS = [
    ("comun/reglas_base", lambda v: biblioteca.ReglasBase(v)),
    ("comun/reglas_web", lambda v: biblioteca.ReglasWeb(v)),
    ("roles/P", lambda v: biblioteca.PromptRol("P", v)),
    ("roles/R1", lambda v: biblioteca.PromptRol("R1", v)),
    ("roles/R2", lambda v: biblioteca.PromptRol("R2", v)),
    ("roles/C", lambda v: biblioteca.PromptRol("C", v)),
    ("modos/normal", lambda v: biblioteca.PromptModo("normal", v)),
    ("modos/profesor", lambda v: biblioteca.PromptModo("profesor", v)),
    ("modos/generar", lambda v: biblioteca.PromptModo("generacion", v)),
    ("modos/venus", lambda v: biblioteca.PromptModo("venus", v)),
    ("herramientas/agente", lambda v: biblioteca.PromptHerramienta("agente", v)),
    ("herramientas/buscarInfo_normal",
     lambda v: catalogo.Leer("normal/buscarInfo", v)),
    ("herramientas/agente_terminal",
     lambda v: biblioteca.PromptAgenteTerminal(v)),
    ("herramientas/habilidades",
     lambda v: biblioteca.PromptHerramienta("habilidades", v)),
    ("herramientas/vision", lambda v: biblioteca.PromptHerramienta("vision", v)),
    ("herramientas/mouse", lambda v: biblioteca.PromptHerramienta("mouse", v)),
    ("herramientas/terminal",
     lambda v: biblioteca.PromptHerramienta("terminal", v)),
    ("herramientas/EscribirCodigo",
     lambda v: biblioteca.PromptHerramienta("EscribirCodigo", v)),
    ("manuales/universal", lambda v: biblioteca.Manual("universal", v)),
    ("manuales/nucleo",
     lambda v: catalogo.Leer("profesor/P/rol/generar/nucleo/nucleo", v)),
    ("manuales/redTeam", lambda v: biblioteca.Manual("red", v)),
    ("manuales/blueTeam", lambda v: biblioteca.Manual("blue", v)),
    ("manuales/auditor_red", lambda v: biblioteca.Auditor("red", v)),
    ("manuales/auditor_blue", lambda v: biblioteca.Auditor("blue", v)),
    ("manuales/selector", lambda v: biblioteca.SelectorManual(v)),
    ("herramientas/terminal_lectura",
     lambda v: biblioteca.PromptPermisoTerminal("lectura", v)),
    ("herramientas/terminal_escritura",
     lambda v: biblioteca.PromptPermisoTerminal("escritura", v)),
    ("herramientas/terminal_completo",
     lambda v: biblioteca.PromptPermisoTerminal("completo", v)),
    ("terminal/bash (guía)", lambda v: terminal_guia.TextoGuia()),
    ("activables/razonamiento2", lambda v: prompt_especial.TextoRazonamiento2()),
    ("activables/ingles", lambda v: prompt_ingles.TextoIngles(1)),
]

# Piezas cuya variante corta no existe a propósito (se usa la completa).
SIN_VARIANTE = {"herramientas/habilidades", "manuales/selector",
                "terminal/bash (guía)", "activables/razonamiento2",
                "activables/ingles"}

TOK = limites.contarTokens


def _normalizar(Texto):
    return " ".join(unicodedata.normalize("NFKC", Texto or "").split())


def _parrafos(Texto):
    for Bloque in (Texto or "").split("\n\n"):
        Limpio = _normalizar(Bloque)
        if len(Limpio) >= 90:
            yield Limpio


def revisar_piezas():
    """Existe / vacía / tokens por variante."""
    Filas, Faltan, Vacias = [], [], []
    for Nombre, Cargar in PIEZAS:
        Cuenta = {}
        for Variante in VARIANTES:
            Texto = Cargar(Variante)
            Cuenta[Variante] = TOK(Texto)
            if not Texto.strip():
                if Variante == "completa":
                    Faltan.append(Nombre)
                elif Nombre not in SIN_VARIANTE:
                    Vacias.append(f"{Nombre} [{Variante}]")
        Filas.append((Nombre, Cuenta["corta"], Cuenta["completa"]))
    return Filas, Faltan, Vacias


def revisar_archivos():
    """BOM, CRLF, no-UTF8 y ficheros vacíos en disco."""
    Problemas = []
    for Ruta in sorted(biblioteca.Ruta.rglob("*")):
        if not Ruta.is_file():
            continue
        Relativa = Ruta.relative_to(biblioteca.Ruta).as_posix()
        Datos = Ruta.read_bytes()
        if not Datos.strip():
            Problemas.append((Relativa, "vacío"))
            continue
        try:
            Texto = Datos.decode("utf-8")
        except UnicodeDecodeError:
            Problemas.append((Relativa, "no es UTF-8"))
            continue
        if Texto.startswith("\ufeff"):
            Problemas.append((Relativa, "BOM al inicio"))
        if "\r\n" in Texto:
            Problemas.append((Relativa, "saltos CRLF"))
        if "\t" in Texto:
            Problemas.append((Relativa, "tabuladores"))
    return Problemas


def revisar_variantes(Filas):
    """corta > completa indica que la variante barata es la cara."""
    Avisos = []
    for Nombre, Corta, Completa in Filas:
        if Nombre in SIN_VARIANTE or not Corta or not Completa:
            continue
        if Corta > Completa:
            Avisos.append(f"{Nombre}: corta={Corta} > completa={Completa} tok")
    return Avisos


def revisar_presupuesto():
    """¿Cabe el prompt fijo de cada nivel? (Capa P por modo y familia)."""
    Filas = []
    for Nivel in limites.niveles:
        Variante = limites.varianteDe(Nivel)
        Tope = limites.presupuestoDe(Nivel)
        for Modo in ("normal", "profesor", "venus", "generacion"):
            Familias = ("universal", "red") if Modo == "generacion" else (None,)
            for Familia in Familias:
                Texto = biblioteca.Capa("P", Modo, Familia, Variante=Variante)
                Filas.append((Nivel, Modo, Familia, TOK(Texto), Tope))
    return Filas


def revisar_duplicados(Filas):
    """Párrafos largos repetidos inesperadamente entre capas.

    El núcleo red/blue es un fragmento compartido a propósito y la ruta
    generacion reutiliza el modo profesor; esos dos casos no son duplicados
    accidentales.
    """
    Apariciones = {}
    Nucleo = set(_parrafos(catalogo.Leer(
        "profesor/P/rol/generar/nucleo/nucleo", "completa")))
    for Nombre, _Corta, _Completa in Filas:
        Cargar = dict(PIEZAS)[Nombre]
        for Parrafo in set(_parrafos(Cargar("completa"))):
            if Parrafo in Nucleo or Parrafo.startswith("[NÚCLEO RED/BLUE]"):
                continue
            Apariciones.setdefault(Parrafo, set()).add(Nombre)
    Repetidos = []
    for P, Capas in Apariciones.items():
        if len(Capas) < 2:
            continue
        if Capas == {"modos/generar", "modos/profesor"}:
            continue
        Repetidos.append((P, sorted(Capas)))
    Repetidos.sort(key=lambda X: -len(X[0]))
    return Repetidos


def revisar_duplicados_archivos():
    """Archivos .txt con contenido idéntico (deben ser un solo fragmento)."""
    Grupos = {}
    try:
        Rutas = sorted(biblioteca.Ruta.rglob("*.txt"))
    except OSError:
        return []
    for Ruta in Rutas:
        try:
            Huella = hashlib.sha256(Ruta.read_bytes()).hexdigest()
        except OSError:
            continue
        Grupos.setdefault(Huella, []).append(
            str(Ruta.relative_to(biblioteca.Ruta)))
    return [sorted(G) for G in Grupos.values() if len(G) > 1]


def revisar_rutas():
    """Valida que todos los manifiestos compilen y no dejen marcadores."""
    Errores = []
    for Id in sorted(kernel.Rutas()):
        Datos = kernel.Ruta(Id)
        Dinamicos = {str(D.get("slot")): "DINAMICO"
                     for D in (Datos.get("dynamic") or [])}
        try:
            Plan = kernel.Compilar(Id, Dinamicos=Dinamicos)
        except Exception as E:
            Errores.append(f"{Id}: {E}")
            continue
        Marcas = sorted(set(re.findall(r"<<[A-Z0-9_]+>>", Plan.Texto)))
        if Marcas:
            try:
                Plan = kernel.Compilar(
                    Id, Dinamicos=Dinamicos,
                    Variables={M[2:-2]: "VALOR" for M in Marcas})
            except Exception as E:
                Errores.append(f"{Id}: variables: {E}")
                continue
            Restantes = re.findall(r"<<[A-Z0-9_]+>>", Plan.Texto)
            if Restantes:
                Errores.append(f"{Id}: marcadores sin resolver {Restantes}")
    return Errores, len(kernel.Rutas())


def manifiesto(Destino):
    Datos = {}
    for Ruta in sorted(biblioteca.Ruta.rglob("*")):
        if not Ruta.is_file():
            continue
        Relativa = Ruta.relative_to(biblioteca.Ruta).as_posix()
        Datos[Relativa] = {
            "sha256": hashlib.sha256(Ruta.read_bytes()).hexdigest(),
            "tokens": TOK(Ruta.read_text(encoding="utf-8", errors="replace")),
        }
    Destino.write_text(json.dumps(Datos, indent=2, ensure_ascii=False) + "\n",
                       encoding="utf-8")
    return len(Datos)


def volcar(Piezas):
    """Escribe los prompts montados para poder leerlos tal cual."""
    Salida = RAIZ / "prompts_debug"
    Salida.mkdir(exist_ok=True)
    Casos = [("P", "venus", None), ("P", "generacion", "red"),
             ("R1", "generacion", "red"), ("C", "generacion", "universal")]
    Escritos = []
    for Rol, Modo, Familia in Casos:
        for Variante in VARIANTES:
            Texto = biblioteca.Capa(Rol, Modo, Familia, Variante=Variante)
            Nombre = f"{Rol}_{Modo}_{Familia or 'na'}_{Variante}.txt"
            Cabecera = (f"# capa montada: Rol={Rol} Modo={Modo} "
                        f"Familia={Familia} Variante={Variante}\n"
                        f"# tokens={TOK(Texto)}\n"
                        f"{'=' * 70}\n\n")
            (Salida / Nombre).write_text(Cabecera + Texto + "\n",
                                         encoding="utf-8")
            Escritos.append(Nombre)
    return Escritos


def main():
    Ap = argparse.ArgumentParser()
    Ap.add_argument("--dump", action="store_true")
    Ap.add_argument("--manifest", action="store_true")
    Args = Ap.parse_args()

    Filas, Faltan, Vacias = revisar_piezas()
    Archivos = revisar_archivos()
    Invertidas = revisar_variantes(Filas)
    Presupuesto = revisar_presupuesto()
    Duplicados = revisar_duplicados(Filas)
    DuplicadosArchivo = revisar_duplicados_archivos()
    ErroresRutas, TotalRutas = revisar_rutas()

    print(f"catálogo: {biblioteca.Ruta}")
    print(f"versión:  {biblioteca.Version()}")
    print()
    print(f"{'pieza':32} {'corta':>7} {'completa':>9}")
    for Nombre, Corta, Completa in Filas:
        print(f"{Nombre:32} {Corta:7} {Completa:9}")

    print()
    print("== presupuesto (prompt fijo de P) ==")
    for Nivel, Modo, Familia, Tokens, Tope in Presupuesto:
        Estado = "ok" if Tokens <= Tope else "NO CABE"
        Nombre = f"{Modo}/{Familia}" if Familia else Modo
        print(f"{Nivel:10} {Nombre:22} {Tokens:6}/{Tope:<6} {Estado}")

    Gravisimos = []
    if Faltan:
        Gravisimos.append("piezas que el código pide y no existen")
        for Nombre in Faltan:
            print(f"\n  FALTA: {Nombre}")
    if Vacias:
        Gravisimos.append("variantes cortas vacías (usarían la completa)")
        for Nombre in Vacias:
            print(f"\n  VACÍA: {Nombre}")
    if Archivos:
        Gravisimos.append("problemas en archivos")
        for Nombre, Problema in Archivos:
            print(f"\n  ARCHIVO {Nombre}: {Problema}")
    if DuplicadosArchivo:
        Gravisimos.append("archivos de prompt duplicados")
        for Grupo in DuplicadosArchivo:
            print("\n  DUPLICADO: " + " = ".join(Grupo))
    if ErroresRutas:
        Gravisimos.append("rutas del Kernel con errores")
        for Error in ErroresRutas:
            print(f"\n  RUTA: {Error}")

    print(f"\n  rutas del Kernel compiladas: {TotalRutas}")

    if Invertidas:
        print("\n  AVISO variante barata más cara que la completa:")
        for Aviso in Invertidas:
            print(f"    {Aviso}")

    if Duplicados:
        print(f"\n  AVISO {len(Duplicados)} párrafos repetidos entre capas:")
        for Parrafo, Capas in Duplicados[:6]:
            print(f"    {' + '.join(Capas)}: {Parrafo[:70]}…")

    if Args.dump:
        print("\n== volcado ==")
        for Nombre in volcar(PIEZAS):
            print(f"  prompts_debug/{Nombre}")

    if Args.manifest:
        Destino = biblioteca.Ruta / "prompts.manifest.json"
        Cuantos = manifiesto(Destino)
        print(f"\nmanifiesto: {Cuantos} archivos → {Destino}")

    print()
    if Gravisimos:
        print("RESULTADO: FALLO — " + "; ".join(Gravisimos))
        return 1
    AvisosContenido = len(Invertidas) + len(Duplicados)
    AvisosPresupuesto = any(F[3] > F[4] for F in Presupuesto)
    if AvisosContenido:
        print(f"RESULTADO: OK con avisos ({AvisosContenido} de contenido)")
    elif AvisosPresupuesto:
        print("RESULTADO: OK con avisos de presupuesto")
    else:
        print("RESULTADO: OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
