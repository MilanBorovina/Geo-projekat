"""Integration tests for all named relational and spatial reports."""

from src.sql_queries import (
    QUERY_REGISTRY,
    dataframe_to_csv,
    execute_named_query,
)


FILTERS = {
    "high_risk_settlements": {"min_population": 50000},
    "alert_measurements": {"min_water_level_m": 4.0},
    "river_water_level_statistics": {
        "date_from": "2026-01-01",
        "date_to": "2026-12-31",
    },
    "settlements_within_distance_of_river": {"distance_m": 50000},
}


def test_registry_contains_thirteen_named_queries():
    assert len(QUERY_REGISTRY) == 13
    assert all(item.name and item.description for item in QUERY_REGISTRY.values())


def test_every_registered_query_executes():
    for key in QUERY_REGISTRY:
        frame = execute_named_query(key, **FILTERS.get(key, {}))
        assert frame is not None
        assert len(frame.columns) > 0


def test_csv_export_bytes():
    frame = execute_named_query("high_risk_settlements", min_population=0)
    csv_data = dataframe_to_csv(frame)
    assert csv_data.startswith(b"\xef\xbb\xbf")
    assert b"name" in csv_data
    assert b"river_name" in csv_data
