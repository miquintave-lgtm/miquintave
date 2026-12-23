"""Ciudad en la que la página muestra cada anuncio (igual que ciudadDe() en web/index.html).

Desde el 19 dic 2026 la página baja solo la ciudad elegida (antes bajaba los ~18.000 anuncios y
tardaba ~20 s). Para eso el cierre guarda la ciudad en propiedades.ciudad_web y la foto de portada
en propiedades.portada; y el "Estilo" (para las categorías) en propiedades.estilo.
"""
import json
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
    db.commit()
    db.turno(masivo=True)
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
    # Estilo: solo los que aún no lo tienen ('' = sin estilo), para no releer todo cada noche.
    estilos = []
    for r in db.filas("SELECT id, caracteristicas FROM propiedades WHERE activa = 1 AND estilo IS NULL"):
        try:
            c = json.loads(r["caracteristicas"] or "{}")
        except ValueError:
            c = {}
        estilos.append((r["id"], str(c.get("Estilo") or "")[:60] if isinstance(c, dict) else ""))
    if estilos:
        db.ejecutar("""UPDATE propiedades p SET estilo = v.s FROM unnest(?::text[], ?::text[]) AS v(id, s)
                       WHERE p.id = v.id""", ([e[0] for e in estilos], [e[1] for e in estilos]))
    db.commit()
    return n_ciudad, n_portada, len(estilos)
