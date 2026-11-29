import logging
import time

import requests

from . import config

log = logging.getLogger("http")


class Cliente:
    """requests con pausas entre pedidos y reintentos."""

    def __init__(self, pausa=None):
        self.s = requests.Session()
        self.s.headers.update({
            "User-Agent": config.USER_AGENT,
            "Accept-Language": "es-VE,es;q=0.9",
        })
        self.pausa = config.PAUSA_SEGUNDOS if pausa is None else pausa
        self._ultimo = 0.0

    def get(self, url, intentos=3, **kw):
        for i in range(intentos):
            espera = self.pausa - (time.time() - self._ultimo)
            if espera > 0:
                time.sleep(espera)
            self._ultimo = time.time()
            try:
                r = self.s.get(url, timeout=config.TIMEOUT, **kw)
                if r.status_code in (429, 500, 502, 503, 504):
                    raise requests.HTTPError(f"HTTP {r.status_code}")
                return r
            except requests.RequestException as e:
                log.warning("Fallo %s (%s), intento %d", url, e, i + 1)
                time.sleep(5 * (i + 1))
        raise RuntimeError(f"No se pudo descargar {url}")
