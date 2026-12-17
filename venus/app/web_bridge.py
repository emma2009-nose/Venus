"""Puente de la web: abre el navegador, pega el mensaje y devuelve la respuesta.

Se ejecuta como un proceso suelto desde la terminal (igual que un script normal):

    python web_bridge.py --url https://gemini.google.com/app --perfil ~/.venus/ias/4/navegador
    (el mensaje se pasa por stdin)

    python web_bridge.py --url ... --perfil ... --solo-abrir   # abre y espera

Salida: una línea JSON  {"texto": "..."}  o  {"error": "..."}.
"""
import argparse
import json
import logging
import re
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parent

#: DeepSeek mete el razonamiento dentro de .ds-markdown. Al leer la respuesta
#: hay que quitar ese bloque o el agente recibe el "Thought" en vez del JSON.
#: El selector de respuesta de DeepSeek ya apunta a la respuesta final
#: (.ds-assistant-message-main-content); esto sigue siendo una red de
#: seguridad para las variantes que anidan el razonamiento en el mismo nodo.
EXCLUIR_TEXTO = (".ds-think-content, [class*=\"think-content\"], "
                 "[class*=\"reasoning-content\"]")
sys.path.insert(0, str(RAIZ))

from ia.codigo.web.motor_web import (
    CargarAdaptador, SelectorDetener, SitioDeUrl, LeerCookiesFirefox,
    _DominiosDe, SubirAdjuntos, ErrorWeb)
from ia.codigo.web import navegadores, navegador_real
from ia.codigo import vision
from ia.codigo.web import captura
from ia.codigo.web import chats as ChatsWeb


def ElegirNavegador(Pedido=""):
    """Navegador que se va a conducir, o None para el Chromium de Venus.

    Sin nombre (o con «auto») se usa **el navegador real del usuario**: sus
    cookies y su sesión, sin login. «propio»/«venus» fuerza el Chromium de
    Venus; cualquier otro nombre busca ese navegador concreto.
    """
    Pedido = (Pedido or "").strip().lower()
    if Pedido in ("propio", "venus"):
        return None
    if Pedido in ("", "auto"):
        return navegadores.ElegirAuto()
    return navegadores.Buscar(Pedido)


def _ChatLleno(Pagina, A):
    """True si el sitio avisa de que la conversación no admite más turnos."""
    Selectores = A.get("contexto_lleno") or []
    if isinstance(Selectores, str):
        Selectores = [Selectores]
    for Selector in Selectores:
        if not isinstance(Selector, str) or not Selector.strip():
            continue
        try:
            if Pagina.locator(Selector).first.is_visible():
                return True
        except Exception:
            continue
    return False


def _MensajeSalio(Pagina, A, Antes, Espera=4.0):
    """True si el mensaje salió de verdad (Enter no siempre envía).

    Se considera enviado si ya apareció una respuesta nueva o si el
    compositor quedó vacío. Si sigue con el texto, es que el sitio lo
    rechazó (chat lleno, botón deshabilitado, aviso encima).
    """
    Fin = time.monotonic() + Espera
    while time.monotonic() < Fin:
        try:
            if Pagina.locator(A["respuesta"]).count() > Antes:
                return True
            Nodo = Pagina.locator(A["entrada"]).first
            try:
                Texto = Nodo.input_value() or ""
            except Exception:
                Texto = Nodo.inner_text() or ""
            if not Texto.strip():
                return True
        except Exception:
            pass
        Pagina.wait_for_timeout(200)
    return False


def EntradaVisible(Pagina, Selector):
    """Primer elemento visible de un selector (evita duplicados ocultos)."""
    try:
        Nodos = Pagina.locator(Selector)
        for Indice in range(Nodos.count()):
            Nodo = Nodos.nth(Indice)
            try:
                if Nodo.is_visible():
                    return Nodo
            except Exception:
                continue
    except Exception:
        pass
    return Pagina.locator(Selector).first


_JS_TEXTO = r"""
(el, sel) => {
    const copia = el.cloneNode(true);
    copia.querySelectorAll(sel).forEach(n => n.remove());

    const envolver = (nodo, marca) => {
        const frag = document.createDocumentFragment();
        frag.appendChild(document.createTextNode(marca));
        while (nodo.firstChild) frag.appendChild(nodo.firstChild);
        frag.appendChild(document.createTextNode(marca));
        nodo.replaceWith(frag);
    };

    // Un <p> dentro de un <li> no debe separar con línea en blanco.
    copia.querySelectorAll('li p').forEach(p => {
        const span = document.createElement('span');
        while (p.firstChild) span.appendChild(p.firstChild);
        p.replaceWith(span);
    });

    // Los marcadores de lista no forman parte de innerText: se añaden.
    copia.querySelectorAll('ol, ul').forEach(lista => {
        let numero = 1;
        for (const hijo of Array.from(lista.children)) {
            if (hijo.tagName !== 'LI') continue;
            const marca = lista.tagName === 'OL' ? (numero++) + '. ' : '• ';
            hijo.insertBefore(document.createTextNode(marca), hijo.firstChild);
        }
    });

    copia.querySelectorAll('strong, b').forEach(n => {
        if (!n.closest('pre')) envolver(n, '**');
    });
    copia.querySelectorAll('h1, h2, h3, h4, h5, h6').forEach(h => {
        const nivel = Number(h.tagName[1]);
        h.insertBefore(document.createTextNode('#'.repeat(nivel) + ' '),
                       h.firstChild);
    });
    copia.querySelectorAll('code').forEach(c => {
        if (!c.closest('pre')) envolver(c, '`');
    });
    copia.querySelectorAll('pre').forEach(pre => {
        // El bloque tiene que seguir siendo un <pre>: si las vallas se
        // meten como texto normal, innerText colapsa sus saltos de línea y
        // el comando queda como «``` ls -la ```» en vez de un bloque válido.
        const bloque = document.createElement('pre');
        bloque.textContent = '```\n' +
            (pre.innerText || pre.textContent || '') + '\n```';
        pre.replaceWith(bloque);
    });

    const caja = document.createElement('div');
    caja.style.position = 'fixed';
    caja.style.left = '-10000px';
    caja.style.top = '0';
    caja.style.opacity = '0';
    caja.style.pointerEvents = 'none';
    caja.appendChild(copia);
    document.body.appendChild(caja);
    let texto = '';
    try { texto = copia.innerText || copia.textContent || ''; }
    finally { caja.remove(); }
    return texto;
}
"""


def TextoDe(Nodo, Excluir=""):
    """Texto de un nodo, con saltos, negritas y listas, sin el razonamiento."""
    try:
        if Excluir:
            Texto = Nodo.evaluate(_JS_TEXTO, Excluir)
            return (Texto or "").strip()
        return (Nodo.inner_text() or "").strip()
    except Exception:
        try:
            return (Nodo.inner_text() or "").strip()
        except Exception:
            return ""


def main():
    Ap = argparse.ArgumentParser()
    Ap.add_argument("--url", required=True)
    Ap.add_argument("--perfil", required=True)
    Ap.add_argument("--sitio", default="")
    Ap.add_argument("--solo-abrir", action="store_true")
    Ap.add_argument("--timeout", type=int, default=180)
    Ap.add_argument("--imagen", action="append", default=[])
    Ap.add_argument("--archivo", action="append", default=[])
    Ap.add_argument("--headless", action="store_true")
    Ap.add_argument("--login-espera", type=int, default=120)
    Ap.add_argument("--navegador", default="",
                    help="sin valor = navegador real del usuario (cookies) | "
                         "propio | auto | opera-gx | chrome | ...")
    Ap.add_argument("--refrescar-perfil", action="store_true")
    Ap.add_argument("--seco", action="store_true",
                    help="no enviar: preparar, capturar y auditar (dry-run)")
    Ap.add_argument("--captcha-espera", type=int, default=-1,
                    help="segundos de espera de verificación humana "
                         "(-1 = vision.json)")
    Ap.add_argument("--chat-nombre", default="")
    Ap.add_argument("--chat-url", default="")
    Ap.add_argument("--chat-nuevo", action="store_true")
    Args = Ap.parse_args()

    Sitio = (Args.sitio or SitioDeUrl(Args.url)).strip()
    A = CargarAdaptador(Sitio)
    if not A:
        print(json.dumps({"error": f"Sin adaptador para {Args.url!r} (sitio={Sitio!r})."}, ensure_ascii=False))
        return 0
    if not A.get("entrada") or not A.get("respuesta"):
        print(json.dumps({"error": f"El adaptador «{Sitio}» está incompleto."}, ensure_ascii=False))
        return 0

    Mensaje = ""
    if not Args.solo_abrir:
        Mensaje = sys.stdin.read()

    NombreChat = (Args.chat_nombre or "").strip()
    UrlChat = (Args.chat_url or "").strip()
    if Args.chat_nuevo:
        UrlChat = ""
    if NombreChat and not UrlChat:
        try:
            Registro = ChatsWeb.Obtener(NombreChat, Sitio)
            UrlChat = str((Registro or {}).get("url") or "")
        except Exception:
            UrlChat = ""
    EsChatNuevo = bool(NombreChat) and not UrlChat
    UrlDestino = UrlChat or Args.url

    Permitido, Motivo = vision.Permitido(Args.url)
    if not Permitido:
        vision.Auditar(Args.url, "bloqueado", Motivo, "politica")
        print(json.dumps({"error": f"Política de visión: {Motivo}",
                          "tipo": "politica"}, ensure_ascii=False))
        return 0

    Navegador = ElegirNavegador(Args.navegador)
    if Navegador is None and Args.navegador not in ("", "auto", "propio",
                                                    "venus"):
        Disponibles = ", ".join(
            N["nombre"] for N in navegadores.Detectar()) or "ninguno"
        print(json.dumps({
            "error": f"No encuentro el navegador «{Args.navegador}». "
                     f"Detectados: {Disponibles}.",
            "tipo": "navegador"}, ensure_ascii=False))
        return 0
    if Navegador is not None and not Navegador.get("soportado"):
        print(json.dumps({
            "error": f"«{Navegador['titulo']}» no se puede conducir por CDP "
                     "(solo la familia Chromium).",
            "tipo": "navegador"}, ensure_ascii=False))
        return 0

    ConservarPagina = False
    EsperaReto = None if Args.captcha_espera < 0 else Args.captcha_espera
    Directorio = Path(Args.perfil).expanduser()
    Directorio.mkdir(parents=True, exist_ok=True)

    from playwright.sync_api import sync_playwright

    with sync_playwright() as Pw:
        try:
            if Navegador is not None:
                Contexto = navegador_real.Abrir(
                    Pw, Navegador, Args.refrescar_perfil)
                Pagina = navegador_real.PaginaParaChat(Contexto, UrlDestino)
                if Pagina is None:
                    Pagina = Contexto.new_page()
            else:
                Contexto = Pw.chromium.launch_persistent_context(
                    str(Directorio), headless=Args.headless,
                    args=["--no-first-run", "--no-default-browser-check",
                          "--disable-dev-shm-usage"])
                # Reutiliza la sesión que el usuario ya tiene en Firefox (si la hay).
                try:
                    Cookies = LeerCookiesFirefox(_DominiosDe(Args.url))
                    # Solo si el perfil del navegador aun no tiene sesion de ese sitio.
                    if Cookies and not Contexto.cookies(Args.url):
                        Contexto.add_cookies(Cookies)
                except Exception:
                    pass
                Pagina = Contexto.pages[0] if Contexto.pages else Contexto.new_page()
        except navegador_real.NavegadorRealError as E:
            print(json.dumps({"error": str(E), "tipo": "navegador"},
                             ensure_ascii=False))
            return 0
        try:
            Pagina.goto(UrlDestino, wait_until="domcontentloaded")
            try:
                # El navegador real restaura muchas pestañas: la del chat se
                # trae al frente para que el usuario vea dónde trabaja Venus.
                Pagina.bring_to_front()
            except Exception:
                pass
            try:
                vision.Comprobar()
            except vision.Detenido as E:
                ConservarPagina = True
                vision.Auditar(Sitio, "cancelado", str(E))
                print(json.dumps({"error": str(E), "tipo": "cancelado"},
                                 ensure_ascii=False))
                return 0
            vision.Auditar(Sitio, "abrir", Args.url)
            if Args.solo_abrir:
                # Deja el navegador abierto hasta que el usuario lo cierre.
                while True:
                    if Pagina.is_closed():
                        break
                    time.sleep(1)
                return 0

            try:
                vision.EsperarDesafio(Pagina, Sitio, EsperaReto)
            except vision.Detenido as E:
                ConservarPagina = True
                vision.Auditar(Sitio, "cancelado", str(E))
                print(json.dumps({"error": str(E), "tipo": "cancelado"},
                                 ensure_ascii=False))
                return 0
            except vision.DesafioPendiente as E:
                ConservarPagina = True
                print(json.dumps({"error": str(E), "tipo": "captcha"},
                                 ensure_ascii=False))
                return 0

            # La sesión SIEMPRE sale de las cookies del navegador: primero se
            # busca el cuadro de entrada y solo si no aparece se diagnostica el
            # login. Así un botón de «Iniciar sesión» visible no bloquea nunca
            # una sesión válida (DeepSeek y ChatGPT se comportan igual).
            Encontrado = False
            FinEspera = time.monotonic() + max(5, Args.login_espera)
            while time.monotonic() < FinEspera:
                try:
                    Pagina.locator(A["entrada"]).first.wait_for(
                        state="visible", timeout=2000)
                    Encontrado = True
                    break
                except Exception:
                    if Pagina.is_closed():
                        break
            if not Encontrado:
                SinSesion = (A.get("sin_sesion") or "").strip()
                if SinSesion:
                    try:
                        if Pagina.locator(SinSesion).first.is_visible():
                            print(json.dumps({
                                "error": f"El perfil del navegador no tiene "
                                         f"sesión de «{Sitio}»: no hay cookies "
                                         "del sitio. Abre «Abrir navegador» "
                                         "una vez para que Venus copie las "
                                         "cookies de tu navegador.",
                                "tipo": "sesion"}, ensure_ascii=False))
                            return 0
                    except Exception:
                        pass
                print(json.dumps({
                    "error": f"No aparece el selector de entrada «{A['entrada']}». "
                             "Revisa el adaptador o abre «Abrir navegador» para "
                             "refrescar el perfil."}, ensure_ascii=False))
                return 0

            # El historial del chat puede pintarse tarde: se espera un poco.
            # Conversación llena: ChatGPT (y otros) dejan de aceptar turnos y
            # el Enter no hace nada. Se comprueba aquí, con la página ya
            # pintada, y se rota a un chat nuevo antes de pegar.
            Excluir = (A.get("excluir_texto") or EXCLUIR_TEXTO)
            Pagina.wait_for_timeout(1200)
            if _ChatLleno(Pagina, A):
                logging.info("El chat está lleno; se abre uno nuevo")
                vision.Auditar(Sitio, "rotar", "contexto lleno")
                Pagina.goto(Args.url, wait_until="domcontentloaded")
                Pagina.locator(A["entrada"]).first.wait_for(
                    state="visible", timeout=20000)
                Pagina.wait_for_timeout(600)
            try:
                NodosAntes = Pagina.locator(A["respuesta"])
                Antes = NodosAntes.count()
                AntesTexto = (TextoDe(NodosAntes.last, Excluir)
                              if Antes else "")
            except Exception:
                Antes, AntesTexto = 0, ""
            ArchivosAdjuntos = list(Args.imagen) + list(Args.archivo)
            if ArchivosAdjuntos:
                if (not (A.get("subir") or "").strip()
                        and not (A.get("pasos_subir") or [])):
                    print(json.dumps({
                        "error": f"El sitio «{Sitio}» no admite archivos."},
                        ensure_ascii=False))
                    return 0
                try:
                    SubirAdjuntos(Pagina, A, ArchivosAdjuntos)
                except ErrorWeb as E:
                    print(json.dumps({"error": str(E), "tipo": E.Tipo},
                                     ensure_ascii=False))
                    return 0
                except Exception as E:
                    print(json.dumps({
                        "error": f"No se pudo adjuntar el archivo: {E}"},
                        ensure_ascii=False))
                    return 0
            def _EnviarEn(PaginaActual):
                vision.Comprobar()
                Entrada = EntradaVisible(PaginaActual, A["entrada"])
                Entrada.click()
                Entrada.fill(Mensaje)
                try:
                    Visto = (Entrada.input_value() or "")
                except Exception:
                    try:
                        Visto = Entrada.inner_text() or ""
                    except Exception:
                        Visto = ""
                if not Visto.strip():
                    PaginaActual.keyboard.insert_text(Mensaje)
                vision.Auditar(Sitio, "pegar", Mensaje[:120])
                if Args.seco or vision.Seco():
                    Ruta = vision.CapturarParaRevision(PaginaActual, Sitio)
                    vision.Auditar(Sitio, "seco", Mensaje[:120], "no enviado")
                    print(json.dumps({"texto": "", "seco": True,
                                      "captura": Ruta, "accion": "enviar"},
                                     ensure_ascii=False))
                    return False
                if A.get("enviar"):
                    try:
                        Boton = EntradaVisible(PaginaActual, A["enviar"])
                        Boton.wait_for(state="visible", timeout=10000)
                        Boton.click()
                    except Exception as E:
                        if "closed" in str(E).lower():
                            raise
                        Entrada.press("Enter")
                else:
                    Entrada.press("Enter")
                return True

            try:
                Enviado = _EnviarEn(Pagina)
            except vision.Detenido as E:
                ConservarPagina = True
                vision.Auditar(Sitio, "cancelado", str(E))
                print(json.dumps({"error": str(E), "tipo": "cancelado"},
                                 ensure_ascii=False))
                return 0
            except Exception as E:
                if "closed" not in str(E).lower():
                    raise
                logging.warning("La pestaña web se cerró; se reabre una vez")
                try:
                    Pagina = Contexto.new_page()
                    Pagina.goto(UrlDestino, wait_until="domcontentloaded")
                    Pagina.locator(A["entrada"]).first.wait_for(
                        state="visible", timeout=20000)
                    Enviado = _EnviarEn(Pagina)
                except Exception as E2:
                    print(json.dumps({
                        "error": f"La pestaña web se cerró y no se pudo reabrir: {E2}"},
                        ensure_ascii=False))
                    return 0
            if Enviado is False:
                return 0

            # Pulsar Enter no garantiza que el mensaje salga (chat lleno,
            # botón deshabilitado, aviso encima). Si el compositor sigue con
            # el texto y no hay respuesta nueva, se rota a un chat nuevo.
            if not _MensajeSalio(Pagina, A, Antes):
                logging.warning(
                    "La web no aceptó el mensaje (chat lleno o bloqueado); "
                    "se abre un chat nuevo y se reintenta")
                vision.Auditar(Sitio, "rotar", "mensaje no enviado")
                try:
                    Pagina.goto(Args.url, wait_until="domcontentloaded")
                    Pagina.locator(A["entrada"]).first.wait_for(
                        state="visible", timeout=20000)
                    Antes, AntesTexto = 0, ""
                    Enviado = _EnviarEn(Pagina)
                except Exception as E:
                    print(json.dumps({
                        "error": f"No se pudo reintentar en un chat nuevo: {E}"},
                        ensure_ascii=False))
                    return 0
                if Enviado is False:
                    return 0

            vision.Auditar(Sitio, "enviar", Mensaje[:120], "ok")
            UrlFinal = Pagina.url
            if EsChatNuevo:
                Patron = str((A.get("chats") or {}).get("url_re") or "")
                FinUrl = time.monotonic() + 20
                while time.monotonic() < FinUrl:
                    UrlFinal = Pagina.url
                    if Patron and re.search(Patron, UrlFinal):
                        break
                    Pagina.wait_for_timeout(250)
                if NombreChat and UrlFinal and (
                        not Patron or re.search(Patron, UrlFinal)):
                    try:
                        if not ChatsWeb.ActualizarUrl(NombreChat, UrlFinal, Sitio):
                            ChatsWeb.Crear(NombreChat, Sitio, UrlFinal)
                    except Exception:
                        logging.exception("No se pudo guardar la URL del chat")
            elif NombreChat:
                try:
                    ChatsWeb.MarcarUso(NombreChat, Sitio)
                except Exception:
                    logging.exception("No se pudo marcar el uso del chat")
            try:
                vision.EsperarDesafio(Pagina, Sitio, EsperaReto)
            except vision.Detenido as E:
                ConservarPagina = True
                print(json.dumps({"error": str(E), "tipo": "cancelado"},
                                 ensure_ascii=False))
                return 0
            except vision.DesafioPendiente as E:
                ConservarPagina = True
                print(json.dumps({"error": str(E), "tipo": "captcha"},
                                 ensure_ascii=False))
                return 0

            Emitido = ""
            Inicio = time.monotonic()
            UltimoCambio = Inicio
            Estable = (int(A.get("estable_ms") or 1500) or 1500) / 1000
            try:
                while True:
                    if vision.Parado():
                        raise vision.Detenido(
                            "Cancelado por el usuario (kill switch de visión).")
                    Nodos = Pagina.locator(A["respuesta"])
                    Cuenta = Nodos.count()
                    # Igual que DeepSeek: la garantía es que el texto cambie
                    # o que aparezca un nodo nuevo. Sin selectores extra.
                    Actual = (TextoDe(Nodos.last, Excluir)
                              if Cuenta else "")
                    # No basta con que aumente el número de nodos: algunos
                    # sitios reutilizan el nodo o cargan historial tarde.
                    if (captura.EsNueva(Actual, Cuenta, Antes, AntesTexto,
                                        Mensaje) and Actual != Emitido):
                        Emitido = Actual
                        UltimoCambio = time.monotonic()
                    Generando = False
                    try:
                        Det = Pagina.locator(SelectorDetener(A))
                        Generando = Det.count() > 0 and Det.first.is_visible()
                    except Exception:
                        Generando = False
                    # Vía rápida: texto estable y sin botón «detener». Respaldo:
                    # el botón puede quedarse visible al terminar (DeepSeek) o
                    # la respuesta puede pausar (Claude/Gemini); se espera más.
                    Pausa = time.monotonic() - UltimoCambio
                    EstableFinal = max(Estable, 2.5)
                    if (Emitido and Pausa > EstableFinal
                            and (not Generando
                                 or Pausa > max(EstableFinal * 2, 6.0))):
                        break
                    if time.monotonic() - Inicio > Args.timeout:
                        break
                    Pagina.wait_for_timeout(250)
                if not Emitido:
                    print(json.dumps({
                        "error": "La web no devolvió texto (posible cambio de "
                                 "interfaz o respuesta no capturada).",
                        "tipo": "timeout"}, ensure_ascii=False))
                else:
                    print(json.dumps({"texto": Emitido,
                                      "chat_url": Pagina.url},
                                     ensure_ascii=False))
            except vision.Detenido as E:
                ConservarPagina = True
                vision.Auditar(Sitio, "cancelado", str(E))
                print(json.dumps({"error": str(E), "tipo": "cancelado"},
                                 ensure_ascii=False))
            except Exception as E:
                if "closed" in str(E).lower():
                    print(json.dumps({
                        "error": "La ventana del navegador se cerró durante la "
                                 "espera. No la cierres mientras Venus usa la web."},
                        ensure_ascii=False))
                else:
                    print(json.dumps({
                        "error": f"Error inesperado esperando la respuesta: {E}"},
                        ensure_ascii=False))
            return 0
        finally:
            if ConservarPagina:
                pass  # el usuario tiene que resolver el reto: no se cierra
            elif Navegador is not None:
                # Navegador real: la pestaña del chat se queda visible para
                # que el usuario la vea. El próximo envío la reutiliza.
                pass
            else:
                try:
                    Contexto.close()
                except Exception:
                    pass


if __name__ == "__main__":
    # El puente NUNCA debe morir en silencio: si algo revienta después de
    # enviar, el motor recibe un error JSON en vez de stdout vacío.
    try:
        Codigo = main()
    except SystemExit:
        raise
    except BaseException as E:  # noqa: BLE001 - red de seguridad del proceso
        logging.exception("web_bridge falló sin imprimir resultado")
        print(json.dumps({"error": f"El puente falló: {type(E).__name__}: {E}",
                          "tipo": "puente"}, ensure_ascii=False))
        Codigo = 1
    sys.exit(Codigo)

