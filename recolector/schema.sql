-- Esquema compatible con SQLite y Postgres (Supabase). Fechas en texto ISO (UTC).

CREATE TABLE IF NOT EXISTS propiedades (
    id               TEXT PRIMARY KEY,      -- portal:id_en_portal, p. ej. rentahouse:27-8988
    portal           TEXT NOT NULL,
    id_portal        TEXT NOT NULL,
    url              TEXT,
    titulo           TEXT,
    descripcion      TEXT,
    operacion        TEXT,                  -- venta | alquiler
    tipo             TEXT,                  -- casa, apartamento, terreno, local...
    precio           REAL,
    moneda           TEXT,
    habitaciones     REAL,
    banos            REAL,
    estacionamientos REAL,
    m2_construccion  REAL,
    m2_terreno       REAL,
    estado           TEXT,
    ciudad           TEXT,
    sector           TEXT,
    direccion        TEXT,
    lat              REAL,
    lon              REAL,
    agente           TEXT,
    agente_telefono  TEXT,
    oficina          TEXT,
    caracteristicas  TEXT,                  -- JSON con todo lo extra (pozo, planta, tanque...)
    video_url        TEXT,
    fecha_publicacion TEXT,                 -- según el portal
    fecha_modificacion TEXT,                -- según el portal
    primera_vez_visto TEXT NOT NULL,        -- nuestro registro
    ultima_vez_visto  TEXT NOT NULL,
    fecha_baja        TEXT,                 -- cuando desapareció del portal (NULL si sigue activa)
    activa            INTEGER NOT NULL DEFAULT 1,
    ficha_leida       TEXT,                 -- última vez que se leyó la ficha completa
    grupo_id          TEXT,                 -- misma propiedad en varios portales comparte grupo_id
    datos_crudos      TEXT                  -- JSON original del portal, por si luego hace falta algo
);

CREATE INDEX IF NOT EXISTS idx_prop_portal ON propiedades (portal, activa);
CREATE INDEX IF NOT EXISTS idx_prop_grupo ON propiedades (grupo_id);
-- La página pide las activas ordenadas por primera_vez_visto, de 1.000 en 1.000 (6 dic 2026: sin índice
-- Supabase cortaba la consulta por tiempo al pasar de ~11.000 activas).
CREATE INDEX IF NOT EXISTS idx_prop_web ON propiedades (primera_vez_visto DESC) WHERE activa = 1;

CREATE TABLE IF NOT EXISTS fotos (
    propiedad_id  TEXT NOT NULL,
    url_origen    TEXT NOT NULL,
    posicion      INTEGER,
    archivo       TEXT,                     -- clave en R2 o ruta local del .webp
    ancho         INTEGER,
    alto          INTEGER,
    bytes         INTEGER,
    huella        TEXT,                     -- dHash de 64 bits para detectar fotos repetidas entre portales
    descargada    TEXT,
    error         TEXT,
    PRIMARY KEY (propiedad_id, url_origen)
);

CREATE INDEX IF NOT EXISTS idx_fotos_huella ON fotos (huella);
CREATE INDEX IF NOT EXISTS idx_fotos_portada ON fotos (propiedad_id) WHERE posicion = 0;  -- portadas para la página

-- Una fila por propiedad y día: así se ve la historia (vistas, precio, días publicada).
CREATE TABLE IF NOT EXISTS historial_diario (
    propiedad_id  TEXT NOT NULL,
    fecha         TEXT NOT NULL,            -- AAAA-MM-DD
    precio        REAL,
    moneda        TEXT,
    vistas        INTEGER,                  -- contador del portal, si lo muestra (NULL si no)
    dias_publicada INTEGER,
    PRIMARY KEY (propiedad_id, fecha)
);

-- Eventos: nueva, eliminada, reaparecio, cambio_precio
CREATE TABLE IF NOT EXISTS eventos (
    propiedad_id  TEXT NOT NULL,
    fecha         TEXT NOT NULL,
    tipo          TEXT NOT NULL,
    detalle       TEXT
);

CREATE INDEX IF NOT EXISTS idx_eventos_fecha ON eventos (fecha);

CREATE TABLE IF NOT EXISTS corridas (
    portal        TEXT NOT NULL,
    inicio        TEXT NOT NULL,
    fin           TEXT,
    vistas_en_listado INTEGER,
    nuevas        INTEGER,
    bajas         INTEGER,
    fichas_leidas INTEGER,
    fotos_nuevas  INTEGER,
    errores       INTEGER,
    completa      INTEGER,
    nota          TEXT
)
;

-- Visitas a NUESTRA página (Mi QuintaVe): una fila por ficha abierta, por entrada al inicio y por búsqueda
-- (propiedad_id vacío cuando no es una ficha).
-- La página web la llena, el recolector no la toca.
CREATE TABLE IF NOT EXISTS visitas (
    propiedad_id  TEXT NOT NULL,            -- id de la propiedad (o su grupo_id)
    fecha         TEXT NOT NULL,            -- fecha y hora ISO
    visitante     TEXT,                     -- identificador anónimo (cookie), sin datos personales
    origen        TEXT,                     -- google, instagram, whatsapp, directo...
    dispositivo   TEXT,                     -- movil | computadora
    pagina        TEXT,                     -- propiedad | inicio | resultados (desde 7 dic 2026)
    ciudad        TEXT,                     -- ciudad vista en resultados o de la propiedad
    busqueda      TEXT                      -- texto buscado en resultados, si hubo
);

CREATE INDEX IF NOT EXISTS idx_visitas_prop ON visitas (propiedad_id, fecha)
