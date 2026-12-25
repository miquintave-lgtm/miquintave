"""Capa mínima de base de datos: funciona igual con SQLite (local) y Postgres (Supabase)."""
import json
import sqlite3
from pathlib import Path

from . import config

SCHEMA = (Path(__file__).resolve().parent.parent / "schema.sql").read_text()
WEB_PG = (Path(__file__).resolve().parent.parent / "web_postgres.sql").read_text()


class DB:
    def __init__(self, crear=True):
        if config.DATABASE_URL:
            import psycopg  # solo hace falta si se usa Supabase

            self.pg = True
            self.conn = psycopg.connect(config.DATABASE_URL, autocommit=False)
        else:
            self.pg = False
            config.SQLITE_PATH.parent.mkdir(parents=True, exist_ok=True)
            self.conn = sqlite3.connect(config.SQLITE_PATH)
            self.conn.row_factory = sqlite3.Row
        if crear:  # los trabajos de portal en paralelo no tocan tablas ni permisos (ver --preparar)
            self.crear_tablas()

    def _q(self, sql):
        return sql.replace("?", "%s") if self.pg else sql

    def crear_tablas(self):
        cur = self.conn.cursor()
        sqls = [SCHEMA]
        if self.pg:
            # Los portales corren en paralelo (desde 5 dic 2026): sin este candado los dos trabajos
            # aplicaban permisos a la vez y Postgres cortaba uno por "deadlock" (6 dic, Century 21).
            cur.execute("SELECT pg_advisory_xact_lock(4242)")
            sqls.append(WEB_PG)
        for sql in sqls:
            for stmt in sql.split(";"):
                if stmt.strip() and not all(l.strip().startswith("--") or not l.strip() for l in stmt.splitlines()):
                    cur.execute(stmt)
        self.conn.commit()

    def ejecutar(self, sql, params=()):
        cur = self.conn.cursor()
        cur.execute(self._q(sql), params)
        return cur

    def filas(self, sql, params=()):
        cur = self.ejecutar(sql, params)
        cols = [c[0] for c in cur.description]
        return [dict(zip(cols, r)) for r in cur.fetchall()]

    def fila(self, sql, params=()):
        r = self.filas(sql, params)
        return r[0] if r else None

    # Rent-A-House corre en su propio workflow (desde 23 dic 2026) y puede coincidir con la nocturna. Estos turnos evitan
    # los "deadlock": se piden al empezar cada transacción, antes de tocar tablas.
    def turno(self, masivo=False):
        """Espera si --preparar está cambiando tablas. masivo=True: además, de a uno los cambios de muchas filas."""
        if self.pg:
            self.ejecutar("SELECT pg_advisory_xact_lock_shared(4242)")
            if masivo:
                self.ejecutar("SELECT pg_advisory_xact_lock(4243)")

    def commit(self):
        self.conn.commit()

    @staticmethod
    def js(obj):
        return json.dumps(obj, ensure_ascii=False, default=str)
