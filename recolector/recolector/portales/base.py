import re
import unicodedata

from .. import config


def normalizar(t):
    t = unicodedata.normalize("NFKD", str(t or "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", t).strip("-")


def numero(t):
    """'USD 75.000' -> 75000.0 ; '1.821' -> 1821.0 ; '81 m2' -> 81.0 ; '2,5' -> 2.5"""
    if t is None:
        return None
    if isinstance(t, (int, float)):
        return float(t)
    m = re.search(r"\d[\d.,]*", str(t))
    if not m:
        return None
    s = m.group(0)
    if "," in s and "." in s:
        s = s.replace(".", "").replace(",", ".")
    elif "," in s:
        s = s.replace(",", ".") if len(s.split(",")[-1]) != 3 else s.replace(",", "")
    elif s.count(".") >= 1 and len(s.split(".")[-1]) == 3:
        s = s.replace(".", "")
    try:
        return float(s)
    except ValueError:
        return None


class Portal:
    """Cada portal implementa:
    - listar(http): genera resúmenes {id_portal, url, precio, moneda, zona_ok, vistas, dias_publicada, parcial}
    - ficha(http, resumen): devuelve dict con todos los campos de la tabla propiedades + 'fotos': [urls]
    """

    nombre = "base"
    # Los tres siguientes los cambia un portal que se lee despacio desde su índice público (Rent-A-House).
    cliente = {}  # opciones de http.Cliente
    listado_de_una_vez = False  # listar() entrega todo al inicio: al acabarse el tiempo solo se dejan de leer fichas
    min_cobertura = config.MIN_COBERTURA_PARA_BAJAS

    def preparar(self, db):
        """Se llama antes de listar(), por si el portal necesita saber qué hay guardado."""

    def listar(self, http):
        raise NotImplementedError

    def ficha(self, http, resumen):
        raise NotImplementedError
