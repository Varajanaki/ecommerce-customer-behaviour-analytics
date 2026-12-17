"""Database access layer: connection handling only. No business logic here.

PostgreSQL (Neon) is the production database. SQLite is supported for local
development and automated tests so the same repository code can be exercised
without a server.
"""
import contextlib
import os
import sqlite3
from pathlib import Path

import pandas as pd

import config


class DatabaseError(Exception):
    """Any database problem that should be shown to the user."""


class DatabaseConnectionError(DatabaseError):
    pass


class DuplicateTransactionError(DatabaseError):
    pass


def resolve_database_url() -> str:
    """Order: DATABASE_URL env var -> Streamlit secrets -> local SQLite file."""
    url = os.getenv("DATABASE_URL")
    if url:
        return url
    try:
        import streamlit as st
        if "database" in st.secrets and "url" in st.secrets["database"]:
            return st.secrets["database"]["url"]
        if "DATABASE_URL" in st.secrets:
            return st.secrets["DATABASE_URL"]
    except Exception:
        pass
    return f"sqlite:///{config.LOCAL_SQLITE}"


class Database:
    def __init__(self, url: str | None = None):
        self.url = url or resolve_database_url()
        self.is_postgres = self.url.startswith(("postgres://", "postgresql://"))
        if self.is_postgres:
            import psycopg2  # imported lazily so SQLite-only use needs no driver
            self._pg = psycopg2
            self.integrity_errors = (psycopg2.IntegrityError,)
        else:
            self.sqlite_path = self.url.replace("sqlite:///", "", 1)
            Path(self.sqlite_path).parent.mkdir(parents=True, exist_ok=True)
            self.integrity_errors = (sqlite3.IntegrityError,)

    @property
    def label(self) -> str:
        return "PostgreSQL" if self.is_postgres else "SQLite (local dev)"

    def _q(self, sql: str) -> str:
        """Write SQL with %s placeholders; translated for SQLite."""
        return sql if self.is_postgres else sql.replace("%s", "?")

    @contextlib.contextmanager
    def connection(self):
        try:
            conn = self._pg.connect(self.url, connect_timeout=15) if self.is_postgres \
                else sqlite3.connect(self.sqlite_path, timeout=30)
        except Exception as exc:  # OperationalError, DNS failure, bad URL...
            raise DatabaseConnectionError(f"Could not connect to {self.label}: {exc}") from exc
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def execute(self, sql: str, params=()) -> list[tuple]:
        """Runs one parameterised statement in its own transaction; returns any rows."""
        with self.connection() as conn:
            cur = conn.cursor()
            cur.execute(self._q(sql), params)
            return cur.fetchall() if cur.description else []

    def query_df(self, sql: str, params=()) -> pd.DataFrame:
        with self.connection() as conn:
            cur = conn.cursor()
            cur.execute(self._q(sql), params)
            cols = [c[0] for c in cur.description]
            return pd.DataFrame(cur.fetchall(), columns=cols)

    def init_schema(self) -> None:
        script = (config.ROOT / "schema" / ("postgres.sql" if self.is_postgres else "sqlite.sql")).read_text()
        with self.connection() as conn:
            if self.is_postgres:
                conn.cursor().execute(script)
            else:
                conn.executescript(script)
