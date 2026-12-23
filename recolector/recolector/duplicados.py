"""Agrupa la misma propiedad publicada en varios portales (o repetida en el mismo).

Dos anuncios son la misma propiedad si:
  a) comparten al menos 2 fotos casi idénticas (huella dHash a distancia <= 6), o
  b) están a menos de 60 m, mismo tipo de operación, precio a menos de 5 %
     y mismas habitaciones (cuando ambos las indican).
Cada grupo recibe un grupo_id (el id más antiguo del grupo).
"""
import math
from collections import defaultdict

from .db import DB
from .fotos import distancia


def metros(a, b):
    dlat = math.radians(b["lat"] - a["lat"])
    dlon = math.radians(b["lon"] - a["lon"])
    x = math.sin(dlat / 2) ** 2 + math.cos(math.radians(a["lat"])) * math.cos(math.radians(b["lat"])) * math.sin(dlon / 2) ** 2
    return 6371000 * 2 * math.asin(math.sqrt(x))


def parecidas(a, b):
    if a["operacion"] != b["operacion"] or None in (a["lat"], b["lat"], a["precio"], b["precio"]):
        return False
    if a["habitaciones"] and b["habitaciones"] and a["habitaciones"] != b["habitaciones"]:
        return False
    if abs(a["precio"] - b["precio"]) > 0.05 * max(a["precio"], b["precio"]):
        return False
    return metros(a, b) < 60


def agrupar(db=None):
    db = db or DB()
    props = db.filas("""SELECT id, operacion, precio, habitaciones, lat, lon, primera_vez_visto, grupo_id
                        FROM propiedades WHERE activa = 1""")
    padre = {p["id"]: p["id"] for p in props}

    def raiz(x):
        while padre[x] != x:
            padre[x] = padre[padre[x]]
            x = padre[x]
        return x

    def unir(a, b):
        ra, rb = raiz(a), raiz(b)
        if ra != rb:
            padre[rb] = ra

    # a) fotos compartidas
    huellas = db.filas("SELECT propiedad_id, huella FROM fotos WHERE huella IS NOT NULL")
    huellas = [h for h in huellas if h["propiedad_id"] in padre]
    por_prefijo = defaultdict(list)  # cubeta por los primeros 4 hex para no comparar todo con todo
    for h in huellas:
        por_prefijo[h["huella"][:4]].append(h)
    coincidencias = defaultdict(int)
    for cubeta in por_prefijo.values():
        for i, x in enumerate(cubeta):
            for y in cubeta[i + 1:]:
                if x["propiedad_id"] != y["propiedad_id"] and distancia(x["huella"], y["huella"]) <= 6:
                    coincidencias[tuple(sorted((x["propiedad_id"], y["propiedad_id"])))] += 1
    for (a, b), n in coincidencias.items():
        if n >= 2:
            unir(a, b)

    # b) ubicación + precio
    con_geo = sorted([p for p in props if p["lat"] is not None], key=lambda p: p["lat"])
    for i, a in enumerate(con_geo):
        for b in con_geo[i + 1:]:
            if b["lat"] - a["lat"] > 0.001:  # ~110 m
                break
            if parecidas(a, b):
                unir(a["id"], b["id"])

    grupos = defaultdict(list)
    for p in props:
        grupos[raiz(p["id"])].append(p)
    n_dup = 0
    db.commit()
    db.turno(masivo=True)
    for miembros in grupos.values():
        gid = min(miembros, key=lambda p: (p["primera_vez_visto"], p["id"]))["id"]
        if len(miembros) > 1:
            n_dup += 1
        for m in miembros:
            if m["grupo_id"] != gid:  # solo lo que cambia: antes reescribía los ~18.000 cada noche
                db.ejecutar("UPDATE propiedades SET grupo_id = ? WHERE id = ?", (gid, m["id"]))
    db.commit()
    return {"propiedades": len(props), "grupos": len(grupos), "grupos_con_duplicados": n_dup}
