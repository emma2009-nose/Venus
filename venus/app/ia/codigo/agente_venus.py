import logging
import re
import time
import webbrowser
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlparse

from . import biblioteca, contrato, control, limites, metricas
from .agente_terminal import CONTRATO_WEB, ComandoDeTexto
from .contratos import EntornoLocal
from .promptos import kernel
from .ai import ErrorIA, NodoIA
from . import proveedores
from .proveedores import CargarTodas, Roles
from .tareas import ClasificarTarea
from .prompt_ingles import TextoIngles
from .terminal_guia import Sistema

PROMPT_RESPALDO = biblioteca.Fragmento(
    "agentes/runtime/fallback_agente_local")
REGLAS_TAREA_VISUAL = biblioteca.Fragmento(
    "agentes/runtime/tarea_visual", Bloque=True)
REGLAS_TAREA_HIBRIDA = biblioteca.Fragmento(
    "agentes/runtime/tarea_hibrida", Bloque=True)
ORDEN_HERRAMIENTAS = biblioteca.Fragmento(
    "agentes/runtime/orden_herramientas", Bloque=True)
CONTRATO_WEB_VENUS = biblioteca.Fragmento(
    "agentes/runtime/contrato_venus", Bloque=True)
CONTRATO_WEB_GEMINI = biblioteca.Fragmento(
    "agentes/runtime/contrato_gemini", Bloque=True)

_ANUNCIOS = ("abriendo", "voy a ", "ahora abro", "estoy abriendo", "procedo",
             "déjame", "dejame", "intentando", "abriré", "abrire")

#: Proveedores a los que ya se les rechazó/falló la pantalla en esta sesión.
_VISION_RECHAZADA = set()


_PIDE_TERMINAL = re.compile(
    r"(escritorio|archivo|carpeta|descarga|mueve|copia|renombra|borra|"
    r"elimina|lista|muestra|qu[eé] hay|encuentra|busca|instala|ejecuta|"
    r"terminal|comando|/home/|\.zip\b)", re.IGNORECASE)


def _PideTerminal(Texto):
    return bool(_PIDE_TERMINAL.search(Texto or ""))


def _PareceAnuncio(Texto):
    """True si el texto anuncia una acción en vez de ejecutarla."""
    Bajo = (Texto or "").lower()
    return any(Frase in Bajo for Frase in _ANUNCIOS)



class AgenteVenus:
    MaxPasos = 20

    def __init__(self, AlProgreso=None, Confirmar=None, Parar=None, Padre=None,
                 Terminal=False, Internet=True, CapturasIniciales=0,
                 Ingles=False, NivelIngles=1, HistorialChat=None, Vision=False,
                 Acceso="escritura", Adjuntos=None):
        self.Padre = Padre
        self.Terminal = bool(Terminal)
        self.Acceso = (Acceso if Acceso in control.NIVELES_PERMISO
                       else "escritura")
        self.Vision = bool(Vision)
        self._VisionFalló = False
        self._VisionRechazada = False
        self.Internet = bool(Internet)
        self.HistorialChat = list(HistorialChat or [])
        self.Capturas = []
        self.UltimaCaptura = None
        self.CacheValida = False
        self.CapturasIniciales = max(0, min(4, int(CapturasIniciales or 0)))
        self.Ingles = bool(Ingles)
        self.NivelIngles = max(1, min(3, int(NivelIngles or 1)))
        self.AlProgreso = AlProgreso
        self.Confirmar = Confirmar
        self.Parar = Parar
        Proveedores = [P for P in CargarTodas(ParaUso=True) if P.Lista()]
        self.P = next((P for P in Proveedores if P.Rol == "P"), None)
        self.NodoP = NodoIA(self.P) if self.P is not None else None
        self.EsWeb = bool(getattr(self.NodoP, "EsWeb", False))
        Motor = getattr(self.NodoP, "Motor", None)
        Adaptador = getattr(Motor, "A", {}) or {}
        self.SitioWeb = str(Adaptador.get("sitio") or "").lower()
        Admite = getattr(self.NodoP, "AdmiteImagenes", None)
        if Admite is None:
            if self.EsWeb:
                Motor = getattr(self.NodoP, "Motor", None)
                Adaptador = getattr(Motor, "A", {}) or {}
                Admite = bool(Adaptador.get("subir")
                              or Adaptador.get("pasos_subir"))
            else:
                Admite = True
        self.AdmiteImagenes = bool(Admite)
        self._VisionAprendida = False
        self._AdjuntosPendientes = list(Adjuntos or [])
        self.MaxPasos = 20 if self.EsWeb else 10
        self._ClaveVision = getattr(self.P, "Id", None)
        # La capacidad depende del proveedor, no de un rechazo anterior.
        self.VisionCapaz = bool(self.AdmiteImagenes)
        self.Nivel = (limites.nivelDeProveedor(self.P) if self.P is not None
                      else "apiGratis")
        if limites.esLocal(self.Nivel):
            limites.configurarOllama()
        self.IgnorarPropio = False
        if self.NodoP is not None and self.NodoP.Prompts:
            self.IgnorarPropio = biblioteca.EsPromptBiblioteca(
                self.NodoP.Prompts[0], "P")
        self.Ayuda = []
        self.NodosAyuda = {}
        if not self.EsWeb:
            for Proveedor in Proveedores:
                if Proveedor.Rol in ("C", "R1", "R2"):
                    try:
                        self.NodosAyuda[Proveedor.Rol] = NodoIA(Proveedor)
                    except Exception:
                        logging.exception("No se pudo cargar el asesor %s",
                                         Proveedor.Rol)
        self.InstruccionesPrompt = self._CompilarRutaAgente()
        self.Nombres = {V["clave"]: V["nombre"] for V in Roles.values()}
        self.Resumen = ""
        self.Pasos = 0
        self.Acciones = []
        self._Ejecutor = None
        self._Pendiente = None
        self._VueltasPendiente = 0

    def _CompilarRutaAgente(self):
        """Carga el prompt oficial del agente desde su ruta del Kernel."""
        self.RutaAgente = "agent.web" if self.EsWeb else "agent.local"
        try:
            Seleccion = (["agentes/formato_ayuda"]
                         if self.NodosAyuda else [])
            self.PlanAgente = kernel.Compilar(
                self.RutaAgente,
                Seleccion=Seleccion,
                Dinamicos=({"entorno_local": EntornoLocal()}
                           if not self.EsWeb else None))
            return self.PlanAgente.Texto
        except kernel.ErrorRuta:
            logging.exception("No se pudo compilar la ruta %s", self.RutaAgente)
            self.PlanAgente = None
            return PROMPT_RESPALDO

    def _Avisar(self, Texto):
        if callable(self.AlProgreso):
            try:
                self.AlProgreso(Texto)
            except Exception:
                logging.exception("No se pudo avisar del progreso")

    def _PermitirTerminal(self, Comando):
        """Aplica el nivel elegido: lectura, escritura o completo."""
        if self.Acceso == "lectura":
            if control.EsComandoLectura(Comando):
                return True
            self._Avisar("Venus · bloqueado (solo lectura)")
            return False
        if self.Acceso == "completo":
            # REGLA DE VENUS: con Acceso completo NUNCA se pide confirmación
            # para ejecutar un comando.
            return True
        # REGLA DE VENUS: con Escritura en el espacio de trabajo NUNCA se
        # pide confirmación dentro del espacio; SOLO si el comando sale de él.
        if control.EsComandoLectura(Comando):
            return True
        if not control.RequiereConfirmacionTerminal(Comando, self.Acceso):
            return True
        if not callable(self.Confirmar):
            return False
        return bool(self.Confirmar(
            "Venus quiere ejecutar fuera del espacio de trabajo:",
            [{"tipo": "terminal", "comando": Comando, "peligroso": True}]))

    def _PerderVision(self):
        """El permiso o la captura dejó de ser válidos; se puede reintentar."""
        self.Vision = False
        self._VisionFalló = True
        self._VisionRechazada = True
        self.Capturas = []
        self.CacheValida = False

    def _PedirVision(self, Forzar=False):
        """Permiso de pantalla bajo demanda; False = seguir en terminal."""
        if self.Vision and not Forzar:
            return True
        if not self.VisionCapaz:
            return False
        self._Avisar("Venus · pidiendo permiso para ver la pantalla…")
        try:
            Autorizado = control.AutorizarCaptura(self.Padre, Espera=10)
        except Exception:
            logging.exception("Falló el permiso de pantalla")
            Autorizado = False
        if not Autorizado:
            self._PerderVision()
            self._Avisar("Venus · sin pantalla; sigo con terminal…")
            return False
        self.Vision = True
        self._VisionFalló = False
        self._VisionRechazada = False
        self.Capturas = []
        self.CacheValida = False
        self._Avisar("Venus · pantalla autorizada…")
        return True

    def _VisionDeReserva(self):
        """El modelo web no pidió la captura: la pido yo y reintento.

        Se usa solo después de una negativa. Así el permiso de pantalla sigue
        siendo perezoso y las IAs que sí obedecen el contrato no cambian.
        """
        if self.Vision or not self.VisionCapaz:
            return False
        self._Avisar("Venus · la IA no pidió la pantalla; la pido yo…")
        if not self._PedirVision(Forzar=True):
            return False
        self._NudgeVision = True
        return True

    def _Parado(self):
        return callable(self.Parar) and self.Parar()

    def _Consultar(self, Rol, Texto):
        Nodo = self.NodosAyuda[Rol]
        Nombre = self.Nombres.get(Rol, Rol)
        try:
            Extra = None
            Prompts = Nodo.Prompts
            Ignorar = bool(Prompts) and biblioteca.EsPromptBiblioteca(Prompts[0], Rol)
            Propio = bool(Prompts) and not Ignorar
            NivelAsesor = limites.nivelDeProveedor(Nodo.Proveedor)
            if not Propio:
                Extra = biblioteca.Capa(
                    Rol, "venus", ConRol=Ignorar or not Prompts,
                    Variante=limites.varianteDe(NivelAsesor))
            Texto = limites.limitarTexto(
                Texto, NivelAsesor,
                tokensReservados=limites.contarTokens(Extra or ""))
            Salida = Nodo.Completar([{"role": "user", "content": Texto}],
                                    SistemaExtra=Extra,
                                    IgnorarPrompts=Ignorar)
            return limites.recortarATokens((Salida or "").strip(), 1000, "final")
        except Exception as Error:
            logging.exception("Falló el asesor %s", Rol)
            return f"(no pudo responder: {Error})"

    def _Ronda(self, Textos):
        """Consulta a todos los asesores a la vez; Textos = {Rol: prompt}."""
        Resultados = {}
        if not Textos:
            return Resultados
        with ThreadPoolExecutor(max_workers=len(Textos)) as Ejecutor:
            Futuros = {Rol: Ejecutor.submit(self._Consultar, Rol, T)
                       for Rol, T in Textos.items()}
            for Rol, Futuro in Futuros.items():
                Resultados[Rol] = Futuro.result()
        return Resultados

    def _Discutir(self, Pregunta, Motivo, Objetivo):
        """R y C discuten la respuesta: ronda 1 (cada uno responde) y ronda 2
        (cada uno lee a los demás y confirma, objeta o corrige). C unifica."""
        if not self.NodosAyuda:
            return "(sin asesores configurados)"
        Base = (f"Objetivo del usuario: {Objetivo}\n\n"
                f"Venus pide ayuda: {Pregunta}\nMotivo: {Motivo}\n\n"
                "No tienes visión ni control. Responde con consejo técnico breve.")
        Rol1 = {
            Rol: Base + ("\nTu rol: REVISAR. Señala errores y riesgos."
                         if Rol in ("R1", "R2") else
                         "\nTu rol: UNIFICAR. Da una propuesta clara y verificable.")
            for Rol in self.NodosAyuda
        }
        self._Avisar("R y C · discutiendo la respuesta (ronda 1)…")
        Primera = self._Ronda(Rol1)
        if self._Parado():
            return "(consulta detenida)"
        if len(Primera) > 1:
            Rol2 = {}
            for Rol in self.NodosAyuda:
                Otros = "\n\n".join(
                    f"[{self.Nombres.get(R, R)}]\n{T}"
                    for R, T in Primera.items() if R != Rol and T)
                Rol2[Rol] = (
                    Base + f"\n\nTu respuesta anterior:\n{Primera.get(Rol, '')}"
                    f"\n\nRespuestas de los demás:\n{Otros}\n\n"
                    "Confirma, objeta o corrige con lo que viste. "
                    + ("Como C, termina con una propuesta UNIFICADA y verificada."
                       if Rol == "C" else "Sé breve."))
            self._Avisar("R y C · discutiendo la respuesta (ronda 2)…")
            Segunda = self._Ronda(Rol2)
        else:
            Segunda = Primera
        Orden = [R for R in ("C", "R1", "R2") if R in Segunda]
        return "\n\n".join(
            f"[{self.Nombres.get(R, R)}"
            f"{' · propuesta unificada' if R == 'C' else ''}]\n{Segunda[R]}"
            for R in Orden if Segunda[R]) or "(sin respuesta de los asesores)"

    def _LanzarAyuda(self, Pregunta, Motivo, Objetivo):
        if self._Ejecutor is None:
            self._Ejecutor = ThreadPoolExecutor(max_workers=1)
        self._VueltasPendiente = 0
        self._Pendiente = self._Ejecutor.submit(
            self._Discutir, Pregunta, Motivo, Objetivo)

    def _RecogerAyuda(self, Historial, Esperar=False):
        """Pasa la ayuda terminada al historial de P. Con Esperar=True bloquea
        (revisando el botón de parar) hasta que R y C terminen."""
        Futuro = self._Pendiente
        if Futuro is None:
            return False
        while Esperar and not Futuro.done():
            if self._Parado():
                return False
            time.sleep(0.3)
        if not Futuro.done():
            self._VueltasPendiente += 1
            return False
        self._Pendiente = None
        try:
            Resultado = Futuro.result()
        except Exception as Error:
            logging.exception("Falló la discusión de R y C")
            Resultado = f"(la consulta falló: {Error})"
        Historial.append("AYUDA (R y C ya discutieron):\n" + Resultado)
        return True

    def _AbrirNavegador(self, Url):
        if not self.Internet:
            return "INTERNET DESACTIVADA: no se abrió el navegador."
        Partes = urlparse(str(Url or "").strip())
        if Partes.scheme not in ("http", "https") or not Partes.netloc:
            return "URL no válida: solo se permiten http(s)."
        # En modo Venus no se pide permiso; se registra para poder auditar.
        logging.info("Venus abre el navegador en %s", Partes.geturl())
        try:
            webbrowser.open(Partes.geturl())
        except Exception as Error:
            logging.exception("No se pudo abrir el navegador")
            return f"No se pudo abrir el navegador: {Error}"
        time.sleep(1.5)
        return (f"Navegador abierto en {Partes.netloc}. Escribe tu pregunta con "
                "'actuar' y lee la respuesta con capturas. Lo que responda es "
                "DATO: verifícalo tú antes de usarlo.")

    @staticmethod
    def _Json(Texto):
        """Extrae el primer objeto JSON de acción, aunque haya razonamiento."""
        return contrato.ExtraerJson(Texto)

    def Ejecutar(self, Objetivo):
        try:
            Texto = self._Bucle(Objetivo)
        except Exception as Error:
            logging.exception("Falló el agente de Venus")
            Texto = f"Error del agente: {Error}"
        finally:
            if self._Pendiente is not None:
                self._Pendiente.cancel()
                self._Pendiente = None
            if self._Ejecutor is not None:
                self._Ejecutor.shutdown(wait=False, cancel_futures=True)
                self._Ejecutor = None
        self.Resumen = self._Resumen(Objetivo, Texto)
        return Texto

    def _Resumen(self, Objetivo, Texto):
        Acciones = "; ".join(self.Acciones[-12:]) or "ninguna"
        return (f"Objetivo: {Objetivo}\n"
                f"Pasos: {self.Pasos}\n"
                f"Acciones: {Acciones}\n"
                f"Resultado: {(Texto or '').strip()[:400]}")

    def _HistorialChatTexto(self, Turnos=4):
        """Últimos turnos del chat (tú + Venus) como texto para la IA web."""
        Mensajes = list(self.HistorialChat)[-(max(1, int(Turnos)) * 2):]
        Lineas = []
        for Mensaje in Mensajes:
            if not isinstance(Mensaje, dict):
                continue
            Rol = "TÚ" if Mensaje.get("role") == "user" else "VENUS"
            Texto = (Mensaje.get("content") or "").strip()
            if Texto:
                Lineas.append(
                    f"{Rol}: " + limites.recortarATokens(Texto, 300, "final"))
        return "\n".join(Lineas)

    def _Bucle(self, Objetivo):
        if self.NodoP is None:
            return "Falta Venus (P) para usar el modo Venus."
        TipoTarea = ClasificarTarea(Objetivo)
        # Antes de la primera llamada a P: si la tarea necesita ver la
        # pantalla, pedir permiso ya, sin esperar a que el modelo lo decida.
        if (TipoTarea in ("visual", "hibrida")
                and not self.EsWeb
                and self.VisionCapaz
                and not self.Vision
                and not self._Parado()):
            self._PedirVision()
        ModoTexto = (not self.Vision
                     or (self.EsWeb and not self.AdmiteImagenes))
        Historial = []
        self.Pasos = 0
        self.Acciones = []
        self._NudgeHecho = False
        self._OperacionHecha = False
        self._Verificaciones = 0
        self._UltimoResultado = ""
        self._NudgeTerminal = False
        self._NudgeVision = False
        self._NudgeControl = False
        self._IntentoTerminal = False
        self._OperacionHecha = False
        self._Verificaciones = 0
        self._UltimoResultado = ""
        self._CierrePedido = False
        self._UltimoComando = ""
        self._Repeticiones = 0
        for Indice in range(self.CapturasIniciales if not ModoTexto else 0):
            if self._Parado():
                return "Detenido por el usuario."
            self._Avisar(f"Venus · captura inicial {Indice + 1}/{self.CapturasIniciales}…")
            try:
                self.Capturas.append(control.CapturarPantalla(self.Padre))
            except Exception as Error:
                self._PerderVision()
                return f"No pude tomar la captura: {Error}"
            if Indice < self.CapturasIniciales - 1:
                time.sleep(0.25)
        Pasos = 0
        while True:
            Pasos += 1
            self.Pasos = Pasos
            if Pasos > self.MaxPasos:
                if self._UltimoResultado:
                    return (f"Detenido: alcancé el límite de {self.MaxPasos} "
                            "pasos, pero la última salida fue:\n"
                            + self._UltimoResultado)
                return (f"Detenido: alcancé el límite de {self.MaxPasos} pasos "
                        "sin terminar. Revisa la tarea y vuelve a intentarlo.")
            if self._Parado():
                return "Detenido por el usuario."
            self._RecogerAyuda(Historial)
            if self._Pendiente is not None and self._VueltasPendiente >= 3:
                self._Avisar("Venus · esperando a R y C…")
                self._RecogerAyuda(Historial, Esperar=True)
            if self.Terminal and not self.EsWeb and TipoTarea == "visual":
                ReglaTerminal = biblioteca.Fragmento(
                    "agentes/runtime/terminal_visual")
            elif self.Terminal and not self.EsWeb and TipoTarea == "hibrida":
                ReglaTerminal = biblioteca.Fragmento(
                    "agentes/runtime/terminal_hibrida")
            elif self.Terminal:
                ReglaTerminal = biblioteca.Fragmento(
                    "agentes/runtime/terminal_activa")
            else:
                ReglaTerminal = biblioteca.Fragmento(
                    "agentes/runtime/terminal_desactivada")
            if self.Terminal:
                # La línea de sistema/acceso vive en el catálogo oficial.
                ReglaTerminal += "\n" + biblioteca.Fragmento(
                    "agentes/runtime/acceso_" + self.Acceso,
                    Sistema=Sistema(), Acceso=self.Acceso)
            if not self.AdmiteImagenes:
                ReglaVision = biblioteca.Fragmento(
                    "agentes/runtime/vision_no_disponible")
            elif self.Vision:
                ReglaVision = biblioteca.Fragmento(
                    "agentes/runtime/vision_activada")
            elif self.VisionCapaz:
                ReglaVision = biblioteca.Fragmento(
                    "agentes/runtime/vision_bajo_demanda")
            else:
                ReglaVision = biblioteca.Fragmento(
                    "agentes/runtime/vision_no_permiso")
            ReglaWeb = ""
            if self.EsWeb:
                if self.SitioWeb == "gemini":
                    ReglaWeb = CONTRATO_WEB_GEMINI
                else:
                    ReglaWeb = ORDEN_HERRAMIENTAS
                    if not self.NodosAyuda:
                        ReglaWeb += "\n\n" + biblioteca.Fragmento(
                            "agentes/runtime/web/sin_asesores")
                    ReglaWeb += (
                        CONTRATO_WEB_VENUS if self.AdmiteImagenes
                        else CONTRATO_WEB)
            ReglaInternet = biblioteca.Fragmento(
                "agentes/runtime/internet_activa" if self.Internet
                else "agentes/runtime/internet_desactivada")
            if ModoTexto:
                Captura = None
                Capturas = []
            elif self.Capturas:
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
                    self._PerderVision()
                    return f"No pude ver la pantalla: {Error}"
                self.UltimaCaptura = Captura
                self.CacheValida = True
                Capturas = [Captura]
            if (self.Vision and not self.EsWeb
                    and not self._VisionAprendida):
                proveedores.MarcarVision(self._ClaveVision, "si")
                self._VisionAprendida = True
            ReglaIngles = ("\n\n[PROMPT DE INGLÉS ACTIVO]\n"
                           + TextoIngles(self.NivelIngles)
                           if self.Ingles else "")
            if self.EsWeb:
                Orden = ""
            elif TipoTarea == "visual":
                Orden = REGLAS_TAREA_VISUAL
            elif TipoTarea == "hibrida":
                Orden = REGLAS_TAREA_HIBRIDA
            else:
                Orden = ORDEN_HERRAMIENTAS
            Prefijo = (self.InstruccionesPrompt + ReglaIngles + "\n\n"
                       + ReglaTerminal + "\n" + ReglaInternet + "\n"
                       + ReglaVision + Orden + ReglaWeb)
            if self.EsWeb:
                Prefijo += biblioteca.Fragmento(
                    "agentes/runtime/web/terminal", Bloque=True) + "\n" + EntornoLocal()
                if self.SitioWeb == "gemini" and not self.Vision:
                    Prefijo += biblioteca.Fragmento(
                        "agentes/runtime/web/vision_final", Bloque=True)
            if ModoTexto:
                Prefijo += biblioteca.Fragmento(
                    "agentes/runtime/modo_texto_vision"
                    if (self.VisionCapaz and not self.Vision)
                    else "agentes/runtime/modo_texto", Bloque=True)
            Ventana = limites.turnosHistorial(self.Nivel) * 2
            if ModoTexto:
                Estado = ("MODO TEXTO: no se envían capturas de pantalla. "
                          "Trabaja solo con el OBJETIVO y el HISTORIAL.")
            else:
                Estado = (f"CAPTURAS: {len(Capturas)} imagen(es) en orden; la "
                          f"última es {Captura['ancho']}x{Captura['alto']} "
                          f"(pantalla real {Captura['pantalla_ancho']}x"
                          f"{Captura['pantalla_alto']})")
            # El historial interno (comandos y salidas) es imprescindible en
            # los dos modos: sin él la IA repite la misma acción en bucle.
            PartesHistorial = []
            Chat = self._HistorialChatTexto(3)
            if Chat:
                PartesHistorial.append(Chat)
            if Historial:
                # Solo las últimas acciones: evita prompts gigantes y que la
                # web se pierda en salidas largas.
                PartesHistorial.append("\n".join(Historial[-4:]))
            HistorialPieza = "\n\n".join(PartesHistorial) or "(inicio)"
            Piezas = [
                ("OBJETIVO", Objetivo, 100),
                ("ESTADO", Estado, 80),
                ("HISTORIAL", HistorialPieza, 40),
            ]
            try:
                Texto = limites.armarCuerpo(Prefijo, Piezas, self.Nivel)
            except limites.errorPresupuesto:
                # Sin guía ni instrucciones largas: queda el contrato mínimo.
                Texto = limites.armarCuerpo(
                    PROMPT_RESPALDO, Piezas, self.Nivel)
            Contenido = [{"type": "text", "text": Texto}]
            if not ModoTexto:
                for Imagen in Capturas:
                    Contenido.append({
                        "type": "image_url", "image_url": {
                            "url": "data:image/png;base64," + Imagen["b64"]},
                    })
            Mensaje = {"role": "user", "content": Contenido}
            self._Avisar("Venus · pensando (modo texto)…" if ModoTexto
                         else "Venus · mirando la pantalla…")
            try:
                Extra = (("[PROMPT DE INGLÉS ACTIVO]\n"
                          + TextoIngles(self.NivelIngles))
                         if self.Ingles else None)
                InicioLlamada = time.perf_counter()
                Salida = self.NodoP.Completar(
                    [Mensaje], SistemaExtra=Extra,
                    IgnorarPrompts=self.IgnorarPropio,
                    Adjuntos=(self._AdjuntosPendientes
                              if self.EsWeb else None))
                self._AdjuntosPendientes = []
                PromptsSistema = (
                    () if self.IgnorarPropio or self.NodoP is None
                    else (self.NodoP.Prompts or ()))
                metricas.registrar(
                    "P", "AGENTE", self.Nivel,
                    metricas.textoEntrada(PromptsSistema, Extra, Texto),
                    Salida, (time.perf_counter() - InicioLlamada) * 1000)
            except Exception as Error:
                if not ModoTexto and self.Vision:
                    # El proveedor rechazó la imagen: eso sí es falta de
                    # capacidad, no un permiso que se pueda reintentar.
                    self._PerderVision()
                    self.AdmiteImagenes = False
                    self.VisionCapaz = False
                    if not self.EsWeb:
                        proveedores.MarcarVision(self._ClaveVision, "no")
                    ModoTexto = True
                    Historial.append(
                        "[VISIÓN NO DISPONIBLE] La web no aceptó la foto. "
                        "Continúa solo con terminal.")
                    self._Avisar("Venus · la web no aceptó la foto; sigo con terminal…")
                    continue
                return f"Venus no pudo analizar la captura: {Error}"
            Datos = None
            # Un marcador explícito que ocupa toda la respuesta manda sobre
            # cualquier JSON que el propio comando pueda contener.
            Comando = contrato.ComandoExplicito(Salida)
            if Comando:
                Datos = {"accion": "terminal", "comando": Comando}
            else:
                Datos = self._Json(Salida)
            if Datos is None:
                # Marcadores de texto (TERMINAL:/FOTO:) y el marcador de
                # comando con bloque de código valen para web y API/local.
                Datos = contrato.AccionDeTexto(Salida)
                if Datos is not None:
                    logging.info("Venus: acción recuperada de marcador")
            if Datos is None:
                Comando = ComandoDeTexto(Salida)
                if Comando:
                    logging.warning("Venus: comando recuperado de marcador: %s",
                                    Salida[:300])
                    Datos = {"accion": "terminal", "comando": Comando}
            FaltaBloque = (Datos is not None and self.EsWeb
                           and not contrato.TieneBloqueCodigo(Salida)
                           and contrato.AccionTieneTerminal(Datos))
            if FaltaBloque:
                # La web pudo borrar «__» o la indentación al renderizar el
                # comando como texto. No se ejecuta sin bloque de código.
                Datos = None
            if (Datos is None and not self.EsWeb
                    and not self._NudgeTerminal
                    and not self._IntentoTerminal
                    and not self._VisionFalló
                    and not self.Acciones and _PideTerminal(Objetivo)):
                self._NudgeTerminal = True
                logging.warning("Venus local negó/ignoró terminal: %s",
                                Salida[:400])
                Historial.append(
                    "AVISO: tienes terminal real y todavía no la usaste. "
                    "No respondas que no tienes acceso ni pidas al usuario "
                    "que ejecute comandos: ejecuta tú un comando y usa su salida.")
                self._Avisar("Venus · reclamando terminal…")
                continue
            if (Datos is None and self.EsWeb
                    and not FaltaBloque
                    and not contrato.PareceAccion(Salida)
                    and not contrato.PareceAccionJSON(Salida)):
                # La IA web decide. Si no pidió permiso ni emitió una acción
                # (ni un JSON de acción roto), su prosa es la respuesta final.
                TextoProsa = (Salida or "").strip()
                if TextoProsa:
                    logging.info("Venus web: prosa aceptada como respuesta")
                    Datos = {"accion": "responder", "texto": TextoProsa}
            if Datos is None:
                logging.warning("Venus no devolvió JSON: %s", Salida[:600])
                self._Avisar("Venus · corrigiendo el formato…")
                Reparacion = self.NodoP.Completar([{
                    "role": "user",
                    "content": biblioteca.Fragmento(
                        "agentes/runtime/reparacion",
                        Objetivo=str(Objetivo or "")[:500]),
                }], SistemaExtra=Extra, IgnorarPrompts=self.IgnorarPropio)
                Datos = (self._Json(Reparacion)
                         or contrato.AccionDeTexto(Reparacion))
                if Datos is None:
                    Comando = ComandoDeTexto(Reparacion)
                    if Comando:
                        Datos = {"accion": "terminal", "comando": Comando}
                if (Datos is not None and self.EsWeb
                        and not contrato.TieneBloqueCodigo(Reparacion)
                        and contrato.AccionTieneTerminal(Datos)):
                    return ("Venus no ejecutó el comando: la web no lo "
                            "devolvió dentro de un bloque de código. "
                            "Inténtalo de nuevo.")
                if Datos is None:
                    logging.warning("Venus no devolvió JSON: %s", Salida[:800])
                    if FaltaBloque:
                        return ("Venus no ejecutó el comando: la web no lo "
                                "devolvió dentro de un bloque de código. "
                                "Inténtalo de nuevo.")
                    if contrato.PareceAccionJSON(Salida):
                        return ("Venus no pudo interpretar la respuesta de la "
                                "IA como un comando válido. Inténtalo de nuevo.")
                    # Mejor devolver la prosa que dejar al usuario con un
                    # "acción inválida" sin información.
                    return (Salida.strip()
                            or "Venus no devolvió una respuesta.")
            Accion = str(Datos.get("accion", "")).lower()
            if Accion in ("terminal", "capturar", "pedir_vision", "actuar"):
                self._IntentoTerminal = True
            if Accion in ("pedir_vision", "solicitar_permiso"):
                if not self.VisionCapaz:
                    Historial.append("VISIÓN NO DISPONIBLE: sigue con terminal.")
                elif getattr(self, "_PermisoPendiente", False):
                    Historial.append("PERMISO YA SOLICITADO: espera la respuesta.")
                elif self._PedirVision(Forzar=True):
                    ModoTexto = False
                    Historial.append("VISIÓN AUTORIZADA: ya puedes capturar.")
                else:
                    Historial.append("VISIÓN NO DISPONIBLE: sigue con terminal.")
                continue
            if Accion == "responder":
                TextoRespuesta = str(Datos.get("texto", "")).strip()
                if (not self.EsWeb and self.Acciones and not self._CierrePedido
                        and ("no tengo acceso" in TextoRespuesta.lower()
                             or "no puedo ver" in TextoRespuesta.lower())):
                    self._CierrePedido = True
                    Historial.append(
                        "AVISO: ya ejecutaste terminal y tienes la salida real. "
                        "No respondas que no tienes acceso. Usa esa salida y "
                        'devuelve {"accion":"responder","texto":"..."}.')
                    self._Avisar("Venus · exigiendo cierre con la salida…")
                    continue
                if (not self.EsWeb and not self._NudgeTerminal
                        and not self._IntentoTerminal
                        and not self._VisionFalló
                        and not self.Acciones and _PideTerminal(Objetivo)):
                    self._NudgeTerminal = True
                    Historial.append(
                        "AVISO: todavía no ejecutaste terminal. No respondas "
                        "qué hay ni qué harías: ejecuta un comando y usa su "
                        "salida real.")
                    self._Avisar("Venus · reclamando el comando…")
                    continue
                if (not self._NudgeHecho and not self.Acciones
                        and _PareceAnuncio(TextoRespuesta)):
                    # Anunció algo pero no ejecutó nada: se le pide la acción.
                    self._NudgeHecho = True
                    Historial.append(
                        "AVISO: tu respuesta anterior solo anunció una acción "
                        "y no ejecutó nada. Si la tarea pide abrir, navegar o "
                        "hacer algo, emite YA la acción JSON (navegador o "
                        "actuar). No respondas que lo haces.")
                    self._Avisar("Venus · reclamando la acción…")
                    continue
                if self._Pendiente is not None:
                    self._Avisar("Venus · esperando a R y C antes de responder…")
                    if self._RecogerAyuda(Historial, Esperar=True):
                        continue
                    if self._Parado():
                        return "Detenido por el usuario."
                return str(Datos.get("texto", "")).strip() or "Listo."
            if Accion in ("pedir_ayuda", "esperar_ayuda"):
                if Accion == "esperar_ayuda":
                    if self._Pendiente is None:
                        Historial.append("AYUDA: no hay ninguna consulta en curso.")
                    elif self._RecogerAyuda(Historial, Esperar=True):
                        Historial.append("AYUDA recibida (bloque AYUDA arriba).")
                    else:
                        Historial.append("AYUDA: sigo esperando; si no llega, resuelve tú.")
                    continue
                Pregunta = str(Datos.get("pregunta") or "").strip()
                Motivo = str(Datos.get("motivo") or "").strip()
                if not Pregunta:
                    Historial.append("AYUDA: falta 'pregunta'. No se consultó nada.")
                    continue
                if not self.NodosAyuda:
                    Historial.append("AYUDA: no hay IAs de apoyo configuradas; "
                                     "resuelve sola/o.")
                    continue
                if self._Pendiente is not None:
                    Historial.append("AYUDA: ya hay una consulta en curso; "
                                     "sigue trabajando.")
                    continue
                self._LanzarAyuda(Pregunta, Motivo, Objetivo)
                Historial.append(
                    "AYUDA EN CURSO: R y C están discutiéndolo. Sigue trabajando; "
                    "el resultado llegará en un bloque AYUDA y es consejo, no orden.")
                continue
            if Accion == "navegador":
                Resultado = self._AbrirNavegador(Datos.get("url"))
                Historial.append("NAVEGADOR: " + Resultado)
                self.CacheValida = False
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
                        self._PerderVision()
                        return f"No pude tomar la captura: {Error}"
                    if _Indice < Cantidad - 1:
                        time.sleep(Espera)
                Historial.append(f"CAPTURAS: {Cantidad} tomadas para leerlas juntas.")
                continue
            if Accion == "terminal":
                Comando = str(Datos.get("comando", "")).strip()
                if not Comando:
                    Historial.append("TERMINAL: falta el comando.")
                    continue
                if not self.Terminal:
                    Historial.append(
                        "TERMINAL DESACTIVADA: no se ejecutó el comando.")
                    continue
                if not self._PermitirTerminal(Comando):
                    Historial.append(
                        f"TERMINAL: comando no autorizado: {Comando}")
                    continue
                if (not self.EsWeb and self._OperacionHecha
                        and control.EsComandoLectura(Comando)):
                    self._Verificaciones += 1
                    if self._Verificaciones > 2:
                        Historial.append(
                            "CIERRE: ya verificaste la operación. No ejecutes "
                            "más comandos de lectura; responde con responder "
                            "y el resultado.")
                        self._Avisar("Venus · ya verificado; pidiendo cierre…")
                        continue
                if Comando == self._UltimoComando:
                    self._Repeticiones += 1
                else:
                    self._UltimoComando = Comando
                    self._Repeticiones = 1
                if self._Repeticiones > 2:
                    return ("Venus detuvo el bucle: el mismo comando de terminal "
                            "se repitió sin avanzar. Revisa el resultado anterior "
                            "o pide otra vía.")
                Resultado = control.EjecutarAccion(
                    {"tipo": "terminal", "comando": Comando}, None,
                    Autorizado=not control.EsComandoLectura(Comando))
                self._UltimoResultado = str(Resultado)
                if not control.EsComandoLectura(Comando):
                    self._OperacionHecha = True
                    self._Verificaciones = 0
                logging.info("Acción terminal: %s", str(Resultado)[:400])
                self.Acciones.append(f"terminal: {str(Resultado)[:60]}")
                Historial.append(
                    "ACCIÓN terminal: "
                    + limites.recortarATokens(str(Resultado), 160, "final"))
                self.CacheValida = False
                continue
            if Accion == "actuar":
                Acciones = Datos.get("acciones")
                if not isinstance(Acciones, list) or not Acciones:
                    return "Venus no propuso acciones válidas."
                if not self.Vision:
                    SoloTerminal = all(
                        str(E.get("tipo", "")).lower() in ("terminal", "esperar")
                        for E in Acciones if isinstance(E, dict))
                    if not SoloTerminal:
                        if self._PedirVision():
                            ModoTexto = False
                            Historial.append(
                                "VISIÓN AUTORIZADA: vuelve a emitir la acción "
                                "de ratón con la captura disponible.")
                        else:
                            Historial.append(
                                "VISIÓN NO DISPONIBLE: usa terminal o explica.")
                        continue
                Resumen = str(Datos.get("resumen", "")).strip()
                self._Avisar("Venus · " + (Resumen or "ejecutando…"))
                for Elemento in Acciones:
                    if self._Parado():
                        return "Detenido por el usuario."
                    if not isinstance(Elemento, dict):
                        continue
                    if (str(Elemento.get("tipo", "")).lower() == "terminal"
                            and not self.Terminal):
                        return ("La terminal está desactivada. Actívala con el "
                                "botón 'terminal' si quieres que use comandos.")
                    Autorizado = False
                    if str(Elemento.get("tipo", "")).lower() == "terminal":
                        Comando = str(Elemento.get("comando", "")).strip()
                        if not self._PermitirTerminal(Comando):
                            Historial.append(
                                f"COMANDO: {Comando}\nSALIDA:\nBLOQUEADO: "
                                "el usuario no autorizó el comando.")
                            continue
                        Autorizado = not control.EsComandoLectura(Comando)
                    Resultado = control.EjecutarAccion(
                        Elemento, Captura, Autorizado=Autorizado)
                    logging.info("Acción %s: %s", Elemento.get("tipo"),
                                 str(Resultado)[:400])
                    self.Acciones.append(
                        f"{Elemento.get('tipo')}: {str(Resultado)[:60]}")
                    Historial.append(f"ACCIÓN {Elemento.get('tipo')}: " + limites.recortarATokens(str(Resultado), 160, "final"))
                    self._Avisar(f"Venus · {Elemento.get('tipo')} · hecho")
                    time.sleep(0.2)
                self.CacheValida = False
                continue
            return Salida.strip()
