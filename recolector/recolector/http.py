import logging
import time

import requests

from . import config

log = logging.getLogger("http")


class Bloqueado(RuntimeError):
    """El portal rechaza o corta la conexión: hay que dejar de pedirle páginas, no insistir."""


class EnPausa(RuntimeError):
    """El portal nos bloqueó hace poco: esta corrida no le pide nada."""


class Cliente:
    """requests con pausas entre pedidos y reintentos.
    Con parar_si_bloquea, un 403/429 o una conexión que no se logra lanza Bloqueado."""

    def __init__(self, pausa=None, agente=None, parar_si_bloquea=False):
        self.s = requests.Session()
        self.s.headers.update({
            "User-Agent": agente or config.USER_AGENT,
            "Accept-Language": "es-VE,es;q=0.9",
        })
        self.pausa = config.PAUSA_SEGUNDOS if pausa is None else pausa
        self._ultimo = 0.0
        self.parar_si_bloquea = parar_si_bloquea

    def get(self, url, intentos=3, **kw):
        sin_conexion = False
        for i in range(intentos):
            espera = self.pausa - (time.time() - self._ultimo)
            if espera > 0:
                time.sleep(espera)
            self._ultimo = time.time()
            try:
                r = self.s.get(url, timeout=config.TIMEOUT, **kw)
                if self.parar_si_bloquea and r.status_code in (403, 429):
                    raise Bloqueado(f"HTTP {r.status_code} en {url}")
                if r.status_code in (429, 500, 502, 503, 504):
                    raise requests.HTTPError(f"HTTP {r.status_code}")
                return r
            except requests.RequestException as e:
                sin_conexion = isinstance(e, (requests.ConnectionError, requests.Timeout))
                log.warning("Fallo %s (%s), intento %d", url, e, i + 1)
                time.sleep(5 * (i + 1))
        if self.parar_si_bloquea and sin_conexion:
            raise Bloqueado(f"No responde: {url}")
        raise RuntimeError(f"No se pudo descargar {url}")
