"""Rent-A-House Venezuela (rentahouse.com.ve).

Listado: https://rentahouse.com.ve/propiedades_ubicadas_en_{estado}_st.html?page=N (12 por página, HTML).
Ficha: JSON-LD RealEstateListing (precio, m², habitaciones, fotos) + tabla "Descripción General"
+ lista "Detalles" (planta eléctrica, pozo...) + coordenadas en <div id="map" data-latitude>.
El portal no muestra contador de vistas.
"""
import json
import logging
import re

from bs4 import BeautifulSoup

from .. import config
from .base import Portal, normalizar, numero

log = logging.getLogger("rentahouse")

BASE = "https://rentahouse.com.ve"
RE_ID = re.compile(r"_rah-(\d+-\d+)\.html")
RE_CIUDAD = re.compile(r"_en_(?:venta|alquiler)_en_(.+?)_en_.+_rah-")


class RentAHouse(Portal):
    nombre = "rentahouse"

    def listar(self, http):
        for estado, ciudades in config.zonas("rentahouse").items():
            vistos = set()
            for pagina in range(1, 1000):  # Caracas pasa de 430 páginas (antes el tope de 299 dejaba fuera ~1.500)
                url = (f"{BASE}/propiedades_ubicadas_en_{estado}_st.html"
                       f"?orderBy=entryTimestamp%20desc&page={pagina}")
                r = http.get(url)
                sopa = BeautifulSoup(r.text, "html.parser")
                tarjetas = sopa.select(".property-list")
                nuevos = 0
                for t in tarjetas:
                    a = t.select_one("a[href*='_rah-']")
                    if not a:
                        continue
                    href = a["href"]
                    m = RE_ID.search(href)
                    if not m or m.group(1) in vistos:
                        continue
                    vistos.add(m.group(1))
                    nuevos += 1
                    mc = RE_CIUDAD.search(href)
                    ciudad = mc.group(1) if mc else ""
                    precio_txt = t.select_one(".price strong")
                    precio_txt = precio_txt.get_text(" ", strip=True) if precio_txt else ""
                    yield {
                        "id_portal": m.group(1),
                        "url": href if href.startswith("http") else BASE + href,
                        "precio": numero(precio_txt),
                        "moneda": "USD" if "USD" in precio_txt else None,
                        "zona_ok": not ciudades or any(c in ciudad for c in ciudades),
                        "vistas": None,
                        "dias_publicada": None,
                        "parcial": {"ciudad": ciudad, "estado": estado},
                    }
                log.info("rentahouse %s página %d: %d tarjetas", estado, pagina, nuevos)
                if not tarjetas or nuevos == 0:
                    break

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
