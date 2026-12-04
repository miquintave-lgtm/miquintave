"""CENTURY 21 Venezuela (century21.com.ve, plataforma OmniMLS / 21online).

Listado: /v/resultados/operacion_alquiler-o-venta/en-pais_venezuela/en-estado_{estado}/pagina_N
         (100 por página; los datos vienen en JSON dentro de window.REP_LOG_APP_PROPS).
Ficha:   /propiedad/{id}_{slug}, mismo JSON con descripción completa, todas las fotos y amenidades.
El JSON trae "dias" (días publicada) pero no un contador de vistas público.
"""
import json
import logging

from .. import config
from .base import Portal, normalizar, numero

log = logging.getLogger("century21")

BASE = "https://www.century21.com.ve"


def extraer_props(html):
    i = html.find("window.REP_LOG_APP_PROPS")
    if i < 0:
        return None
    j = html.find("data:", i)
    j = html.find("{", j)
    obj, _ = json.JSONDecoder().raw_decode(html[j:])
    return obj


def en_zona(texto_ubicacion, ciudades):
    t = normalizar(texto_ubicacion)
    return not ciudades or any(c in t for c in ciudades)


class Century21(Portal):
    nombre = "century21"

    def listar(self, http):
        for estado, ciudades in config.zonas("century21").items():
            vistos = set()
            for pagina in range(1, 100):
                url = (f"{BASE}/v/resultados/operacion_alquiler-o-venta/en-pais_venezuela/"
                       f"en-estado_{estado}" + (f"/pagina_{pagina}" if pagina > 1 else ""))
                datos = extraer_props(http.get(url).text) or {}
                res = datos.get("results") or []
                nuevos = 0
                for p in res:
                    pid = str(p["id"])
                    if pid in vistos:
                        continue
                    vistos.add(pid)
                    nuevos += 1
                    ubic = " ".join(str(p.get(k) or "") for k in ("colonia", "municipio", "municipioWeb", "coloniaWeb"))
                    yield {
                        "id_portal": pid,
                        "url": BASE + p["urlCorrectaPropiedad"],
                        "precio": numero(p.get("precio")),
                        "moneda": p.get("moneda"),
                        "zona_ok": en_zona(ubic, ciudades),
                        "vistas": None,
                        "dias_publicada": None,
                        "parcial": p,
                    }
                total = numero(datos.get("totalHits")) or 0
                log.info("century21 %s página %d: %d (total %s)", estado, pagina, nuevos, total)
                if nuevos == 0 or len(vistos) >= total:
                    break

    def ficha(self, http, resumen):
        r = http.get(resumen["url"])
        if r.status_code == 404:
            return None
        d = extraer_props(r.text)
        if not d or not d.get("entity"):
            return None
        e = d["entity"]
        fotos = []
        for f in d.get("fotos") or []:
            # largeSMA: tamaño completo que Century 21 sirve sin marca de agua (decisión de Alberto, 4 dic 2026).
            # El crédito "Foto cortesía de Century 21 Venezuela" se sigue mostrando debajo de cada foto.
            u = f.get("largeSMA") or f.get("large3") or f.get("large2") or f.get("large")
            if u and u not in fotos:
                fotos.append(u)
        carac = {}
        try:
            for c in json.loads(e.get("caracteristicasJSON") or "{}").get("campos", []):
                if c.get("valor") not in (None, "", False):
                    carac[c.get("label") or c.get("nombre")] = c.get("valor")
        except ValueError:
            pass
        carac["amenidades_texto"] = d.get("amenitiesTxt")
        for k in ("edoConservacion", "edad", "pisoEnQueSeEncuentra", "numeroElevadores", "tipoPiso", "alberca", "noMascotas"):
            if e.get(k) not in (None, ""):
                carac[k] = e.get(k)
        operacion = "alquiler" if (e.get("tipoOperacion") or "").startswith("renta") else "venta"
        agente = " ".join(x for x in (e.get("usname"), e.get("apellidoP")) if x)
        return {
            "url": resumen["url"],
            "titulo": e.get("encabezado"),
            "descripcion": e.get("descripcion"),
            "operacion": operacion,
            "tipo": normalizar(e.get("tipoPropiedad")),
            "precio": numero(e.get("precio")) or resumen.get("precio"),
            "moneda": e.get("moneda") or resumen.get("moneda"),
            "habitaciones": numero(e.get("recamaras")),
            "banos": (numero(e.get("banios")) or 0) + 0.5 * (numero(e.get("mediosBanios")) or 0) or None,
            "estacionamientos": numero(e.get("estacionamientos")),
            "m2_construccion": numero(e.get("m2C")),
            "m2_terreno": numero(e.get("m2T")),
            "estado": e.get("estado"),
            "ciudad": e.get("municipio"),
            "sector": e.get("colonia"),
            "direccion": None if e.get("ocultarCalleInternet") else e.get("calle"),
            "lat": float(e["lat"]) if e.get("lat") and not e.get("ocultarMapaInternet") else None,
            "lon": float(e["lon"]) if e.get("lon") and not e.get("ocultarMapaInternet") else None,
            "agente": agente or None,
            "agente_telefono": e.get("whatsapp") or e.get("usuatelMovil"),
            "oficina": e.get("nombreOfna"),
            "caracteristicas": carac,
            "video_url": e.get("videoUrl"),
            "fecha_publicacion": (resumen.get("parcial") or {}).get("fechaAlta"),
            "fecha_modificacion": e.get("fechaModificacion"),
            "dias_publicada": e.get("dias"),
            "fotos": fotos,
            "datos_crudos": {"entity": e, "fotos": d.get("fotos")},
        }
