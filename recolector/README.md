# Recolector Mi QuintaVe

Programa normal en Python (sin IA) que todos los días recorre los portales inmobiliarios,
guarda los datos y TODAS las fotos de las propiedades de Barquisimeto/Cabudare y Acarigua/Araure,
y registra qué propiedades aparecen, desaparecen o cambian de precio.

## Portales incluidos

| Portal | Cómo se lee | Propiedades en la zona (28 nov 2026) | Contador de vistas |
|---|---|---|---|
| Rent-A-House (rentahouse.com.ve) | Índice público (sitemap) + JSON-LD de cada ficha, 15 s entre páginas (su robots.txt pide 10), máximo 700 al día, en `rentahouse.yml` | Lara 1.416 y Portuguesa 244 en total (se filtran ciudades) | No lo muestra |
| CENTURY 21 Venezuela (century21.com.ve) | JSON incrustado en la página | Lara 43, Portuguesa 0 | No lo muestra (sí "días publicada") |
| MercadoLibre / TuInmueble | Bloqueado: pide verificación de cuenta y su API exige permiso | — | — |
| ConLaLlave | Ya no existe (redirige a Bumerán) | — | — |

Para añadir otro portal: crear `recolector/portales/<nombre>.py` con `listar()` y `ficha()` y registrarlo en
`recolector/portales/__init__.py`.

## Qué guarda

- `propiedades`: todos los datos (precio, m², habitaciones, baños, puestos, sector, coordenadas, agente,
  oficina, servicios como pozo o planta eléctrica, descripción, JSON original), más
  `primera_vez_visto`, `ultima_vez_visto`, `fecha_baja`, `activa`.
- `fotos`: cada foto convertida a WebP (máx. 1.600 px, calidad 70) en disco o en Cloudflare R2, con su huella
  para detectar fotos repetidas.
- `historial_diario`: una fila por propiedad y día (precio, vistas si el portal las da, días publicada).
- `eventos`: `nueva`, `eliminada`, `reaparecio`, `cambio_precio`.
- `corridas`: resumen de cada ejecución.
- `grupo_id`: la misma casa publicada en varios portales comparte grupo (por fotos iguales o
  misma ubicación, siempre que operación, zona, precio, metros, habitaciones y baños no se contradigan entre
  ningún par del grupo). La página muestra un solo anuncio por grupo.

Protección: si un día el portal falla y vemos menos del 70 % de lo habitual, no se marcan bajas.
Si un portal queda incompleto (se corta, llega a la hora tope o trae menos de ese 70 %), su trabajo sale como falla en
GitHub Actions con el motivo; lo ya leído queda guardado y el cierre corre igual.

## Cómo correrlo

```bash
pip install -r requirements.txt
python -m recolector --prueba 3     # prueba corta: 3 fichas por portal
python -m recolector                # corrida completa (la primera tarda horas por las fotos)
python -m recolector --resumen
python -m recolector --portal century21   # solo un portal (sin duplicados ni resumen)
python -m recolector --cierre             # recorta fotos, agrupa duplicados y muestra el resumen
python -m recolector --simular-duplicados # cuántos anuncios se verían al reagrupar; no cambia nada
```

Sin configurar nada guarda todo en `datos/quintave.db` (SQLite) y `datos/fotos/`.
Con estas variables usa la nube:

- `DATABASE_URL`: cadena de conexión de Supabase (Project Settings → Database → Connection string, modo "Session").
- `R2_ACCOUNT_ID`, `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY`, `R2_BUCKET`: Cloudflare R2.

La corrida diaria automática está en `.github/workflows/recolectar.yml` (GitHub Actions, 12:30 a. m. hora de Venezuela; los portales paran a las 6:00 a. m. para terminar antes de las 6:30).
Desde el 5 dic 2026 cada portal corre en su propio trabajo, en paralelo (hasta 300 min cada uno), y al final
un trabajo de cierre agrupa duplicados y muestra el resumen. Desde ese día se recorren todos los estados de Venezuela.
