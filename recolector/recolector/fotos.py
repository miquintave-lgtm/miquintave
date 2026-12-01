"""Descarga, compresión a WebP y guardado de fotos (disco local o Cloudflare R2)."""
import hashlib
import io
import logging

from PIL import Image

from . import config

log = logging.getLogger("fotos")


def dhash(img, tam=8):
    """Huella perceptual de 64 bits: dos fotos iguales (aunque estén re-comprimidas) dan huellas casi iguales."""
    g = img.convert("L").resize((tam + 1, tam), Image.LANCZOS)
    px = list(g.getdata())
    bits = 0
    for y in range(tam):
        for x in range(tam):
            bits = (bits << 1) | (px[y * (tam + 1) + x] > px[y * (tam + 1) + x + 1])
    return f"{bits:016x}"


def distancia(h1, h2):
    return bin(int(h1, 16) ^ int(h2, 16)).count("1")


class Almacen:
    def __init__(self):
        self.r2 = None
        if config.R2_ACCOUNT_ID and config.R2_ACCESS_KEY_ID:
            import boto3

            self.r2 = boto3.client(
                "s3",
                endpoint_url=f"https://{config.R2_ACCOUNT_ID}.r2.cloudflarestorage.com",
                aws_access_key_id=config.R2_ACCESS_KEY_ID,
                aws_secret_access_key=config.R2_SECRET_ACCESS_KEY,
                region_name="auto",
            )
        else:
            config.FOTOS_DIR.mkdir(parents=True, exist_ok=True)

    def borrar(self, claves):
        """Borra archivos del almacén (en lotes de 1000 para R2)."""
        claves = [c for c in claves if c]
        if self.r2:
            for i in range(0, len(claves), 1000):
                self.r2.delete_objects(Bucket=config.R2_BUCKET, Delete={
                    "Objects": [{"Key": c} for c in claves[i:i + 1000]], "Quiet": True})
        else:
            for c in claves:
                (config.FOTOS_DIR / c).unlink(missing_ok=True)

    def guardar(self, clave, datos):
        if self.r2:
            self.r2.put_object(Bucket=config.R2_BUCKET, Key=clave, Body=datos,
                               ContentType="image/webp", CacheControl="public, max-age=31536000")
            return clave
        ruta = config.FOTOS_DIR / clave
        ruta.parent.mkdir(parents=True, exist_ok=True)
        ruta.write_bytes(datos)
        return str(ruta.relative_to(config.FOTOS_DIR))


def procesar(http, almacen, propiedad_id, url):
    """Descarga una foto, la convierte a WebP y la guarda. Devuelve dict con los datos de la foto."""
    r = http.get(url)
    if r.status_code != 200 or not r.content:
        raise RuntimeError(f"HTTP {r.status_code}")
    img = Image.open(io.BytesIO(r.content))
    img.load()
    if img.mode not in ("RGB", "RGBA"):
        img = img.convert("RGB")
    if img.width > config.FOTO_ANCHO_MAX:
        alto = round(img.height * config.FOTO_ANCHO_MAX / img.width)
        img = img.resize((config.FOTO_ANCHO_MAX, alto), Image.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, "WEBP", quality=config.WEBP_CALIDAD, method=6)
    datos = buf.getvalue()
    portal, idp = propiedad_id.split(":", 1)
    nombre = hashlib.sha1(url.encode()).hexdigest()[:16]
    clave = f"{portal}/{idp}/{nombre}.webp"
    archivo = almacen.guardar(clave, datos)
    return {
        "archivo": archivo,
        "ancho": img.width,
        "alto": img.height,
        "bytes": len(datos),
        "bytes_original": len(r.content),
        "huella": dhash(img),
    }
