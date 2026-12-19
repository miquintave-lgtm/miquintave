"""Ciudad en la que la página muestra cada anuncio (igual que ciudadDe() en web/index.html).

Desde el 19 dic 2026 la página baja solo la ciudad elegida (antes bajaba los ~18.000 anuncios y
tardaba ~20 s). Para eso el cierre guarda la ciudad en propiedades.ciudad_web y la foto de portada
en propiedades.portada.
"""
import re
import unicodedata

# Igual que ESTADOS_NUEVOS en web/index.html: primero por estado, al final por nombre de ciudad.
NUEVOS = [("Margarita", "nueva esparta|margarita", "porlamar|pampatar|juan griego|la asuncion"),
          ("Falcón", "falcon", r"punto fijo|coro\b|tucacas|chichiriviche"),
          ("Anzoátegui", "anzoategui", "lecheria|puerto la cruz|barcelona|el tigre"),
          ("Táchira", "tachira", "san cristobal"), ("Mérida", "merida", "merida"),
          ("Yaracuy", "yaracuy", "san felipe"),
          ("La Guaira", "la guaira|vargas", "catia la mar|macuto|caraballeda|naiguata"),
          ("Monagas", "monagas", "maturin"), ("Trujillo", "trujillo", "valera"),
          ("Barinas", "barinas", "barinas"), ("Sucre", "sucre", "cumana|carupano"),
          ("Bolívar", "bolivar", "puerto ordaz|ciudad guayana|ciudad bolivar|san felix"),
          ("Guárico", "guarico", "san juan de los morros|calabozo|valle de la pascua"),
          ("Cojedes", "cojedes", "san carlos|tinaquillo"), ("Apure", "apure", "san fernando de apure")]
REGLAS = [("Acarigua", "portuguesa|acarigua|araure"), ("Valencia", "carabobo|valencia|naguanagua|san diego"),
          ("Maracaibo", "zulia|maracaibo"), ("Maracay", "aragua|maracay|turmero"),
          ("Caracas", "distrito|caracas|chacao|baruta|hatillo|petare"),
          ("Miranda", "miranda|los teques|guarenas|guatire|higuerote|carrizal|san antonio de los altos")]


def sin_tilde(x):
    return "".join(ch for ch in unicodedata.normalize("NFD", (x or "").lower()) if unicodedata.category(ch) != "Mn")


def ciudad_web(estado, ciudad):
    t = f"{estado or ''} {ciudad or ''}".lower()
    est = sin_tilde(estado)
    return (next((n for n, rx, _ in NUEVOS if est and re.search(rx, est)), None)
            or next((nombre for nombre, rx in REGLAS if re.search(rx, t)), None)
            or next((n for n, _, rx in NUEVOS if re.search(rx, sin_tilde(t))), "Barquisimeto"))


def actualizar(db):
    """Llena ciudad_web y portada de los anuncios activos (solo Supabase). Devuelve cuántos cambió."""
    if not db.pg:
        return 0, 0
    pares = db.filas("SELECT DISTINCT COALESCE(estado, '') AS e, COALESCE(ciudad, '') AS c "
                     "FROM propiedades WHERE activa = 1")
    es = [r["e"] for r in pares]
    cs = [r["c"] for r in pares]
    ws = [ciudad_web(r["e"], r["c"]) for r in pares]
    n_ciudad = db.ejecutar("""UPDATE propiedades p SET ciudad_web = v.w
                              FROM unnest(?::text[], ?::text[], ?::text[]) AS v(e, c, w)
                              WHERE p.activa = 1 AND COALESCE(p.estado, '') = v.e
                                AND COALESCE(p.ciudad, '') = v.c AND p.ciudad_web IS DISTINCT FROM v.w""",
                           (es, cs, ws)).rowcount
    n_portada = db.ejecutar("""UPDATE propiedades p SET portada = f.archivo FROM fotos f
                               WHERE f.propiedad_id = p.id AND f.posicion = 0 AND f.archivo IS NOT NULL
                                 AND p.activa = 1 AND p.portada IS DISTINCT FROM f.archivo""").rowcount
    db.commit()
    return n_ciudad, n_portada
