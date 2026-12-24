"""Uso:
  python -m recolector                     # corre todos los portales, agrupa duplicados y muestra resumen
  python -m recolector --portal rentahouse # solo un portal
  python -m recolector --prueba 5          # prueba rápida: máximo 5 fichas por portal
  python -m recolector --resumen           # solo muestra el resumen
  python -m recolector --cierre            # recorta fotos, agrupa duplicados y muestra el resumen (sin recolectar)
  python -m recolector --simular-duplicados  # muestra cómo quedarían los duplicados, sin cambiar nada
Con --portal solo se recolecta ese portal (sin duplicados ni resumen): así GitHub Actions corre
cada portal en paralelo y al final un trabajo de cierre hace lo demás.
"""
import argparse
import logging
import sys

from . import ciudades, duplicados, recolectar
from .db import DB
from .portales import PORTALES


def resumen(db):
    if db.pg:  # la página baja solo la ciudad elegida: necesita ciudad_web y portada al día
        print("página (ciudad_web, portada, estilo) actualizadas:", ciudades.actualizar(db))
    print("\n=== Resumen ===")
    for r in db.filas("""SELECT portal, COUNT(*) AS total, SUM(activa) AS activas
                         FROM propiedades GROUP BY portal"""):
        print(f"{r['portal']:12} activas {r['activas']:5}  histórico {r['total']:5}")
    f = db.fila("SELECT COUNT(*) AS n, SUM(bytes) AS b FROM fotos WHERE archivo IS NOT NULL")
    print(f"fotos guardadas: {f['n']}  ({(f['b'] or 0) / 1e6:.1f} MB en WebP)")
    if db.pg:  # espacio en Supabase: el plan gratis llega a 500 MB
        t = db.fila("SELECT pg_database_size(current_database()) AS b")
        print(f"base de datos Supabase: {t['b'] / 1e6:.0f} MB de 500 MB del plan gratis")
        for r in db.filas("""SELECT relname AS tabla, pg_total_relation_size(relid) AS b
                             FROM pg_statio_user_tables ORDER BY 2 DESC LIMIT 6"""):
            print(f"  {r['tabla']:14} {r['b'] / 1e6:6.0f} MB")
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
    cuenta = {}
    for r in db.filas("""SELECT estado, ciudad, COUNT(*) AS n FROM propiedades
                         WHERE activa = 1 GROUP BY estado, ciudad"""):
        c = ciudades.ciudad_web(r["estado"], r["ciudad"])
        cuenta[c] = cuenta.get(c, 0) + r["n"]
    for c, n in sorted(cuenta.items(), key=lambda x: -x[1]):
        print(f"  {c:14} {n}")
    try:
        v = db.fila("""SELECT COUNT(*) AS n, COUNT(DISTINCT visitante) AS personas,
                              COUNT(DISTINCT NULLIF(propiedad_id, '')) AS fichas FROM visitas""")
        print(f"visitas (contador propio): {v['n']}  visitantes distintos {v['personas']}  propiedades vistas {v['fichas']}")
        for r in db.filas("""SELECT COALESCE(pagina, 'propiedad') AS pg, COUNT(*) AS n, COUNT(DISTINCT visitante) AS p
                             FROM visitas GROUP BY COALESCE(pagina, 'propiedad') ORDER BY n DESC"""):
            print(f"  {r['pg']}: {r['n']} visitas, {r['p']} visitantes")
        for r in db.filas("""SELECT ciudad, COUNT(*) AS n FROM visitas WHERE pagina = 'resultados'
                             GROUP BY ciudad ORDER BY n DESC LIMIT 10"""):
            print(f"  búsquedas en {r['ciudad']}: {r['n']}")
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


def terminar(corridas):
    """Sale con error si algún portal quedó incompleto, para que GitHub Actions lo marque como falla.
    Lo ya leído queda guardado y el trabajo de cierre corre igual."""
    fallas = [c["falla"] for c in corridas if c["falla"]]
    for f in fallas:
        print(f"::error title=Corrida incompleta::{f}")
    if fallas:
        sys.exit(1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--portal", choices=list(PORTALES))
    ap.add_argument("--prueba", type=int, help="máximo de fichas por portal (no calcula bajas)")
    ap.add_argument("--sin-fotos", action="store_true")
    ap.add_argument("--resumen", action="store_true")
    ap.add_argument("--preparar", action="store_true",
                    help="solo crea tablas, índices y permisos (GitHub Actions lo corre antes de los portales)")
    ap.add_argument("--cierre", action="store_true",
                    help="no recolecta: recorta fotos, agrupa duplicados y muestra el resumen")
    ap.add_argument("--recortar-fotos", action="store_true",
                    help="solo deja máximo FOTOS_MAX fotos por anuncio (borra el resto de R2) y muestra el resumen")
    ap.add_argument("--simular-duplicados", action="store_true",
                    help="muestra cuántos anuncios se verían al reagrupar duplicados (no cambia nada en la base)")
    a = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    if a.simular_duplicados:
        duplicados.simular(DB(crear=False))
        return
    solo_portal = bool(a.portal and not (a.resumen or a.recortar_fotos or a.cierre or a.preparar))
    # Los portales corren en paralelo: si uno cambia permisos (ALTER/POLICY) mientras el otro escribe,
    # Postgres corta uno por "deadlock" (6 y 7 dic 2026). Por eso solo --preparar crea tablas y permisos.
    db = DB(crear=not solo_portal)
    if a.preparar:
        print("tablas, índices y permisos listos")
        return
    if a.cierre:  # trabajo final de GitHub Actions, después de los portales
        if not a.sin_fotos:
            from . import fotos as _fotos
            n, mb = recolectar.recortar_fotos(db, _fotos.Almacen())
            print(f"fotos recortadas (más de {recolectar.config.FOTOS_MAX} por anuncio): {n}, liberados {mb:.1f} MB")
        print("duplicados:", duplicados.agrupar(db))
        resumen(db)
        return
    if solo_portal:  # un solo portal: el cierre va aparte
        terminar([recolectar.correr(PORTALES[a.portal], db, max_fichas=a.prueba, sin_fotos=a.sin_fotos)])
        return
    if not a.resumen and not a.sin_fotos:
        from . import fotos as _fotos
        n, mb = recolectar.recortar_fotos(db, _fotos.Almacen())
        print(f"fotos recortadas (más de {recolectar.config.FOTOS_MAX} por anuncio): {n}, liberados {mb:.1f} MB")
    if a.recortar_fotos:
        a.resumen = True
    corridas = []
    if not a.resumen:
        for nombre, portal in PORTALES.items():
            if a.portal and nombre != a.portal:
                continue
            corridas.append(recolectar.correr(portal, db, max_fichas=a.prueba, sin_fotos=a.sin_fotos))
        print("duplicados:", duplicados.agrupar(db))
    resumen(db)
    terminar(corridas)


if __name__ == "__main__":
    main()
