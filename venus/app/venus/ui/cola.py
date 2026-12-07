"""Cola FIFO de peticiones del chat.

Si Venus está respondiendo, los mensajes nuevos se guardan aquí y se
procesan en orden al terminar. No es una cadena de pasos: es una cola de
peticiones del usuario.
"""
from __future__ import annotations


class ColaPeticiones:
    def __init__(self):
        self._Items = []

    def Agregar(self, Texto, TextoIA=None, Visible=None, SoloP=False):
        self._Items.append({"texto": Texto, "texto_ia": TextoIA,
                            "visible": Visible, "solo_p": bool(SoloP)})

    def Sacar(self):
        return self._Items.pop(0) if self._Items else None

    def Vaciar(self):
        self._Items.clear()

    def Elementos(self):
        return list(self._Items)

    def __len__(self):
        return len(self._Items)
