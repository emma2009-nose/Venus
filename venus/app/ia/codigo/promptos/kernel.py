"""Kernel de rutas de prompts: manifiesto -> plan compilado.

Una ruta declarativa dice qué fragmentos oficiales entran, con qué papel,
qué slots dinámicos espera y qué contrato de salida tiene. El compilador
valida las piezas requeridas, calcula hashes/tokens y devuelve un
``PromptPlan`` inmutable con la procedencia exacta.

No es un sustituto del compositor histórico: convive con él mientras las
rutas nuevas (agentes y subsistemas) se migran. Una pieza requerida que no
existe rompe la compilación; nunca se convierte en un prompt vacío.
"""
from __future__ import annotations

import hashlib
import json
import logging
from dataclasses import dataclass
from pathlib import Path

from . import catalogo
from .. import limites

RUTAS = catalogo.RUTA / "rutas"
_CACHE = {"firma": None, "rutas": {}}


class ErrorRuta(Exception):
    """La ruta no existe o no se pudo compilar."""


def _Sha(Texto):
    return hashlib.sha256(Texto.encode("utf-8")).hexdigest()


def _Firma():
    """Firma barata para invalidar la caché cuando cambian los manifiestos."""
    try:
        Partes = []
        for Ruta in sorted(RUTAS.glob("*.json")):
            Est = Ruta.stat()
            Partes.append((Ruta.name, Est.st_mtime_ns, Est.st_size))
        return tuple(Partes)
    except OSError:
        return ()


def Rutas():
    """Devuelve {id: manifiesto} de todas las rutas de ``ia/prompts/rutas``."""
    Firma = _Firma()
    if _CACHE["firma"] != Firma:
        Cargadas = {}
        for Ruta in sorted(RUTAS.glob("*.json")):
            try:
                Datos = json.loads(Ruta.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                logging.exception("No se pudo leer la ruta %s", Ruta)
                continue
            if not isinstance(Datos, dict) or not Datos.get("id"):
                logging.warning("Ruta sin id en %s", Ruta)
                continue
            Datos = dict(Datos)
            Datos["_archivo"] = str(Ruta.relative_to(catalogo.RUTA))
            Cargadas[Datos["id"]] = Datos
        _CACHE["firma"] = Firma
        _CACHE["rutas"] = Cargadas
    return _CACHE["rutas"]


def Ruta(Id):
    Datos = Rutas().get(Id)
    if Datos is None:
        raise ErrorRuta(f"No existe la ruta de prompt «{Id}»")
    return Datos


@dataclass(frozen=True)
class Componente:
    ref: str
    role: str
    texto: str
    sha: str
    origen: str
    tokens: int
    required: bool = True
    tipo: str = "static"
    slot: str = ""
    override: bool = False


@dataclass(frozen=True)
class PromptPlan:
    route_id: str
    version: str
    variant: str
    componentes: tuple
    tokens: int
    tokens_system: int
    tokens_user: int
    prefix_hash: str
    plan_hash: str
    output_contract: str
    qa_suite: str
    warnings: tuple
    source: str = ""

    @property
    def Texto(self):
        """Todo el plan aplanado, en orden. Es lo que usan los canales que
        aún no separan system/user."""
        return "\n\n".join(C.texto for C in self.componentes)

    @property
    def TextoSistema(self):
        return "\n\n".join(C.texto for C in self.componentes
                           if C.role == "system")

    @property
    def TextoUsuario(self):
        return "\n\n".join(C.texto for C in self.componentes
                           if C.role == "user")

    @property
    def mensajes(self):
        """Mensajes agrupados por rol contiguo (para API con system)."""
        Salida = []
        for C in self.componentes:
            if Salida and Salida[-1]["role"] == C.role:
                Salida[-1]["content"] += "\n\n" + C.texto
            else:
                Salida.append({"role": C.role, "content": C.texto})
        return Salida

    def fuente(self):
        """Procedencia legible: ruta, refs, hashes y tokens."""
        return {
            "route_id": self.route_id,
            "version": self.version,
            "variant": self.variant,
            "tokens": self.tokens,
            "prefix_hash": self.prefix_hash,
            "plan_hash": self.plan_hash,
            "output_contract": self.output_contract,
            "source": self.source,
            "componentes": [
                {"ref": C.ref, "role": C.role, "sha": C.sha,
                 "tokens": C.tokens, "tipo": C.tipo, "slot": C.slot,
                 "override": C.override}
                for C in self.componentes
            ],
            "warnings": list(self.warnings),
        }


def _Sustituir(Texto, Datos):
    for Clave, Valor in (Datos or {}).items():
        Texto = Texto.replace("<<" + str(Clave).upper() + ">>", str(Valor))
    return Texto


def Compilar(RutaId, Variante=None, Dinamicos=None, Seleccion=None,
             Variables=None):
    """Compila una ruta y devuelve un ``PromptPlan``.

    ``Variante`` se aplica a todos los fragmentos que no fijen una propia.
    ``Seleccion`` permite omitir piezas opcionales por ref (lista de refs que
    sí entran); las requeridas nunca se omiten. ``Dinamicos`` es {slot: texto}.
    """
    Datos = Ruta(RutaId)
    Variante = Variante if Variante is not None else Datos.get("variant")
    Variables = dict(Variables or {})
    Permitidas = set(Seleccion) if Seleccion is not None else None
    Dinamicos = dict(Dinamicos or {})
    Componentes = []
    Warnings = []
    Faltan = []

    for Parte in Datos.get("parts") or []:
        Ref = str(Parte.get("ref") or "")
        Requerida = bool(Parte.get("required", True))
        Role = str(Parte.get("role") or "system")
        if Permitidas is not None and Ref not in Permitidas and not Requerida:
            continue
        Var = Parte.get("variant", Variante)
        Texto, Origen, EsOverride = (
            catalogo.LeerConOrigen(Ref, Var) if Ref else ("", "", False))
        Texto = _Sustituir(Texto, Variables)
        if not Texto:
            if Requerida:
                Faltan.append(Ref or "(ref vacío)")
            else:
                Warnings.append(f"pieza opcional vacía: {Ref} ({Var})")
            continue
        Componentes.append(Componente(
            ref=Ref, role=Role, texto=Texto, sha=_Sha(Texto),
            origen=Origen or Ref,
            tokens=limites.contarTokens(Texto), required=Requerida,
            override=EsOverride))

    for D in sorted(Datos.get("dynamic") or [],
                    key=lambda X: -int(X.get("priority", 0))):
        Slot = str(D.get("slot") or "")
        Texto = _Sustituir(str(Dinamicos.get(Slot) or "").strip(), Variables)
        Requerida = bool(D.get("required", True))
        if not Texto:
            if Requerida:
                Faltan.append("dynamic:" + Slot)
            else:
                Warnings.append(f"slot dinámico opcional vacío: {Slot}")
            continue
        Componentes.append(Componente(
            ref="dynamic:" + Slot, role=str(D.get("role") or "user"),
            texto=Texto, sha=_Sha(Texto), origen="runtime",
            tokens=limites.contarTokens(Texto), required=Requerida,
            tipo="dynamic", slot=Slot))

    if Faltan:
        raise ErrorRuta(
            f"La ruta «{RutaId}» no se pudo compilar; faltan piezas requeridas: "
            + ", ".join(Faltan))

    Tokens = sum(C.tokens for C in Componentes)
    TokensSistema = sum(C.tokens for C in Componentes if C.role == "system")
    TokensUsuario = sum(C.tokens for C in Componentes if C.role == "user")
    Estaticos = [C for C in Componentes if C.tipo == "static"]
    Huella = _Sha(json.dumps({
        "route": RutaId, "version": Datos.get("version"),
        "variant": Variante or "", "componentes": [
            (C.ref, C.sha) for C in Estaticos]}, ensure_ascii=False))
    PlanHash = _Sha(json.dumps({
        "route": RutaId, "version": Datos.get("version"),
        "variant": Variante or "", "componentes": [
            (C.ref, C.sha) for C in Componentes]}, ensure_ascii=False))
    return PromptPlan(
        route_id=RutaId, version=str(Datos.get("version", "")),
        variant=str(Variante or ""), componentes=tuple(Componentes),
        tokens=Tokens, tokens_system=TokensSistema,
        tokens_user=TokensUsuario, prefix_hash=Huella, plan_hash=PlanHash,
        output_contract=str(Datos.get("output_contract", "")),
        qa_suite=str(Datos.get("qa_suite", "")), warnings=tuple(Warnings),
        source=str(Datos.get("_archivo", "")))
