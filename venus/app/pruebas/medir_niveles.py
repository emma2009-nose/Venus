"""Compara los cuatro niveles con la misma tarea.

Uso:
    python -m pruebas.medir_niveles "explica qué es un socket" normal

Recorre local8, local16, apiGratis y apiPago, lanza la misma petición con el
mismo modo y muestra, por nivel, las métricas de las llamadas de esa corrida.
Necesita las APIs configuradas en la app; no toca los prompts ni el chat.
"""
import os
import sys

from ia.codigo import limites, metricas
from ia.codigo.flujo import Orquestador


def _texto(Lineas):
    return "\n".join(Lineas)


def main():
    Pregunta = sys.argv[1] if len(sys.argv) > 1 else (
        "Explica en cinco líneas qué es una API y da un ejemplo.")
    Modo = sys.argv[2] if len(sys.argv) > 2 else "normal"
    if Modo not in ("normal", "profesor", "generacion", "venus"):
        print("Modo inválido. Usa normal, profesor, generacion o venus.")
        return 2

    Antes = len(metricas.leerMetricas())
    Filas = []
    for Nivel in limites.niveles:
        os.environ["VENUS_NIVEL"] = Nivel
        try:
            Respuesta = Orquestador(Modo).Preguntar(Pregunta)
            Estado = "ok"
            TokensSalida = limites.contarTokens(Respuesta)
        except Exception as Error:
            Estado = f"error: {Error}"
            TokensSalida = 0
        Filas.append((Nivel, Estado, TokensSalida))

    Nuevas = metricas.leerMetricas()[Antes:]
    print(f"Tarea: {Pregunta!r} · modo {Modo}\n")
    print("NIVEL      ESTADO   SALIDA")
    for Nivel, Estado, TokensSalida in Filas:
        print(f"{Nivel:<10} {Estado:<8} {TokensSalida}")

    print("\nLLAMADAS  PROMPT  LATENCIA  REGLAS")
    for Nivel in limites.niveles:
        Propias = [M for M in Nuevas if M.get("nivel") == Nivel]
        if not Propias:
            print(f"{Nivel:<10} 0")
            continue
        Llamadas = len(Propias)
        Tokens = sum(M.get("tokensPrompt", 0) for M in Propias) // Llamadas
        Ms = sum(M.get("ms", 0) for M in Propias) // Llamadas
        Ok = sum(M.get("reglasOk", 0) for M in Propias)
        Total = sum(M.get("reglasTotal", 0) for M in Propias)
        Porcentaje = round(100 * Ok / Total) if Total else 0
        print(f"{Nivel:<10} {Llamadas:<8} {Tokens:<6} {Ms:<8} {Porcentaje}%")

    print("\nDetalle por llamada:")
    for Metrica in Nuevas:
        print(f"  {Metrica['nivel']:<10} {Metrica['rol']:<3} "
              f"{Metrica['paso']:<14} {Metrica['tokensPrompt']:>5} tok "
              f"{Metrica['ms']:>6} ms  reglas {Metrica['reglasOk']}/"
              f"{Metrica['reglasTotal']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
