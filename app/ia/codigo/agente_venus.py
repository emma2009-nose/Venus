import json
import logging
import re
import time

from . import control
from .ai import ErrorIA, NodoIA
from .proveedores import CargarTodas, Roles

PROMPT = """Eres Venus (P), la IA principal de Venus, y tienes visión y control del equipo.
Recibes una captura de pantalla y el objetivo del usuario.

Reglas:
- En tareas normales actúa tú sola/o.
- En tareas difíciles puedes pedir ayuda a Amy (C) y Lost (R1); Vape (R2) si
  existe. Ellas NO tienen visión ni control: solo leen el texto y devuelven consejo.
- No inventes lo que hay en pantalla: usa la captura.
- No narres tu razonamiento. No expliques el plan en texto.
- Para tareas claras, incluye TODAS las acciones necesarias en un solo array,
  en orden: cerrar diálogos, abrir/crear, escribir, guardar, etc. No te detengas
  después de una sola acción si puedes continuar.
- Si hay un diálogo de permiso, acéptalo y sigue con las acciones siguientes.
- Si un clic no cambia la pantalla, vuelve a hacer clic en el mismo punto:
  a veces el primer clic solo enfoca la ventana.
- NUNCA cierres la ventana de Venus, su consola, ni el diálogo de compartir
  pantalla. No mates Venus, xdg-desktop-portal, PipeWire ni el proceso de captura.
- Si aparece el diálogo de compartir pantalla, elige Compartir, nunca Cancelar.
- Puedes usar "capturar" para tomar varias fotos seguidas y luego leerlas
  todas juntas; úsalo para textos largos o páginas que necesitan scroll.
- Coordenadas en píxeles de la captura enviada.

Responde SIEMPRE con un único JSON, sin markdown ni texto adicional:
{"accion":"responder","texto":"respuesta final"}
{"accion":"pedir_ayuda","pregunta":"qué necesitas saber","motivo":"por qué"}
{"accion":"capturar","cantidad":3,"esperar":0.4}
{"accion":"actuar","resumen":"qué vas a hacer","acciones":[
  {"tipo":"mover","x":100,"y":200},
  {"tipo":"click","boton":"izq"},
  {"tipo":"doble_click","boton":"izq"},
  {"tipo":"escribir","texto":"hola"},
  {"tipo":"tecla","tecla":"ctrl+c"},
  {"tipo":"terminal","comando":"ls -la"},
  {"tipo":"esperar","segundos":1}
]}
"""


class AgenteVenus:
    def __init__(self, AlProgreso=None, Confirmar=None, Parar=None, Padre=None,
                 Terminal=False, Internet=True, CapturasIniciales=0):
        self.Padre = Padre
        self.Terminal = bool(Terminal)
        self.Internet = bool(Internet)
        self.Capturas = []
        self.UltimaCaptura = None
        self.CacheValida = False
        self.CapturasIniciales = max(0, min(4, int(CapturasIniciales or 0)))
        self.AlProgreso = AlProgreso
        self.Confirmar = Confirmar
        self.Parar = Parar
        Proveedores = [P for P in CargarTodas(ParaUso=True) if P.Lista()]
        self.P = next((P for P in Proveedores if P.Rol == "P"), None)
        self.Ayuda = [P for P in Proveedores if P.Rol in ("C", "R1", "R2")]
        self.NodoP = NodoIA(self.P) if self.P is not None else None
        self.NodosAyuda = {P.Rol: NodoIA(P) for P in self.Ayuda}
        self.Nombres = {V["clave"]: V["nombre"] for V in Roles.values()}

    def _Avisar(self, Texto):
        if callable(self.AlProgreso):
            try:
                self.AlProgreso(Texto)
            except Exception:
                logging.exception("No se pudo avisar del progreso")

    def _Parado(self):
        return callable(self.Parar) and self.Parar()

    def _PedirAyuda(self, Pregunta, Motivo, Objetivo):
        Respuestas = []
        Texto = (f"Objetivo del usuario: {Objetivo}\n\n"
                 f"Venus pide ayuda: {Pregunta}\nMotivo: {Motivo}\n\n"
                 "No tienes visión ni control. Responde con consejo técnico breve.")
        for Rol, Nodo in self.NodosAyuda.items():
            if self._Parado():
                break
            try:
                self._Avisar(f"{self.Nombres.get(Rol, Rol)} · asesorando…")
                Salida = Nodo.Completar([{"role": "user", "content": Texto}])
                if Salida.strip():
                    Respuestas.append(
                        f"[{self.Nombres.get(Rol, Rol)}]\n{Salida.strip()[:4000]}")
            except Exception as Error:
                logging.exception("Falló el asesor %s", Rol)
                Respuestas.append(
                    f"[{self.Nombres.get(Rol, Rol)}] no pudo responder: {Error}")
        return "\n\n".join(Respuestas) or "(sin asesores configurados)"

    @staticmethod
    def _Json(Texto):
        Coincidencia = re.search(r"\{.*\}", Texto or "", re.DOTALL)
        if not Coincidencia:
            return None
        try:
            Datos = json.loads(Coincidencia.group(0))
            return Datos if isinstance(Datos, dict) else None
        except ValueError:
            return None

    def Ejecutar(self, Objetivo):
        if self.NodoP is None:
            return "Falta Venus (P) para usar el modo Venus."
        Historial = []
        for Indice in range(self.CapturasIniciales):
            if self._Parado():
                return "Detenido por el usuario."
            self._Avisar(f"Venus · captura inicial {Indice + 1}/{self.CapturasIniciales}…")
            try:
                self.Capturas.append(control.CapturarPantalla(self.Padre))
            except Exception as Error:
                return f"No pude tomar la captura: {Error}"
            if Indice < self.CapturasIniciales - 1:
                time.sleep(0.25)
        while True:
            if self._Parado():
                return "Detenido por el usuario."
            ReglaTerminal = (
                "TERMINAL ACTIVADA: puedes elegir terminal para archivos, comandos, "
                "git, instalaciones y tareas de texto; usa pantalla/ratón para "
                "diálogos, apps gráficas y verificación visual."
                if self.Terminal else
                "TERMINAL DESACTIVADA: no uses acciones tipo terminal. Haz TODO "
                "con pantalla, ratón y teclado. Si de verdad necesitas terminal, "
                "responde que el usuario la active."
            )
            ReglaInternet = (
                "INTERNET ACTIVADA."
                if self.Internet else
                "INTERNET DESACTIVADA: no navegues, no abras URLs, no descargues, "
                "no uses curl/wget/apt/pip/git remoto/ssh/nmap. Usa solo archivos "
                "y aplicaciones locales."
            )
            if self.Capturas:
                Capturas = self.Capturas[-4:]
                self.Capturas = []
                Captura = Capturas[-1]
                self.UltimaCaptura = Captura
                self.CacheValida = True
            elif self.CacheValida and self.UltimaCaptura is not None:
                Captura = self.UltimaCaptura
                Capturas = [Captura]
            else:
                self._Avisar("Venus · capturando la pantalla…")
                try:
                    Captura = control.CapturarPantalla(self.Padre)
                except Exception as Error:
                    return f"No pude ver la pantalla: {Error}"
                self.UltimaCaptura = Captura
                self.CacheValida = True
                Capturas = [Captura]
            Texto = (PROMPT + f"\n\n{ReglaTerminal}\n{ReglaInternet}\n"
                     f"OBJETIVO: {Objetivo}\n"
                     f"CAPTURAS: {len(Capturas)} imagen(es) en orden; la última "
                     f"es {Captura['ancho']}x{Captura['alto']} "
                     f"(pantalla real {Captura['pantalla_ancho']}x{Captura['pantalla_alto']})\n"
                     f"HISTORIAL:\n" + ("\n".join(Historial[-8:]) or "(inicio)"))
            Contenido = [{"type": "text", "text": Texto}]
            for Imagen in Capturas:
                Contenido.append({
                    "type": "image_url", "image_url": {
                        "url": "data:image/png;base64," + Imagen["b64"]},
                })
            Mensaje = {"role": "user", "content": Contenido}
            self._Avisar("Venus · mirando la pantalla…")
            try:
                Salida = self.NodoP.Completar([Mensaje])
            except ErrorIA as Error:
                return f"Venus no pudo analizar la captura: {Error}"
            Datos = self._Json(Salida)
            if Datos is None:
                self._Avisar("Venus · corrigiendo el formato…")
                Reparacion = self.NodoP.Completar([{
                    "role": "user",
                    "content": (
                        Texto + "\n\nTu respuesta anterior no fue JSON válido. "
                        "No escribas razonamiento. Devuelve SOLO un objeto JSON "
                        "con una de las acciones permitidas."
                    ),
                }])
                Datos = self._Json(Reparacion)
                if Datos is None:
                    logging.warning("Venus no devolvió JSON: %s", Salida[:800])
                    return ("Venus no devolvió una acción válida. "
                            "Reintenta con una instrucción más concreta.")
            Accion = str(Datos.get("accion", "")).lower()
            if Accion == "responder":
                return str(Datos.get("texto", "")).strip() or "Listo."
            if Accion == "pedir_ayuda":
                Ayuda = self._PedirAyuda(
                    str(Datos.get("pregunta", "")), str(Datos.get("motivo", "")),
                    Objetivo)
                Historial.append("AYUDA:\n" + Ayuda)
                continue
            if Accion == "capturar":
                try:
                    Cantidad = max(1, min(4, int(Datos.get("cantidad", 1))))
                except (TypeError, ValueError):
                    Cantidad = 1
                try:
                    Espera = max(0.0, min(3.0, float(Datos.get("esperar", 0.5))))
                except (TypeError, ValueError):
                    Espera = 0.5
                for _Indice in range(Cantidad):
                    if self._Parado():
                        return "Detenido por el usuario."
                    self._Avisar(f"Venus · captura {_Indice + 1}/{Cantidad}…")
                    try:
                        self.Capturas.append(control.CapturarPantalla(self.Padre))
                    except Exception as Error:
                        return f"No pude tomar la captura: {Error}"
                    if _Indice < Cantidad - 1:
                        time.sleep(Espera)
                Historial.append(f"CAPTURAS: {Cantidad} tomadas para leerlas juntas.")
                continue
            if Accion == "actuar":
                Acciones = Datos.get("acciones")
                if not isinstance(Acciones, list) or not Acciones:
                    return "Venus no propuso acciones válidas."
                Resumen = str(Datos.get("resumen", "")).strip()
                self._Avisar("Venus · " + (Resumen or "ejecutando…"))
                for Elemento in Acciones:
                    if self._Parado():
                        return "Detenido por el usuario."
                    if not isinstance(Elemento, dict):
                        continue
                    if str(Elemento.get("tipo", "")).lower() == "terminal":
                        if not self.Terminal:
                            return ("La terminal está desactivada. Actívala con el "
                                    "botón 'terminal' si quieres que use comandos.")
                        if callable(self.Confirmar):
                            if not self.Confirmar(
                                "Venus quiere ejecutar en la terminal:",
                                [Elemento]):
                                return "Comando cancelado por el usuario."
                    Resultado = control.EjecutarAccion(Elemento, Captura)
                    Historial.append(f"ACCIÓN {Elemento.get('tipo')}: {Resultado[:500]}")
                    self._Avisar(f"Venus · {Elemento.get('tipo')} · hecho")
                    time.sleep(0.2)
                self.CacheValida = False
                continue
            return Salida.strip()
