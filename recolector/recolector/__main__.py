"""Uso:
  python -m recolector                     # corre todos los portales, agrupa duplicados y muestra resumen
  python -m recolector --portal rentahouse # solo un portal
  python -m recolector --prueba 5          # prueba rápida: máximo 5 fichas por portal
  python -m recolector --resumen           # solo muestra el resumen
"""
import argparse
import logging

from . import duplicados, recolectar
from .db import DB
from .portales import PORTALES


def resumen(db):
    print("\n=== Resumen ===")
    for r in db.filas("""SELECT portal, COUNT(*) AS total, SUM(activa) AS activas
                         FROM propiedades GROUP BY portal"""):
        print(f"{r['portal']:12} activas {r['activas']:5}  histórico {r['total']:5}")
    f = db.fila("SELECT COUNT(*) AS n, SUM(bytes) AS b FROM fotos WHERE archivo IS NOT NULL")
    print(f"fotos guardadas: {f['n']}  ({(f['b'] or 0) / 1e6:.1f} MB en WebP)")
    c = db.fila("""SELECT COUNT(*) AS anuncios,
                          COUNT(NULLIF(TRIM(agente), '')) AS con_nombre,
                          COUNT(DISTINCT NULLIF(TRIM(agente), '')) AS nombres,
                          COUNT(NULLIF(TRIM(agente_telefono), '')) AS con_tel,
                          COUNT(DISTINCT NULLIF(TRIM(agente_telefono), '')) AS telefonos,
                          COUNT(DISTINCT NULLIF(TRIM(oficina), '')) AS oficinas
                   FROM propiedades WHERE activa = 1""")
    print(f"contactos (anuncios activos {c['anuncios']}): con nombre de agente {c['con_nombre']}, "
          f"agentes distintos {c['nombres']}, con teléfono {c['con_tel']}, teléfonos distintos "
          f"{c['telefonos']}, oficinas distintas {c['oficinas']}, correos 0 (no se recolectan)")
    for r in db.filas("""SELECT portal, COUNT(DISTINCT NULLIF(TRIM(agente), '')) AS nombres,
                                COUNT(DISTINCT NULLIF(TRIM(agente_telefono), '')) AS telefonos
                         FROM propiedades WHERE activa = 1 GROUP BY portal"""):
        print(f"  {r['portal']:12} agentes {r['nombres']}  teléfonos {r['telefonos']}")
    print("activas por ciudad (como en la página):")
    import re
    reglas = [("Acarigua", "portuguesa|acarigua|araure"), ("Valencia", "carabobo|valencia|naguanagua|san diego"),
              ("Maracaibo", "zulia|maracaibo"), ("Maracay", "aragua|maracay|turmero"),
              ("Caracas", "distrito|caracas|chacao|baruta|hatillo|petare"),
              ("Miranda", "miranda|los teques|guarenas|guatire|higuerote|carrizal|san antonio de los altos")]
    cuenta = {}
    for r in db.filas("""SELECT estado, ciudad, COUNT(*) AS n FROM propiedades
                         WHERE activa = 1 GROUP BY estado, ciudad"""):
        t = f"{r['estado'] or ''} {r['ciudad'] or ''}".lower()
        c = next((nombre for nombre, rx in reglas if re.search(rx, t)), "Barquisimeto")
        cuenta[c] = cuenta.get(c, 0) + r["n"]
    for c, n in sorted(cuenta.items(), key=lambda x: -x[1]):
        print(f"  {c:14} {n}")
    try:
        v = db.fila("""SELECT COUNT(*) AS n, COUNT(DISTINCT visitante) AS personas,
                              COUNT(DISTINCT propiedad_id) AS fichas FROM visitas""")
        print(f"visitas a fichas: {v['n']}  visitantes distintos {v['personas']}  propiedades vistas {v['fichas']}")
        for r in db.filas("""SELECT SUBSTR(fecha, 1, 10) AS d, COUNT(*) AS n, COUNT(DISTINCT visitante) AS p
                             FROM visitas GROUP BY SUBSTR(fecha, 1, 10) ORDER BY d"""):
            print(f"  {r['d']}: {r['n']} visitas, {r['p']} visitantes")
        for r in db.filas("SELECT origen, dispositivo, COUNT(*) AS n FROM visitas GROUP BY origen, dispositivo ORDER BY n DESC"):
            print(f"  origen {r['origen']} / {r['dispositivo']}: {r['n']}")
    except Exception as e:
        print("visitas: no se pudo leer", e)
    print("últimos eventos:")
    for e in db.filas("SELECT tipo, COUNT(*) AS n FROM eventos WHERE fecha >= ? GROUP BY tipo",
                      (recolectar.ahora()[:10],)):
        print(f"  hoy {e['tipo']}: {e['n']}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--portal", choices=list(PORTALES))
    ap.add_argument("--prueba", type=int, help="máximo de fichas por portal (no calcula bajas)")
    ap.add_argument("--sin-fotos", action="store_true")
    ap.add_argument("--resumen", action="store_true")
    ap.add_argument("--recortar-fotos", action="store_true",
                    help="solo deja máximo FOTOS_MAX fotos por anuncio (borra el resto de R2) y muestra el resumen")
    a = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    db = DB()
    if not a.resumen and not a.sin_fotos:
        from . import fotos as _fotos
        n, mb = recolectar.recortar_fotos(db, _fotos.Almacen())
        print(f"fotos recortadas (más de {recolectar.config.FOTOS_MAX} por anuncio): {n}, liberados {mb:.1f} MB")
    if a.recortar_fotos:
        a.resumen = True
    if not a.resumen:
        for nombre, portal in PORTALES.items():
            if a.portal and nombre != a.portal:
                continue
            recolectar.correr(portal, db, max_fichas=a.prueba, sin_fotos=a.sin_fotos)
        print("duplicados:", duplicados.agrupar(db))
    resumen(db)


if __name__ == "__main__":
    main()
