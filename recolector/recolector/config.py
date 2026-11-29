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

# Zonas a recolectar. Estado (como lo nombra cada portal) -> ciudades/municipios que nos interesan.
# Barquisimeto incluye Cabudare (misma zona metropolitana); Acarigua incluye Araure.
ZONAS = {
    "lara": ["barquisimeto", "cabudare", "iribarren", "palavecino"],
    "portuguesa": ["acarigua", "araure", "paez"],
}

# Seguridad para no marcar como "eliminadas" propiedades por un fallo del portal:
# solo se marcan bajas si esta corrida vio al menos este % de las activas de la corrida anterior.
MIN_COBERTURA_PARA_BAJAS = 0.7

# Cada cuántos días volver a leer la ficha completa aunque no haya cambiado el precio.
REFRESCAR_FICHA_DIAS = 7
