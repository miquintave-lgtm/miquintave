"""Corrida diaria de un portal: altas, bajas, cambios de precio, fichas, fotos e historial."""
import logging
import time
from datetime import datetime, timedelta, timezone

from . import config, fotos
from .db import DB
from .http import Bloqueado, Cliente, EnPausa

log = logging.getLogger("recolectar")

CAMPOS = ["url", "titulo", "descripcion", "operacion", "tipo", "precio", "moneda", "habitaciones",
          "banos", "estacionamientos", "m2_construccion", "m2_terreno", "estado", "ciudad", "sector",
          "direccion", "lat", "lon", "agente", "agente_telefono", "oficina", "caracteristicas",
          "video_url", "fecha_publicacion", "fecha_modificacion", "datos_crudos"]


def ahora():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def dias_desde(iso):
    if not iso:
        return 10 ** 6
    return (datetime.now(timezone.utc) - datetime.fromisoformat(iso)).days


def segundos_hasta(hora_utc):
    """Segundos que faltan para la próxima vez que el reloj UTC marque hora_utc ("HH:MM")."""
    if not hora_utc:
        return 10 ** 9
    h, m = (int(x) for x in hora_utc.split(":"))
    ya = datetime.now(timezone.utc)
    fin = ya.replace(hour=h, minute=m, second=0, microsecond=0)
    if fin <= ya:
        fin += timedelta(days=1)
    return int((fin - ya).total_seconds())


def guardar_ficha(db, pid, portal, id_portal, f, momento):
    vals = []
    for c in CAMPOS:
        v = f.get(c)
        if isinstance(v, dict) and "date" in v:  # fechas tipo {"date": "...", "timezone": ...}
            v = v["date"]
        if isinstance(v, (dict, list)):
            v = db.js(v)
        vals.append(v)
    sets = ", ".join(f"{c} = excluded.{c}" for c in CAMPOS)
    db.ejecutar(
        f"""INSERT INTO propiedades (id, portal, id_portal, {", ".join(CAMPOS)},
                primera_vez_visto, ultima_vez_visto, activa, ficha_leida)
            VALUES (?, ?, ?, {", ".join("?" for _ in CAMPOS)}, ?, ?, 1, ?)
            ON CONFLICT (id) DO UPDATE SET {sets}, ficha_leida = excluded.ficha_leida""",
        [pid, portal, id_portal, *vals, momento, momento, momento],
    )


def descargar_fotos(db, http, almacen, pid, urls, limite=None):
    hechas = 0
    existentes = {r["url_origen"]: r for r in db.filas(
        "SELECT url_origen, archivo FROM fotos WHERE propiedad_id = ?", (pid,))}
    pares = [x if isinstance(x, tuple) else (i, x) for i, x in enumerate(urls)]
    for pos, u in pares:
        if u in existentes and existentes[u]["archivo"]:
            continue
        if limite is not None and hechas >= limite:
            break
        if almacen is None:  # sin almacén: se anota la foto como pendiente y se baja otro día
            info, err = {}, None
        else:
            try:
                info = fotos.procesar(http, almacen, pid, u)
                err = None
            except Exception as e:  # una foto rota no debe parar la corrida
                info, err = {}, str(e)[:300]
                log.warning("Foto %s: %s", u, err)
        db.ejecutar(
            """INSERT INTO fotos (propiedad_id, url_origen, posicion, archivo, ancho, alto, bytes, huella, descargada, error)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT (propiedad_id, url_origen) DO UPDATE SET posicion = excluded.posicion,
                 archivo = excluded.archivo, ancho = excluded.ancho, alto = excluded.alto,
                 bytes = excluded.bytes, huella = excluded.huella, descargada = excluded.descargada,
                 error = excluded.error""",
            (pid, u, pos, info.get("archivo"), info.get("ancho"), info.get("alto"), info.get("bytes"),
             info.get("huella"), ahora() if info else None, err),
        )
        hechas += 1 if info else 0
    return hechas


def quitar_fotos_viejas(db, almacen, pid, urls_actuales):
    """Borra del almacén y de la tabla las fotos que el anuncio ya no trae (o que cambiaron de versión),
    para que el espacio en R2 no crezca cuando un portal cambia sus direcciones de fotos."""
    actuales = set(urls_actuales)
    viejas = [r for r in db.filas("SELECT url_origen, archivo FROM fotos WHERE propiedad_id = ?", (pid,))
              if r["url_origen"] not in actuales]
    if not viejas:
        return 0
    almacen.borrar([r["archivo"] for r in viejas if r["archivo"]])
    for r in viejas:
        db.ejecutar("DELETE FROM fotos WHERE propiedad_id = ? AND url_origen = ?", (pid, r["url_origen"]))
    return len(viejas)


def recortar_fotos(db, almacen):
    """Deja como máximo config.FOTOS_MAX fotos por anuncio: borra de R2 y de la tabla las demás.
    Devuelve (fotos borradas, MB liberados)."""
    filas = db.filas("SELECT propiedad_id, url_origen, archivo, bytes FROM fotos WHERE posicion >= ?",
                     (config.FOTOS_MAX,))
    if not filas:
        return 0, 0.0
    almacen.borrar([f["archivo"] for f in filas if f["archivo"]])
    db.ejecutar("DELETE FROM fotos WHERE posicion >= ?", (config.FOTOS_MAX,))
    db.commit()
    return len(filas), sum(f["bytes"] or 0 for f in filas if f["archivo"]) / 1e6


def limpiar_fotos(db, almacen, portal):
    """Libera espacio: borra las fotos (menos la portada) de anuncios dados de baja hace días.
    Si el anuncio vuelve, las fotos se bajan de nuevo porque quedan sin archivo."""
    filas = db.filas(
        """SELECT f.propiedad_id, f.url_origen, f.archivo, p.fecha_baja FROM fotos f
           JOIN propiedades p ON p.id = f.propiedad_id
           WHERE p.portal = ? AND p.activa = 0 AND f.archivo IS NOT NULL AND f.posicion > 0""",
        (portal,))
    viejas = [f for f in filas if dias_desde(f["fecha_baja"]) >= config.DIAS_GRACIA_FOTOS]
    if not viejas:
        return 0
    almacen.borrar([f["archivo"] for f in viejas])
    for f in viejas:
        db.ejecutar("UPDATE fotos SET archivo = NULL, descargada = NULL, bytes = NULL "
                    "WHERE propiedad_id = ? AND url_origen = ?", (f["propiedad_id"], f["url_origen"]))
    db.commit()
    return len(viejas)


def marcar_vistas(db, pids, momento, hoy):
    """Anota en bloque que estos anuncios siguen en el portal (cuando no hizo falta leer su ficha)."""
    for i in range(0, len(pids), 500):
        lote = pids[i:i + 500]
        ids = ", ".join("?" for _ in lote)
        db.turno(masivo=True)
        db.ejecutar(f"UPDATE propiedades SET ultima_vez_visto = ? WHERE id IN ({ids})", (momento, *lote))
        db.ejecutar(f"""INSERT INTO historial_diario (propiedad_id, fecha, precio, moneda)
                        SELECT id, CAST(? AS TEXT), precio, moneda FROM propiedades WHERE id IN ({ids})
                        ON CONFLICT (propiedad_id, fecha) DO UPDATE SET precio = excluded.precio""", (hoy, *lote))
        db.commit()


def correr(portal, db=None, max_fichas=None, sin_fotos=False):
    db = db or DB()
    http = Cliente(**portal.cliente)
    http_fotos = Cliente(pausa=0.3, agente=portal.cliente.get("agente"))  # las fotos vienen de un CDN, se puede ir más rápido
    almacen = None if sin_fotos else fotos.Almacen()
    inicio = ahora()
    hoy = inicio[:10]
    stats = dict(vistas=0, nuevas=0, bajas=0, fichas=0, fotos=0, errores=0)
    vistos = set()
    completa = True
    t0 = time.monotonic()
    limite = min(config.LIMITE_MINUTOS.get(portal.nombre, 300) * 60, segundos_hasta(config.HORA_FIN_UTC))
    nota_tiempo = None

    sin_leer = 0
    pedidas = 0  # fichas pedidas al portal, se hayan podido leer o no
    tope = config.FICHAS_MAX_CORRIDA.get(portal.nombre)
    solo_marcar = []
    try:
        portal.preparar(db)
        db.commit()
    except EnPausa as e:
        db.conn.rollback()
        log.warning("%s: %s", portal.nombre, e)
        return {**stats, "falla": f"{portal.nombre} {e}"}
    try:
        for res in portal.listar(http):
            sin_tiempo = time.monotonic() - t0 > limite or (tope is not None and pedidas >= tope)
            if sin_tiempo and not portal.listado_de_una_vez:
                completa = False
                nota_tiempo = f"cortada por tiempo ({limite // 60} min o la hora tope {config.HORA_FIN_UTC} UTC); sigue mañana"
                log.warning("%s: %s", portal.nombre, nota_tiempo)
                break
            if not res["zona_ok"]:
                continue
            pid = f"{portal.nombre}:{res['id_portal']}"
            if pid in vistos:
                continue
            vistos.add(pid)
            stats["vistas"] += 1
            db.turno()
            previa = db.fila("SELECT precio, activa, ficha_leida FROM propiedades WHERE id = ?", (pid,))

            if previa and not previa["activa"]:
                db.ejecutar("UPDATE propiedades SET activa = 1, fecha_baja = NULL WHERE id = ?", (pid,))
                db.ejecutar("INSERT INTO eventos VALUES (?, ?, 'reaparecio', NULL)", (pid, inicio))
            if previa and res.get("precio") and previa["precio"] and abs(res["precio"] - previa["precio"]) > 0.5:
                db.ejecutar("INSERT INTO eventos VALUES (?, ?, 'cambio_precio', ?)",
                            (pid, inicio, db.js({"antes": previa["precio"], "ahora": res["precio"]})))
                db.ejecutar("UPDATE propiedades SET precio = ? WHERE id = ?", (res["precio"], pid))

            refrescar = config.REFRESCAR_FICHA_DIAS_PORTAL.get(portal.nombre, config.REFRESCAR_FICHA_DIAS)
            releer = config.RELEER_FICHAS_ANTES_DE.get(portal.nombre)
            necesita_ficha = (not previa or dias_desde(previa["ficha_leida"]) >= refrescar
                              or bool(releer and (previa["ficha_leida"] or "") < releer))
            dias_pub = res.get("dias_publicada")
            if portal.listado_de_una_vez and previa and previa["activa"] and (sin_tiempo or not necesita_ficha):
                sin_leer += 1 if necesita_ficha else 0
                solo_marcar.append(pid)
                db.commit()
                continue
            if necesita_ficha and sin_tiempo:
                sin_leer += 1
                if not previa:
                    continue  # nueva: se lee mañana
            elif necesita_ficha and (max_fichas is None or stats["fichas"] < max_fichas):
                pedidas += 1
                db.commit()  # sin transacción abierta mientras se espera al portal
                try:
                    f = portal.ficha(http, res)
                except Bloqueado:
                    raise  # el portal nos cortó: se para aquí, sin insistir con más fichas
                except Exception as e:
                    log.exception("Ficha %s", res["url"])
                    stats["errores"] += 1
                    f = None
                db.turno()
                if f:
                    try:
                        guardar_ficha(db, pid, portal.nombre, res["id_portal"], f, inicio)
                    except Exception:
                        log.exception("No se pudo guardar %s", pid)
                        db.conn.rollback()
                        stats["errores"] += 1
                        continue
                    stats["fichas"] += 1
                    dias_pub = f.get("dias_publicada", dias_pub)
                    # Si el listado no trae precio, el cambio se nota al leer la ficha.
                    if (previa and not res.get("precio") and f.get("precio") and previa["precio"]
                            and abs(f["precio"] - previa["precio"]) > 0.5):
                        db.ejecutar("INSERT INTO eventos VALUES (?, ?, 'cambio_precio', ?)",
                                    (pid, inicio, db.js({"antes": previa["precio"], "ahora": f["precio"]})))
                    if not previa:
                        stats["nuevas"] += 1
                        db.ejecutar("INSERT INTO eventos VALUES (?, ?, 'nueva', NULL)", (pid, inicio))
                    urls = (f.get("fotos") or [])[:config.FOTOS_MAX]
                    stats["fotos"] += descargar_fotos(db, http_fotos, almacen, pid, urls)
                    if almacen is not None and urls:
                        quitar_fotos_viejas(db, almacen, pid, urls)
                elif not previa:
                    continue  # no pudimos leerla y no la conocíamos: se intenta mañana

            db.ejecutar("UPDATE propiedades SET ultima_vez_visto = ? WHERE id = ?", (inicio, pid))
            fila = db.fila("SELECT precio, moneda FROM propiedades WHERE id = ?", (pid,))
            if fila:
                db.ejecutar(
                    """INSERT INTO historial_diario (propiedad_id, fecha, precio, moneda, vistas, dias_publicada)
                       VALUES (?, ?, ?, ?, ?, ?)
                       ON CONFLICT (propiedad_id, fecha) DO UPDATE SET precio = excluded.precio,
                         vistas = excluded.vistas, dias_publicada = excluded.dias_publicada""",
                    (pid, hoy, fila["precio"], fila["moneda"], res.get("vistas"), dias_pub),
                )
            db.commit()
        marcar_vistas(db, solo_marcar, inicio, hoy)
    except Bloqueado as e:
        log.error("%s bloqueado: %s", portal.nombre, e)
        completa = False
        nota_tiempo = f"bloqueado por el portal ({e})"[:300]
        stats["errores"] += 1
        db.conn.rollback()
    except Exception:
        log.exception("La corrida de %s se cortó", portal.nombre)
        completa = False
        stats["errores"] += 1
        db.conn.rollback()

    # Fotos pendientes (anotadas sin almacén o que fallaron antes): se intentan ahora.
    if almacen and completa:
        pendientes = db.filas(
            """SELECT f.propiedad_id, f.url_origen, f.posicion FROM fotos f JOIN propiedades p ON p.id = f.propiedad_id
               WHERE p.portal = ? AND p.activa = 1 AND f.archivo IS NULL AND f.posicion < ?
               ORDER BY f.propiedad_id, f.posicion""",
            (portal.nombre, config.FOTOS_MAX))
        por_prop = {}
        for r in pendientes:
            por_prop.setdefault(r["propiedad_id"], []).append((r["posicion"], r["url_origen"]))
        for pid, urls in por_prop.items():
            if max_fichas is not None or time.monotonic() - t0 > limite:
                break
            try:
                db.turno()
                stats["fotos"] += descargar_fotos(db, http_fotos, almacen, pid, urls)
                db.commit()
            except Exception:
                log.exception("Fotos pendientes de %s", pid)
                db.conn.rollback()

    # Bajas: solo si el listado se recorrió entero y vimos una cantidad razonable.
    db.commit()
    db.turno(masivo=True)
    activas = db.filas("SELECT id FROM propiedades WHERE portal = ? AND activa = 1", (portal.nombre,))
    previas = len(activas)
    faltan = [a["id"] for a in activas if a["id"] not in vistos]
    nota = nota_tiempo
    if max_fichas is not None:
        nota = "prueba con límite de fichas: no se calculan bajas"
    elif completa and previas and len(vistos) >= portal.min_cobertura * previas:
        for pid in faltan:
            db.ejecutar("UPDATE propiedades SET activa = 0, fecha_baja = ? WHERE id = ?", (inicio, pid))
            db.ejecutar("INSERT INTO eventos VALUES (?, ?, 'eliminada', NULL)", (pid, inicio))
        stats["bajas"] = len(faltan)
    elif faltan and not nota:
        nota = f"no se marcaron {len(faltan)} bajas: corrida incompleta o con muy pocas propiedades"

    if sin_leer:
        nota = "; ".join(x for x in (nota, f"{sin_leer} fichas quedaron para mañana") if x)

    db.commit()
    db.turno(masivo=True)
    if almacen is not None and max_fichas is None:
        try:
            n = limpiar_fotos(db, almacen, portal.nombre)
            if n:
                log.info("%s: %d fotos de anuncios dados de baja borradas", portal.nombre, n)
        except Exception:
            log.exception("Limpieza de fotos de %s", portal.nombre)
            db.conn.rollback()

    db.ejecutar("INSERT INTO corridas VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (portal.nombre, inicio, ahora(), stats["vistas"], stats["nuevas"], stats["bajas"],
                 stats["fichas"], stats["fotos"], stats["errores"], int(completa), nota))
    db.commit()
    log.info("%s listo: %s %s", portal.nombre, stats, nota or "")

    # Motivo por el que la corrida debe salir como falla en GitHub Actions (None = salió bien).
    # Del 21 al 23 dic 2026 Rent-A-House se cortó en Lara y GitHub la marcó como exitosa.
    falla = None
    if not completa:
        falla = nota_tiempo or "el portal dejó de responder o hubo un error a mitad del listado"
    elif max_fichas is None and len(vistos) < portal.min_cobertura * previas:
        falla = "el listado terminó con muy pocos anuncios"
    if falla:
        falla = f"{portal.nombre} incompleto: {falla} (vistos {len(vistos)}, activos antes {previas})"
    return {**stats, "falla": falla}
