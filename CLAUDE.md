# Mi QuintaVe

- La única copia válida de la página es `web/index.html` en este repositorio (rama `main`). Cloudflare Pages publica desde aquí.
- Nunca copies `web/index.html` desde otra carpeta (por ejemplo `/mnt/project-files/web/`) ni desde un artifact: parte siempre de `main` actualizado (`git pull`).
- El 2 dic 2026 una copia vieja sobrescribió la página y se perdieron las categorías y Google Analytics. Para que no se repita, `web/funciones-requeridas.txt` lista funciones que deben existir y el workflow "Revisar página web" falla si falta alguna. Al agregar una función, agrega su línea ahí.
- Los permisos de lectura de la web en Supabase están en `recolector/web_postgres.sql` y se aplican en cada corrida del recolector.
