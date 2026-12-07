-- Solo Postgres (Supabase): permisos para que la página web lea con la clave pública (publishable/anon).
-- Se puede leer: propiedades activas (sin teléfono del agente ni datos crudos) y sus fotos ya guardadas.
-- Se puede escribir: solo nuevas filas en visitas (contador de la web).
ALTER TABLE propiedades ENABLE ROW LEVEL SECURITY;
ALTER TABLE fotos ENABLE ROW LEVEL SECURITY;
ALTER TABLE visitas ENABLE ROW LEVEL SECURITY;
ALTER TABLE historial_diario ENABLE ROW LEVEL SECURITY;
ALTER TABLE eventos ENABLE ROW LEVEL SECURITY;
ALTER TABLE corridas ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS lectura_publica ON propiedades;
CREATE POLICY lectura_publica ON propiedades FOR SELECT TO anon, authenticated USING (activa = 1);
DROP POLICY IF EXISTS lectura_publica ON fotos;
CREATE POLICY lectura_publica ON fotos FOR SELECT TO anon, authenticated USING (archivo IS NOT NULL);
DROP POLICY IF EXISTS registrar_visita ON visitas;
CREATE POLICY registrar_visita ON visitas FOR INSERT TO anon, authenticated WITH CHECK (true);

REVOKE ALL ON propiedades, fotos, visitas, historial_diario, eventos, corridas FROM anon, authenticated;
GRANT SELECT (id, portal, url, titulo, descripcion, operacion, tipo, precio, moneda, habitaciones, banos,
              estacionamientos, m2_construccion, m2_terreno, estado, ciudad, sector, direccion, lat, lon,
              oficina, caracteristicas, video_url, fecha_publicacion, primera_vez_visto, activa, grupo_id)
  ON propiedades TO anon, authenticated;
GRANT SELECT (propiedad_id, posicion, archivo, ancho, alto) ON fotos TO anon, authenticated;
GRANT INSERT ON visitas TO anon, authenticated
;

-- Historial de precio en la ficha (4 dic 2026): la web puede leer los eventos de altas y cambios de precio.
DROP POLICY IF EXISTS lectura_publica ON eventos;
CREATE POLICY lectura_publica ON eventos FOR SELECT TO anon, authenticated USING (tipo IN ('nueva', 'reaparecio', 'cambio_precio'));
GRANT SELECT (propiedad_id, fecha, tipo, detalle) ON eventos TO anon, authenticated

;

-- Contador ampliado (7 dic 2026, pedido de Alberto): también cuenta inicio y búsquedas.
ALTER TABLE visitas ADD COLUMN IF NOT EXISTS pagina TEXT;
ALTER TABLE visitas ADD COLUMN IF NOT EXISTS ciudad TEXT;
ALTER TABLE visitas ADD COLUMN IF NOT EXISTS busqueda TEXT
