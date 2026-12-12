"""MLS Caracas (mlscaracas.com). Agregado el 12 dic 2026 a pedido de Alberto.

Es un sitio hecho con Wasi. robots.txt deja leer todo (salvo /get-pdf/).
Listado: https://mlscaracas.com/search?business_type[0]=for_sale|for_rent&order_by=created_at&order=desc&page=N
(12 por página; pasada la última viene vacía). Tarjetas .item con enlace /{tipo}-{op}-{zona}-{ciudad}/{id},
precio en .price .pr2, tipo y operación en .c-tags, habitaciones/baños/m² en .options.
Las fichas de mlscaracas.com responden 404 ("No se encontró inmueble"); la misma ficha está publicada
en bolsainmobiliariacaracas.com, sitio del mismo operador (Agentes Asociados Inmobiliaria, J-50184901-3),
que es el que el propio sitemap de MLS Caracas enlaza. Ficha: JSON-LD (nombre, descripción, coordenadas),
bloque .list-info-1a con "Etiqueta: valor" y fotos en image.wasi.co (clave en base64).
"""
import base64
import html
import json
import logging
import re

from bs4 import BeautifulSoup

from .base import Portal, normalizar, numero

log = logging.getLogger("mlscaracas")

LISTADO = "https://mlscaracas.com"
FICHAS = "https://bolsainmobiliariacaracas.com"
OPERACIONES = {"venta": "for_sale", "alquiler": "for_rent"}
RE_ID = re.compile(r"/([a-z0-9-]+)/(\d{6,})$")
RE_IMG = re.compile(r"https://image\.wasi\.co/([A-Za-z0-9+/=_-]{40,})")
ETIQUETAS = ["País", "Estado", "Ciudad", "Municipio", "Urbanización", "Zona", "Código", "Área Construida",
             "Área Terreno", "Área privada", "Habitaciones", "Baños", "Estacionamientos", "Año construcción",
             "Tipo de inmueble", "Tipo de negocio", "Condominio", "Precio de venta", "Precio de alquiler", "Piso"]
RE_ETIQ = re.compile(r"(" + "|".join(re.escape(e) for e in ETIQUETAS) + r"):\s*")


def datos_ficha(texto):
    """'País: Venezuela Estado: Miranda Ciudad: Caracas ...' -> dict (la primera aparición gana)."""
    partes = RE_ETIQ.split(texto)
    datos = {}
    for i in range(1, len(partes) - 1, 2):
        k, v = partes[i], partes[i + 1].strip()
        datos.setdefault(k, v)
    return datos


def clave_foto(b64):
    try:
        b64 = b64.replace("-", "+").replace("_", "/")
        d = json.loads(base64.b64decode(b64 + "=" * (-len(b64) % 4)))
        return d.get("bucket"), d.get("key")
    except (ValueError, TypeError):
        return None, None


def url_foto(bucket, key):
    """Foto original (sin recorte) en el servidor de imágenes de Wasi."""
    pedido = json.dumps({"bucket": bucket, "key": key, "edits": {"rotate": 0}}, separators=(",", ":"))
    return "https://image.wasi.co/" + base64.b64encode(pedido.encode()).decode()


class MLSCaracas(Portal):
    nombre = "mlscaracas"

    def listar(self, http):
        ya = set()  # un anuncio en venta y alquiler a la vez sale en los dos listados: se entrega una vez
        for op, negocio in OPERACIONES.items():
            vistos = set()
            for pagina in range(1, 1000):
                url = (f"{LISTADO}/search?business_type%5B0%5D={negocio}&order_by=created_at&order=desc"
                       f"&page={pagina}&for_sale={int(op == 'venta')}&for_rent={int(op == 'alquiler')}"
                       "&for_temporary_rent=0&for_transfer=0&lax_business_type=1")
                r = http.get(url)
                sopa = BeautifulSoup(r.text, "html.parser")
                tarjetas = sopa.select(".item")
                nuevos = 0
                for t in tarjetas:
                    a = t.select_one(".i-head a[href]") or t.select_one("a[href]")
                    m = RE_ID.search(a["href"]) if a else None
                    if not m or m.group(2) in vistos:
                        continue
                    vistos.add(m.group(2))
                    nuevos += 1
                    if m.group(2) in ya:
                        continue
                    ya.add(m.group(2))
                    precio = t.select_one(".price .pr2")
                    precio_txt = precio.get_text(" ", strip=True) if precio else ""
                    tags = [x.get_text(strip=True) for x in t.select(".c-tags span")]
                    ubic = t.select_one(".location")
                    yield {
                        "id_portal": m.group(2),
                        "url": f"{FICHAS}/{m.group(1)}/{m.group(2)}",
                        "precio": numero(precio_txt),
                        "moneda": "USD" if ("US$" in precio_txt or "USD" in precio_txt) else None,
                        "zona_ok": True,
                        "vistas": None,
                        "dias_publicada": None,
                        "parcial": {"operacion": op, "tipo": tags[0] if tags else "",
                                    "ubicacion": ubic.get_text(" ", strip=True).replace("En:", "").strip() if ubic else ""},
                    }
                log.info("mlscaracas %s página %d: %d tarjetas", op, pagina, nuevos)
                if not tarjetas or nuevos == 0:
                    break

    def ficha(self, http, resumen):
        r = http.get(resumen["url"])
        if r.status_code == 404:
            return None
        sopa = BeautifulSoup(r.text, "html.parser")
        bloque = sopa.select_one(".list-info-1a")
        if not bloque:
            return None  # "No se encontró inmueble"
        datos = datos_ficha(" ".join(bloque.get_text(" ").split()).replace("Detalles del inmueble", ""))

        ld = {}
        for s in sopa.select('script[type="application/ld+json"]'):
            try:
                d = json.loads(s.string or "")
            except ValueError:
                continue
            if isinstance(d, dict) and d.get("geo"):
                ld = d
        geo = ld.get("geo") or {}

        def coord(x):
            try:
                v = float(x)
                return v if v else None
            except (TypeError, ValueError):
                return None

        caracteristicas = {"datos": datos}
        for i, b in enumerate(sopa.select(".list-info-2a")):
            caracteristicas["internas" if i == 0 else "externas"] = [
                x.get_text(" ", strip=True) for x in b.select("li") if x.get_text(strip=True)]

        idp = resumen["id_portal"]
        portada = clave_foto(RE_IMG.search(ld.get("image", "") or "").group(1))[1] if RE_IMG.search(ld.get("image", "") or "") else None
        claves, fotos = [], []
        for b64 in RE_IMG.findall(r.text):
            bucket, key = clave_foto(b64)
            if not key or not key.startswith("inmuebles/") or idp not in key or key in claves:
                continue
            claves.append(key)
            fotos.append(url_foto(bucket, key))
        if portada in claves:  # la foto principal primero
            i = claves.index(portada)
            fotos.insert(0, fotos.pop(i))

        desc = ld.get("description")
        if desc:
            desc = " ".join(BeautifulSoup(html.unescape(desc), "html.parser").get_text(" ").split())
        op_txt = normalizar(datos.get("Tipo de negocio", "")) or resumen["parcial"].get("operacion", "")
        precio_txt = datos.get("Precio de venta") or datos.get("Precio de alquiler") or ""
        titulo = ld.get("name") or (sopa.title.string.split(" - US$")[0] if sopa.title and sopa.title.string else "")
        return {
            "url": resumen["url"],
            "titulo": titulo,
            "descripcion": desc,
            "operacion": "alquiler" if "alquiler" in op_txt else "venta",
            "tipo": normalizar(datos.get("Tipo de inmueble") or resumen["parcial"].get("tipo", "")),
            "precio": numero(precio_txt) or resumen.get("precio"),
            "moneda": "USD" if ("US$" in precio_txt or "USD" in precio_txt) else resumen.get("moneda"),
            "habitaciones": numero(datos.get("Habitaciones")),
            "banos": numero(datos.get("Baños")),
            "estacionamientos": numero(datos.get("Estacionamientos")),
            "m2_construccion": numero(datos.get("Área Construida") or datos.get("Área privada")),
            "m2_terreno": numero(datos.get("Área Terreno")),
            "estado": datos.get("Estado"),
            "ciudad": datos.get("Ciudad"),
            "sector": datos.get("Urbanización") or datos.get("Zona") or ld.get("address"),
            "direccion": ", ".join(x for x in (datos.get("Urbanización"), datos.get("Municipio"), datos.get("Ciudad")) if x) or None,
            "lat": coord(geo.get("latitude")),
            "lon": coord(geo.get("longitude")),
            "agente": None,
            "agente_telefono": None,
            "oficina": None,
            "caracteristicas": caracteristicas,
            "video_url": None,
            "fecha_publicacion": None,
            "fecha_modificacion": None,
            "fotos": fotos,
            "datos_crudos": ld,
        }
