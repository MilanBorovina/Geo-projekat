"""Validated environment configuration for the application."""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
import os
from pathlib import Path

from dotenv import load_dotenv


PROJECT_ROOT = Path(__file__).resolve().parents[1]


class ConfigurationError(ValueError):
    """Raised when required database settings are missing or invalid."""


@dataclass(frozen=True)
class DatabaseSettings:
    """Connection and optional pool settings loaded from the environment."""

    dbname: str
    user: str
    password: str
    host: str = "localhost"
    port: int = 5432
    connect_timeout: int = 10
    pool_min: int = 1
    pool_max: int = 5

    def connection_kwargs(self) -> dict[str, object]:
        """Return keyword arguments accepted by psycopg2.connect."""
        return {
            "dbname": self.dbname,
            "user": self.user,
            "password": self.password,
            "host": self.host,
            "port": self.port,
            "connect_timeout": self.connect_timeout,
            "application_name": "flood_monitoring_gis",
        }


def _positive_int(name: str, default: int) -> int:
    raw_value = os.getenv(name, str(default))
    try:
        value = int(raw_value)
    except ValueError as exc:
        raise ConfigurationError(f"{name} mora biti ceo broj.") from exc
    if value <= 0:
        raise ConfigurationError(f"{name} mora biti veci od nule.")
    return value


@lru_cache(maxsize=1)
def get_database_settings() -> DatabaseSettings:
    """Load `.env`, validate values and return immutable DB settings."""
    load_dotenv(PROJECT_ROOT / ".env")
    required = ("POSTGRES_DB", "POSTGRES_USER", "POSTGRES_PASSWORD")
    missing = [name for name in required if not os.getenv(name)]
    if missing:
        joined = ", ".join(missing)
        raise ConfigurationError(f"Nedostaju obavezne promenljive: {joined}.")

    settings = DatabaseSettings(
        dbname=os.environ["POSTGRES_DB"],
        user=os.environ["POSTGRES_USER"],
        password=os.environ["POSTGRES_PASSWORD"],
        host=os.getenv("POSTGRES_HOST", "localhost"),
        port=_positive_int("POSTGRES_PORT", 5432),
        connect_timeout=_positive_int("POSTGRES_CONNECT_TIMEOUT", 10),
        pool_min=_positive_int("POSTGRES_POOL_MIN", 1),
        pool_max=_positive_int("POSTGRES_POOL_MAX", 5),
    )
    if settings.pool_min > settings.pool_max:
        raise ConfigurationError(
            "POSTGRES_POOL_MIN ne moze biti veci od POSTGRES_POOL_MAX."
        )
    return settings
