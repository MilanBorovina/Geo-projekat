"""Configuration validation and SQL parameterization regression tests."""

import pytest

from src.config import ConfigurationError, get_database_settings
from src import sql_queries


def _set_required(monkeypatch):
    monkeypatch.setenv("POSTGRES_DB", "audit_db")
    monkeypatch.setenv("POSTGRES_USER", "audit_user")
    monkeypatch.setenv("POSTGRES_PASSWORD", "audit_password")


def test_database_configuration_and_pool_validation(monkeypatch):
    _set_required(monkeypatch)
    monkeypatch.setenv("POSTGRES_PORT", "5544")
    monkeypatch.setenv("POSTGRES_POOL_MIN", "2")
    monkeypatch.setenv("POSTGRES_POOL_MAX", "4")
    get_database_settings.cache_clear()
    settings = get_database_settings()
    assert settings.port == 5544
    assert settings.pool_min == 2 and settings.pool_max == 4
    assert settings.connection_kwargs()["application_name"] == "flood_monitoring_gis"

    monkeypatch.setenv("POSTGRES_POOL_MIN", "5")
    monkeypatch.setenv("POSTGRES_POOL_MAX", "2")
    get_database_settings.cache_clear()
    with pytest.raises(ConfigurationError, match="POOL_MIN"):
        get_database_settings()
    get_database_settings.cache_clear()


def test_query_filters_are_passed_as_parameters(monkeypatch):
    captured = {}

    def fake_query(statement, params=()):
        captured["statement"] = statement
        captured["params"] = params
        return None

    monkeypatch.setattr(sql_queries, "_query", fake_query)
    hostile = "0; DROP TABLE settlements; --"
    sql_queries.high_risk_settlements(hostile)
    assert hostile not in captured["statement"]
    assert captured["params"] == (hostile,)
    assert "%s" in captured["statement"]
