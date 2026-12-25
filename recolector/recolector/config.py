"""Configuración del recolector. Todo se puede cambiar con variables de entorno."""
import os
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent

# Base de datos: si DATABASE_URL existe (Supabase/Postgres) se usa; si no, SQLite local.
DATABASE_URL = os.getenv("DATABASE_URL", "")
SQLITE_PATH = Path(os.getenv("SQLITE_PATH", BASE / "datos" / "quintave.db"))

# Fotos: si existen las variables de R2 se suben a Cloudflare R2; si no, se guardan en disco.
R2_ACCOUNT_ID = os.getenv("R2_ACCOUNT_ID", "")
R2_ACCESS_KEY_ID = os.getenv("R2_ACCESS_KEY_ID", "")
R2_SECRET_ACCESS_KEY = os.getenv("R2_SECRET_ACCESS_KEY", "")
R2_BUCKET = os.getenv("R2_BUCKET", "miquintave-fotos")
FOTOS_DIR = Path(os.getenv("FOTOS_DIR", BASE / "datos" / "fotos"))

# Compresión de fotos
WEBP_CALIDAD = int(os.getenv("WEBP_CALIDAD", "70"))
FOTO_ANCHO_MAX = int(os.getenv("FOTO_ANCHO_MAX", "1600"))

# Red
PAUSA_SEGUNDOS = float(os.getenv("PAUSA_SEGUNDOS", "1.5"))  # pausa entre pedidos al mismo portal
TIMEOUT = 40
USER_AGENT = os.getenv(
    "USER_AGENT",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/130.0 Safari/537.36",
)
# Rent-A-House cortó la conexión el 21, 22 y 23 dic 2026. Desde entonces se lee como pide su robots.txt:
# mínimo 10 s entre páginas (usamos 15, Alberto) y sin direcciones con "?". Nombre "website1", sin nombrar a Mi QuintaVe (decisión de
# Alberto, 23 dic, mientras consigue el permiso) y sin hacernos pasar por un navegador. Si bloquea, se para.
PAUSA_RENTAHOUSE = max(10.0, float(os.getenv("PAUSA_RENTAHOUSE", "15")))
AGENTE_LECTOR = "website1"

# Zonas a recolectar. Estado -> ciudades/municipios que nos interesan (texto normalizado con guiones).
# Barquisimeto incluye Cabudare; Acarigua incluye Araure; Valencia incluye Naguanagua y San Diego;
# Caracas incluye los municipios de Miranda del área metropolitana; Maracaibo incluye San Francisco.
ZONAS = {
    "lara": ["barquisimeto", "cabudare", "iribarren", "palavecino"],
    "portuguesa": ["acarigua", "araure", "paez"],
    "carabobo": ["valencia", "naguanagua", "san-diego"],
    "distrito-capital": ["caracas"],
    "miranda": ["caracas", "chacao", "baruta", "el-hatillo"],
    "zulia": ["maracaibo", "san-francisco"],
    "aragua": ["maracay", "turmero", "girardot", "mario-briceno-iragorry", "santiago-marino"],
    "miranda-resto": [],  # lista vacía = todo el estado
    # Desde 5 dic 2026 (decisión de Alberto: todo el país de una vez): estados completos.
    "nueva-esparta": [],
    "falcon": [],
    "anzoategui": [],
    "tachira": [],
    "yaracuy": [],
    "merida": [],
    "la-guaira": [],
    "monagas": [],
    "trujillo": [],
    "barinas": [],
    "sucre": [],
    "bolivar": [],
    "guarico": [],
    "cojedes": [],
    "apure": [],
}

# Cada portal nombra algunos estados distinto; None = ese portal no se recorre en ese estado.
# (Rent-A-House pone toda Caracas, incluso Chacao y Baruta, en "distrito-metropolitano".)
ESTADOS_PORTAL = {
    "rentahouse": {"distrito-capital": "distrito-metropolitano", "miranda": None, "miranda-resto": "miranda",
                   "la-guaira": "vargas"},
    "century21": {"miranda": None, "miranda-resto": "miranda"},
}


# REMAX solo en los estados donde los otros dos portales tienen pocos anuncios (Alberto, 9 dic 2026).
# Clave = estado como en ZONAS; valor = nombre que usa remax.com.ve en el filtro ?ubi=<Estado>, VEN
ESTADOS_REMAX = {
    "tachira": "Táchira",
    "trujillo": "Trujillo",
    "monagas": "Monagas",
    "anzoategui": "Anzoátegui",
    "sucre": "Sucre",
}


def zonas(portal):
    """Estados con el nombre que usa ese portal -> ciudades."""
    alias = ESTADOS_PORTAL.get(portal, {})
    return {alias.get(e, e): c for e, c in ZONAS.items() if alias.get(e, e)}


# Tiempo máximo por portal en cada corrida (minutos). Si se pasa, la corrida se corta sin marcar bajas
# y al día siguiente sigue donde quedó (las propiedades ya leídas no se vuelven a leer).
# Desde 5 dic 2026 cada portal corre en su propio trabajo de GitHub Actions, en paralelo (máx. 6 h cada uno).
LIMITE_MINUTOS = {"rentahouse": int(os.getenv("LIMITE_RAH", "300")), "century21": int(os.getenv("LIMITE_C21", "300")),
                  "remax": int(os.getenv("LIMITE_REMAX", "300")),
                  "mlscaracas": int(os.getenv("LIMITE_MLS", "300"))}
# Hora (UTC) en que los portales dejan de recolectar, pase lo que pase, para que la corrida termine
# antes de las 6:30 a. m. de Venezuela (decisión de Alberto, 5 dic 2026: ventana 12:30 a 6:30 a. m. VET).
# 10:00 UTC = 6:00 a. m. VET; deja ~30 min para bajas, limpieza y el trabajo de cierre. Vacío = sin hora tope.
HORA_FIN_UTC = os.getenv("HORA_FIN_UTC", "10:00")

# Seguridad para no marcar como "eliminadas" propiedades por un fallo del portal:
# solo se marcan bajas si esta corrida vio al menos este % de las activas de la corrida anterior.
MIN_COBERTURA_PARA_BAJAS = 0.7
# Fotos de anuncios dados de baja: se borran del almacén pasados estos días (se conserva la portada).
DIAS_GRACIA_FOTOS = int(os.getenv("DIAS_GRACIA_FOTOS", "15"))

# Cada cuántos días volver a leer la ficha completa aunque no haya cambiado el precio.
REFRESCAR_FICHA_DIAS = 7
# Rent-A-House lee a 15 s por página (máximo 700 al día,
# ver abajo): primero las nuevas y luego las más viejas; repasar todo toma ~15 días.
REFRESCAR_FICHA_DIAS_PORTAL = {"rentahouse": 2}
# Rent-A-House nos cortó tras 800 fichas justas el 23 y el 24 dic 2026: se para antes, y con un solo turno al día.
FICHAS_MAX_CORRIDA = {"rentahouse": int(os.getenv("FICHAS_RAH", "700"))}
# Si Rent-A-House nos bloquea, no se le vuelve a pedir nada en estas horas.
HORAS_PAUSA_TRAS_BLOQUEO = 24
# Máximo de fotos que se guardan por anuncio (las primeras, portada incluida). Decisión de Alberto, 5 dic 2026.
FOTOS_MAX = int(os.getenv("FOTOS_MAX", "10"))
# Fichas leídas antes de esta fecha se vuelven a leer (p. ej. para cambiar las fotos de versión).
# Se reparte solo en varias corridas por el límite de minutos de cada portal.
RELEER_FICHAS_ANTES_DE = {"century21": "2026-12-05"}
