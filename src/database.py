"""PostgreSQL connections, transactions and optional connection pooling."""

from __future__ import annotations

from contextlib import contextmanager
import logging
from threading import Lock
from typing import Iterator

import psycopg2
from psycopg2.extensions import connection as PgConnection
from psycopg2.extensions import cursor as PgCursor
from psycopg2.pool import SimpleConnectionPool

from src.config import DatabaseSettings, get_database_settings


LOGGER = logging.getLogger(__name__)
_pool: SimpleConnectionPool | None = None
_pool_lock = Lock()


class DatabaseError(RuntimeError):
    """Application-level database error with a readable message."""


def create_connection(
    settings: DatabaseSettings | None = None,
) -> PgConnection:
    """Create a new psycopg2 connection using validated settings."""
    active_settings = settings or get_database_settings()
    try:
        return psycopg2.connect(**active_settings.connection_kwargs())
    except psycopg2.Error as exc:
        LOGGER.exception("Povezivanje sa PostgreSQL bazom nije uspelo.")
        raise DatabaseError(
            "Nije moguce povezivanje sa PostgreSQL/PostGIS bazom. "
            "Proverite da li kontejner radi i da li je .env ispravan."
        ) from exc


def get_connection_pool(
    settings: DatabaseSettings | None = None,
) -> SimpleConnectionPool:
    """Create once and return a process-local SimpleConnectionPool."""
    global _pool
    active_settings = settings or get_database_settings()
    with _pool_lock:
        if _pool is None:
            try:
                _pool = SimpleConnectionPool(
                    active_settings.pool_min,
                    active_settings.pool_max,
                    **active_settings.connection_kwargs(),
                )
            except psycopg2.Error as exc:
                raise DatabaseError("Kreiranje PostgreSQL pool-a nije uspelo.") from exc
    return _pool


def close_connection_pool() -> None:
    """Close every pooled connection, primarily during application shutdown."""
    global _pool
    with _pool_lock:
        if _pool is not None:
            _pool.closeall()
            _pool = None


@contextmanager
def connection_context(*, use_pool: bool = False) -> Iterator[PgConnection]:
    """Yield a connection and commit on success or roll back on failure."""
    pool = get_connection_pool() if use_pool else None
    connection = pool.getconn() if pool else create_connection()
    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        LOGGER.exception("Transakcija je ponistena zbog greske.")
        raise
    finally:
        if pool:
            pool.putconn(connection)
        else:
            connection.close()


@contextmanager
def cursor_context(*, use_pool: bool = False) -> Iterator[PgCursor]:
    """Yield a cursor inside a transaction managed by connection_context."""
    with connection_context(use_pool=use_pool) as connection:
        with connection.cursor() as cursor:
            yield cursor


def check_connection() -> dict[str, str]:
    """Run a lightweight query and return server/database information."""
    with cursor_context() as cursor:
        cursor.execute(
            "SELECT current_database(), current_user, version();"
        )
        database, user, version = cursor.fetchone()
    return {"database": database, "user": user, "version": version}
