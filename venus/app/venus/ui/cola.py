"""Cola FIFO de peticiones del chat.

Si Venus está respondiendo, los mensajes nuevos se guardan aquí y se
procesan en orden al terminar. No es una cadena de pasos: es una cola de
peticiones del usuario.
"""
from __future__ import annotations


class ColaPeticiones:
    def __init__(self):
        self._Items = []

    def Agregar(self, Texto, TextoIA=None, Visible=None, SoloP=False,
                Adjuntos=None):
        self._Items.append({"texto": Texto, "texto_ia": TextoIA,
                            "visible": Visible, "solo_p": bool(SoloP),
                            "adjuntos": list(Adjuntos or [])})

    def Sacar(self):
        return self._Items.pop(0) if self._Items else None

    def Vaciar(self):
        self._Items.clear()

    def Eliminar(self, Indice):
        try:
            self._Items.pop(int(Indice))
            return True
        except (IndexError, TypeError, ValueError):
            return False

    def Mover(self, Indice, Destino):
        try:
            Indice, Destino = int(Indice), int(Destino)
            if not (0 <= Indice < len(self._Items)):
                return False
            Destino = max(0, min(Destino, len(self._Items) - 1))
            if Indice == Destino:
                return False
            self._Items.insert(Destino, self._Items.pop(Indice))
            return True
        except (TypeError, ValueError):
            return False

    def Actualizar(self, Indice, Texto):
        try:
            Indice = int(Indice)
            if not (0 <= Indice < len(self._Items)):
                return False
            Texto = str(Texto or "").strip()
            if not Texto:
                return False
            self._Items[Indice]["texto"] = Texto
            # El texto visible y el preparado para la IA ya no coinciden.
            self._Items[Indice]["texto_ia"] = None
            self._Items[Indice]["visible"] = None
            return True
        except (IndexError, TypeError, ValueError):
            return False

    def Subir(self, Indice):
        return self.Mover(Indice, int(Indice) - 1)

    def Elementos(self):
        return list(self._Items)

    def __len__(self):
        return len(self._Items)
