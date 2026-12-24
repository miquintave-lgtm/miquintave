"""Agrupa la misma propiedad publicada en varios portales (o repetida en el mismo).

Dos anuncios pueden ser la misma propiedad solo si sus datos no se contradicen: misma operación, misma zona
del país y precio, metros, habitaciones y baños parecidos (ver compatibles()). Además hace falta una prueba:
  a) comparten al menos 2 fotos casi idénticas (huella dHash a distancia <= 6), o
  b) están a menos de 60 m con casi el mismo precio, los mismos metros, habitaciones y baños, y el punto del
     mapa es de verdad el de la propiedad (ver puntos_genericos()).
Cada grupo recibe un grupo_id (el id más antiguo del grupo). La página muestra un solo anuncio por grupo.

Hasta el 24 dic 2026 se unía en cadena (A con B, B con C...) sin comparar A con C. Con el punto por defecto
que Rent-A-House pone cuando no sabe la dirección, un solo grupo juntó 2.000 anuncios distintos y la página
los ocultaba. Ahora dos grupos se unen solo si TODOS sus anuncios son compatibles entre sí.
"""
import math
from collections import defaultdict

from .ciudades import ciudad_web, sin_tilde
from .db import DB
from .fotos import distancia

# Los portales no se ponen de acuerdo en si Baruta o El Hatillo son Caracas o Miranda.
GRAN_CARACAS = {"Caracas", "Miranda", "La Guaira"}
SECTORES_PUNTO_GENERICO = 3  # sectores distintos alrededor del mismo punto para no creerle al mapa


def metros(a, b):
    dlat = math.radians(b["lat"] - a["lat"])
    dlon = math.radians(b["lon"] - a["lon"])
    x = math.sin(dlat / 2) ** 2 + math.cos(math.radians(a["lat"])) * math.cos(math.radians(b["lat"])) * math.sin(dlon / 2) ** 2
    return 6371000 * 2 * math.asin(math.sqrt(x))


def cerca(x, y, tolerancia):
    """True si se parecen (en proporción) o si falta alguno de los dos datos."""
    return not x or not y or abs(x - y) <= tolerancia * max(x, y)


def zona(p):
    c = ciudad_web(p["estado"], p["ciudad"])
    return "Gran Caracas" if c in GRAN_CARACAS else c


def mismos_metros(a, b, tolerancia):
    """Compara construcción con construcción; si a alguno le falta, terreno con terreno."""
    if a["m2_construccion"] and b["m2_construccion"]:
        return cerca(a["m2_construccion"], b["m2_construccion"], tolerancia)
    return cerca(a["m2_terreno"], b["m2_terreno"], tolerancia)


def compatibles(a, b):
    """False si los datos dicen que son propiedades distintas (o venta y alquiler de la misma)."""
    return (a["operacion"] == b["operacion"] and a["zona"] == b["zona"]
            and cerca(a["precio"], b["precio"], 0.15) and mismos_metros(a, b, 0.10)
            and all(not a[k] or not b[k] or abs(a[k] - b[k]) <= 1 for k in ("habitaciones", "banos")))


def parecidas(a, b):
    """Prueba por ubicación: aquí los datos deben estar en los dos anuncios y coincidir."""
    if not a["precio"] or not b["precio"] or not cerca(a["precio"], b["precio"], 0.05):
        return False
    if not any(a[k] and b[k] for k in ("m2_construccion", "m2_terreno")) or not mismos_metros(a, b, 0.03):
        return False
    if any(a[k] and b[k] and a[k] != b[k] for k in ("habitaciones", "banos")):
        return False
    return compatibles(a, b) and metros(a, b) < 60


def puntos_genericos(con_geo):
    """Ids cuyo punto del mapa no sirve como prueba: a menos de ~60 m hay anuncios del mismo portal que
    dicen estar en varios sectores distintos (centro del municipio o punto por defecto del portal)."""
    celdas = defaultdict(list)
    for p in con_geo:
        celdas[(p["portal"], round(p["lat"] / 0.0005), round(p["lon"] / 0.0005))].append(p)
    malos = set()
    for (portal, y, x), miembros in celdas.items():
        vecinos = [q for dy in (-1, 0, 1) for dx in (-1, 0, 1) for q in celdas.get((portal, y + dy, x + dx), ())]
        sectores = {sin_tilde(q["sector"]).strip() for q in vecinos if q["sector"]}
        if len(sectores) >= SECTORES_PUNTO_GENERICO:
            malos.update(p["id"] for p in miembros)
    return malos


def pares_por_fotos(huellas):
    """{(id, id): cuántas fotos casi idénticas comparten}"""
    por_prefijo = defaultdict(list)  # cubeta por los primeros 4 hex para no comparar todo con todo
    for h in huellas:
        por_prefijo[h["huella"][:4]].append(h)
    coincidencias = defaultdict(int)
    for cubeta in por_prefijo.values():
        for i, x in enumerate(cubeta):
            for y in cubeta[i + 1:]:
                if x["propiedad_id"] != y["propiedad_id"] and distancia(x["huella"], y["huella"]) <= 6:
                    coincidencias[tuple(sorted((x["propiedad_id"], y["propiedad_id"])))] += 1
    return coincidencias


def pares_por_ubicacion(props):
    con_geo = sorted([p for p in props if p["lat"] is not None and p["lon"] is not None], key=lambda p: p["lat"])
    malos = puntos_genericos(con_geo)
    con_geo = [p for p in con_geo if p["id"] not in malos]
    for i, a in enumerate(con_geo):
        for b in con_geo[i + 1:]:
            if b["lat"] - a["lat"] > 0.001:  # ~110 m
                break
            if parecidas(a, b):
                yield a["id"], b["id"]


def formar_grupos(props, huellas):
    """Lista de grupos (cada uno, lista de anuncios). No escribe nada."""
    por_id = {p["id"]: {**p, "zona": zona(p)} for p in props}
    grupo = {i: [i] for i in por_id}  # id -> lista compartida con los de su grupo

    def unir(a, b):
        ga, gb = grupo[a], grupo[b]
        if ga is gb or not all(compatibles(por_id[x], por_id[y]) for x in ga for y in gb):
            return
        ga.extend(gb)
        for x in gb:
            grupo[x] = ga

    fotos = pares_por_fotos([h for h in huellas if h["propiedad_id"] in por_id])
    # Primero las pruebas más fuertes; el id desempata para que el resultado no cambie de una noche a otra.
    for (a, b), n in sorted(fotos.items(), key=lambda x: (-x[1], x[0])):
        if n >= 2:
            unir(a, b)
    for a, b in sorted(tuple(sorted(par)) for par in pares_por_ubicacion(list(por_id.values()))):
        unir(a, b)
    return [[por_id[i] for i in g] for g in {id(g): g for g in grupo.values()}.values()]


def leer(db):
    props = db.filas("""SELECT id, portal, operacion, precio, habitaciones, banos, m2_construccion, m2_terreno,
                               estado, ciudad, sector, lat, lon, primera_vez_visto, grupo_id
                        FROM propiedades WHERE activa = 1""")
    return props, db.filas("SELECT propiedad_id, huella FROM fotos WHERE huella IS NOT NULL")


def id_grupo(miembros):
    return min(miembros, key=lambda p: (p["primera_vez_visto"], p["id"]))["id"]


def agrupar(db=None):
    db = db or DB()
    props, huellas = leer(db)
    grupos = formar_grupos(props, huellas)
    db.commit()
    db.turno(masivo=True)
    for miembros in grupos:
        gid = id_grupo(miembros)
        for m in miembros:
            if m["grupo_id"] != gid:  # solo lo que cambia: antes reescribía los ~18.000 cada noche
                db.ejecutar("UPDATE propiedades SET grupo_id = ? WHERE id = ?", (gid, m["id"]))
    db.commit()
    return {"propiedades": len(props), "grupos": len(grupos),
            "grupos_con_duplicados": sum(len(g) > 1 for g in grupos)}


def simular(db):
    """Muestra qué haría agrupar() ahora mismo, sin cambiar nada en la base."""
    if db.pg:
        db.ejecutar("SET TRANSACTION READ ONLY")
    props, huellas = leer(db)
    grupos = formar_grupos(props, huellas)
    antes = len({p["grupo_id"] or p["id"] for p in props})
    print(f"simulación: {len(props)} anuncios activos; visibles hoy {antes}, visibles después {len(grupos)}")
    print(f"grupos con duplicados: {sum(len(g) > 1 for g in grupos)}; cambian de grupo "
          f"{sum(m['grupo_id'] != id_grupo(g) for g in grupos for m in g)} anuncios")
    for g in sorted(grupos, key=len, reverse=True)[:15]:
        print(f"  {len(g):4} {id_grupo(g)}  zona {g[0]['zona']}, precios {sorted({m['precio'] or 0 for m in g})[:6]}")
    return grupos

_simular = simular
def simular(db):  # TEMPORAL: pares por foto para revisar a mano
    from collections import Counter
    _simular(db)
    props, hs = leer(db)
    ids = {p["id"] for p in props}
    usos = defaultdict(set)
    for h in hs:
        usos[h["huella"]].add(h["propiedad_id"])
    print("HUELLAS", [(h, len(v)) for h, v in sorted(usos.items(), key=lambda x: -len(x[1]))[:25]])
    print("SINHUELLA", dict(Counter(i.split(":")[0] for i in ids - {h["propiedad_id"] for h in hs})))
    par = sorted((a, b, n) for (a, b), n in pares_por_fotos([h for h in hs if h["propiedad_id"] in ids]).items() if n >= 2)
    print("PARES", len(par))
    for i in range(0, min(len(par), 60000), 40):
        print("PAR " + ";".join(f"{a},{b},{n}" for a, b, n in par[i:i + 40]))
