"""REMAX Venezuela (remax.com.ve). Desde 9 dic 2026, solo en los estados donde Rent-A-House y
Century 21 tienen pocos anuncios (decisión de Alberto: "solo los estados flojos").

Listado: https://www.remax.com.ve/inmuebles/{venta|alquiler}?ubi=<Estado>, VEN&page=N (27 por página,
HTML del servidor; sin ubi no lista nada). Tarjetas .inmueble-item con data-inmueble-id y data-url.
Pasada la última página viene vacía.
Ficha: /inmuebles/{tipo}/{venta|alquiler}/{slug}-{id}. JSON-LD Product (nombre, descripción, precio),
lista .lista-datos (<li><b>Etiqueta:</b> valor), coordenadas en .inmueble-map[data-props],
asesor en .nombre-agente y oficina en .nombre-inmobiliaria. Anuncio borrado = 404.
robots.txt permite todo con Crawl-delay 1 (nuestra pausa es 1,5 s).
"""
import json
import logging
import re
from urllib.parse import quote

from bs4 import BeautifulSoup

from .. import config
from .base import Portal, normalizar, numero

log = logging.getLogger("remax")

BASE = "https://www.remax.com.ve"
RE_FICHA = re.compile(r"/inmuebles/([^/]+)/(venta|alquiler)/[^/?#]+-(\d+)/?$")


def _ld_product(sopa):
    for s in sopa.select('script[type="application/ld+json"]'):
        try:
            d = json.loads(s.string or "")
        except ValueError:
            continue
        for x in d if isinstance(d, list) else [d]:
            if isinstance(x, dict) and x.get("@type") == "Product":
                return x
    return {}


def _props(sopa, selector):
    el = sopa.select_one(selector)
    try:
        return json.loads(el["data-props"]) if el and el.get("data-props") else {}
    except ValueError:
        return {}


class Remax(Portal):
    nombre = "remax"

    def listar(self, http):
        for estado, nombre_remax in config.ESTADOS_REMAX.items():
            for op in ("venta", "alquiler"):
                vistos = set()
                for pagina in range(1, 400):
                    url = f"{BASE}/inmuebles/{op}?ubi={quote(nombre_remax + ', VEN')}&page={pagina}"
                    r = http.get(url)
                    sopa = BeautifulSoup(r.text, "html.parser")
                    tarjetas = sopa.select(".inmueble-item[data-inmueble-id]")
                    nuevos = 0
                    for t in tarjetas:
                        idp = t["data-inmueble-id"].strip()
                        enlace = t.select_one("[data-url]")
                        if not idp or idp in vistos or not enlace:
                            continue
                        vistos.add(idp)
                        nuevos += 1
                        precio_el = t.select_one(".precio-valor") or t.select_one(".precio")
                        precio_txt = precio_el.get_text(" ", strip=True) if precio_el else ""
                        ubic = t.select_one(".ubicacion")
                        yield {
                            "id_portal": idp,
                            "url": enlace["data-url"],
                            "precio": numero(precio_txt),
                            "moneda": "USD" if "USD" in precio_txt else None,
                            "zona_ok": True,  # todo el estado
                            "vistas": None,
                            "dias_publicada": None,
                            "parcial": {"estado": estado, "operacion": op,
                                        "ubicacion": ubic.get_text(" ", strip=True) if ubic else ""},
                        }
                    log.info("remax %s %s página %d: %d tarjetas", estado, op, pagina, nuevos)
                    if not tarjetas or nuevos == 0:
                        break

    def ficha(self, http, resumen):
        r = http.get(resumen["url"])
        if r.status_code == 404:
            return None  # ya no existe
        sopa = BeautifulSoup(r.text, "html.parser")
        datos = {}
        for li in sopa.select(".lista-datos li") + sopa.select("li"):  # primero la lista de datos
            b = li.find("b")
            if not b:
                continue
            k = b.get_text(" ", strip=True).rstrip(":").strip()
            v = li.get_text(" ", strip=True)[len(b.get_text(" ", strip=True)):].strip()
            if k and k not in datos:
                datos[k] = v
        if not datos.get("Tipo") and not sopa.select_one(".lista-datos"):
            return None  # no es una ficha (redirigió a otra página)

        ld = _ld_product(sopa)
        oferta = ld.get("offers") or {}
        if isinstance(oferta, list):
            oferta = oferta[0] if oferta else {}
        mapa = (_props(sopa, ".inmueble-map").get("ubicacion")) or {}
        contacto = _props(sopa, ".contacta-con-nosotros-container").get("inmuebleData") or {}

        m = RE_FICHA.search(resumen["url"])
        idp = m.group(3) if m else resumen.get("id_portal", "")
        operacion = (m.group(2) if m else None) or normalizar(datos.get("Inmueble en", "")) or "venta"

        # Fotos del carrusel, en orden; se omiten las miniaturas (P_) y las de redes (OG_).
        fotos = []
        for img in sopa.select("img[src*='/inmuebles_usados/']"):
            u = img["src"]
            nombre = u.rsplit("/", 1)[-1]
            if f"/inmuebles_usados/{idp}/" not in u or nombre.startswith(("P_", "OG_")):
                continue
            if u not in fotos:
                fotos.append(u)

        def coord(x):
            try:
                return float(x)
            except (TypeError, ValueError):
                return None

        agente = sopa.select_one(".nombre-agente")
        oficina = sopa.select_one(".nombre-inmobiliaria")
        tel = sopa.select_one(".agente-derecha a[href^='tel:']")
        titulo = ld.get("name") or contacto.get("titulo") or (sopa.title.string if sopa.title else "")
        return {
            "url": resumen["url"],
            "titulo": titulo,
            "descripcion": ld.get("description"),
            "operacion": "alquiler" if operacion.startswith("alquiler") else "venta",
            "tipo": normalizar(datos.get("Tipo") or (m.group(1) if m else "")),
            "precio": numero(oferta.get("price")) or numero(datos.get("Precio")) or resumen.get("precio"),
            "moneda": oferta.get("priceCurrency") or ("USD" if "USD" in datos.get("Precio", "") else resumen.get("moneda")),
            "habitaciones": numero(datos.get("Habitaciones")),
            "banos": numero(datos.get("Baños")),
            "estacionamientos": numero(datos.get("Estacionamiento")),
            "m2_construccion": numero(datos.get("Área de Construcción")),
            "m2_terreno": numero(datos.get("Área de Terreno")),
            "estado": datos.get("Estado") or config.ESTADOS_REMAX.get(resumen.get("parcial", {}).get("estado")),
            "ciudad": datos.get("Ciudad"),
            "sector": datos.get("Urbanización"),
            "direccion": datos.get("Dirección") or contacto.get("direccion"),
            "lat": coord(mapa.get("latitud")),
            "lon": coord(mapa.get("longitud")),
            "agente": agente.get_text(" ", strip=True) if agente else contacto.get("nombreAgente"),
            "agente_telefono": tel["href"][4:] if tel else contacto.get("telefonoWhatsApp"),
            "oficina": oficina.get_text(" ", strip=True) if oficina else None,
            "caracteristicas": datos,
            "video_url": None,
            "fecha_publicacion": None,
            "fecha_modificacion": None,
            "fotos": fotos,
            "datos_crudos": {"ld": ld, "contacto": contacto},
        }
