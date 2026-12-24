"""Rent-A-House Venezuela (rentahouse.com.ve).

Listado: su índice público de anuncios (sitemap), un solo pedido. Hasta el 23 dic 2026 se recorrían las páginas
{estado}_st.html?page=N, que su robots.txt no permite, cada 1,5 s, y el portal nos cortó. Ahora: 15 s entre páginas,
máximo 700 al día, en su propio workflow (rentahouse.yml).
Ficha: JSON-LD RealEstateListing (precio, m², habitaciones, fotos) + tabla "Descripción General"
+ lista "Detalles" (planta eléctrica, pozo...) + coordenadas en <div id="map" data-latitude>.
El portal no muestra contador de vistas.
"""
import json
import logging
import re
from datetime import datetime, timedelta, timezone

from bs4 import BeautifulSoup

from .. import config
from ..http import EnPausa
from .base import Portal, normalizar, numero

log = logging.getLogger("rentahouse")

BASE = "https://rentahouse.com.ve"
INDICE = f"{BASE}/sitemap-rentahouse.com.ve-property-details.xml"
RE_LOC = re.compile(r"<loc>\s*([^<\s]+)\s*</loc>")
RE_ID = re.compile(r"_rah-(\d+-\d+)\.html")
RE_CIUDAD = re.compile(r"_en_(?:venta|alquiler)_en_(.+?)_en_.+_rah-")


class RentAHouse(Portal):
    nombre = "rentahouse"

    cliente = {"pausa": config.PAUSA_RENTAHOUSE, "agente": config.AGENTE_LECTOR, "parar_si_bloquea": True}
    listado_de_una_vez = True
    min_cobertura = 0.9  # el índice debe traer casi todo; si viene a medias no se marcan bajas

    def __init__(self):
        self.leidas = {}  # id_portal -> última lectura de la ficha
        self.ciudades = set()

    def preparar(self, db):
        desde = (datetime.now(timezone.utc) - timedelta(hours=config.HORAS_PAUSA_TRAS_BLOQUEO)).isoformat()
        if db.fila("SELECT 1 AS x FROM corridas WHERE portal = ? AND fin >= ? AND SUBSTR(nota, 1, 9) = 'bloqueado'",
                   (self.nombre, desde)):
            raise EnPausa(f"en pausa: nos bloqueó hace menos de {config.HORAS_PAUSA_TRAS_BLOQUEO} h")
        self.leidas, self.ciudades = {}, {c for cs in config.zonas("rentahouse").values() for c in cs}
        for r in db.filas("SELECT id_portal, url, ficha_leida FROM propiedades WHERE portal = ?", (self.nombre,)):
            self.leidas[r["id_portal"]] = r["ficha_leida"] or ""
            m = RE_CIUDAD.search(r["url"] or "")
            if m:
                self.ciudades.add(m.group(1))

    def listar(self, http):
        r = http.get(INDICE)
        if r.status_code != 200:
            raise RuntimeError(f"Índice de Rent-A-House: HTTP {r.status_code}")
        anuncios = {}
        for url in RE_LOC.findall(r.text):
            m = RE_ID.search(url)
            if m and url.startswith(BASE + "/") and "?" not in url:
                anuncios.setdefault(m.group(1), url)
        log.info("rentahouse índice: %d anuncios", len(anuncios))
        # Primero los nuevos y luego los que llevan más tiempo sin leerse.
        otras = {}
        for idp, url in sorted(anuncios.items(), key=lambda x: self.leidas.get(x[0], "")):
            mc = RE_CIUDAD.search(url)
            ciudad = mc.group(1) if mc else ""
            # El índice no dice el estado: se aceptan los anuncios ya guardados y las ciudades conocidas.
            en_zona = idp in self.leidas or any(c in ciudad for c in self.ciudades)
            if not en_zona:
                otras[ciudad] = otras.get(ciudad, 0) + 1
            yield {
                "id_portal": idp,
                "url": url,
                "precio": None,  # el índice no trae precio: se actualiza al leer la ficha
                "moneda": None,
                "zona_ok": en_zona,
                "vistas": None,
                "dias_publicada": None,
                "parcial": {"ciudad": ciudad},
            }
        if otras:
            log.info("rentahouse ciudades fuera de zona, sin leer: %s", otras)

    def ficha(self, http, resumen):
        r = http.get(resumen["url"])
        if r.status_code == 404 or "_rah-" not in r.url:
            return None  # ya no existe
        sopa = BeautifulSoup(r.text, "html.parser")
        ld = {}
        for s in sopa.select('script[type="application/ld+json"]'):
            try:
                d = json.loads(s.string or "")
            except ValueError:
                continue
            if d.get("@type") == "RealEstateListing":
                ld = d
        about = ld.get("about", {})
        addr = about.get("address", {})
        oferta = ld.get("offers", {})
        por = oferta.get("offeredBy", {})

        tabla = {}
        for li in sopa.select("li.dotted"):
            k, v = li.select_one(".float-left"), li.select_one(".float-right")
            if k and v:
                tabla[k.get_text(strip=True).rstrip(":").strip()] = v.get_text(" ", strip=True)
        detalles = {}
        for li in sopa.select(".detalles li"):
            t = li.get_text(" ", strip=True)
            si = "✅" in t
            nombre = t.replace("✅", "").replace("❌", "").split(":")[0].strip()
            detalles[nombre] = si

        mapa = sopa.select_one("#map[data-latitude]")
        video = sopa.select_one("iframe#youtubeplayer")

        # Fotos: el JSON-LD trae 800x600; pedimos la versión 1600x1200 del mismo CDN.
        fotos = []
        for u in ld.get("image", []) or []:
            u = re.sub(r"/ven/\d+x\d+/", "/ven/1600x1200/", u)
            if u not in fotos:
                fotos.append(u)

        titulo = ld.get("name") or (sopa.title.string if sopa.title else "")
        operacion = "venta" if "_en_venta_" in resumen["url"] else "alquiler"
        return {
            "url": resumen["url"],
            "titulo": titulo,
            "descripcion": ld.get("description"),
            "operacion": operacion,
            "tipo": normalizar(tabla.get("Tipo de Propiedad", "")),
            "precio": numero(oferta.get("price")) or resumen.get("precio"),
            "moneda": oferta.get("priceCurrency") or resumen.get("moneda"),
            "habitaciones": numero(about.get("numberOfBedrooms") or tabla.get("Dormitorios")),
            "banos": numero(about.get("numberOfBathroomsTotal") or tabla.get("Total Baños")),
            "estacionamientos": numero(tabla.get("Puestos De Estacionamiento")),
            "m2_construccion": numero((about.get("floorSize") or {}).get("value") or tabla.get("Área Privada")),
            "m2_terreno": numero(tabla.get("Terreno")),
            "estado": addr.get("addressRegion") or tabla.get("Estado"),
            "ciudad": addr.get("addressLocality") or tabla.get("Ciudad"),
            "sector": (about.get("containedInPlace") or {}).get("name") or tabla.get("Urbanización"),
            "direccion": None,
            "lat": float(mapa["data-latitude"]) if mapa else None,
            "lon": float(mapa["data-longitude"]) if mapa else None,
            "agente": por.get("name"),
            "agente_telefono": None,
            "oficina": (por.get("worksFor") or {}).get("name"),
            "caracteristicas": {**tabla, "detalles": detalles},
            "video_url": video.get("src") if video else None,
            "fecha_publicacion": ld.get("datePosted"),
            "fecha_modificacion": ld.get("dateModified"),
            "fotos": fotos,
            "datos_crudos": ld,
        }
