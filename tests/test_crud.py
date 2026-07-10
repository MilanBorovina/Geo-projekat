"""Unit and database integration tests for the CRUD layer."""

import pytest

from src.crud import (
    TABLE_SPECS,
    DependencyError,
    ValidationError,
    create,
    delete,
    read_all,
    read_by_id,
    read_geodataframe,
    update,
)


def test_rejects_unknown_table_and_column():
    with pytest.raises(ValidationError):
        read_all("rivers; DROP TABLE rivers")
    with pytest.raises(ValidationError):
        read_all("rivers", sort_by="name; DROP TABLE rivers")
    with pytest.raises(ValidationError):
        read_all("rivers", filters={"unknown": "value"})


def test_all_tables_read_to_dataframe():
    for table_name in TABLE_SPECS:
        frame = read_all(table_name, limit=2)
        assert len(frame) <= 2
        assert "geom" not in frame.columns


def test_spatial_reading_as_wkt_and_geodataframe():
    frame = read_all("rivers", geometry_format="wkt", limit=1)
    assert frame.loc[0, "geometry_wkt"].startswith("LINESTRING")
    geoframe = read_geodataframe("settlements", limit=2)
    assert str(geoframe.crs).upper() == "EPSG:4326"
    assert geoframe.geometry.is_valid.all()


def test_create_update_read_filter_paginate_and_delete():
    row_id = create(
        "rivers",
        {
            "name": "CRUD test reka",
            "river_type": "test",
            "length_km": 1.0,
            "average_flow_m3s": 1.0,
            "flood_risk": "low",
            "description": "Privremeni test zapis.",
        },
        geometry="LINESTRING(20 44,20.01 44.01)",
    )
    try:
        assert update("rivers", row_id, {"flood_risk": "medium"})
        row = read_by_id("rivers", row_id)
        assert row["flood_risk"] == "medium"
        filtered = read_all(
            "rivers",
            filters={"name__contains": "CRUD test"},
            sort_by="name",
            limit=1,
            offset=0,
        )
        assert filtered.iloc[0]["id"] == row_id
    finally:
        delete("rivers", row_id)
    assert read_by_id("rivers", row_id) is None


def test_dependency_message_prevents_delete():
    river_id = int(read_all("rivers", filters={"name": "Dunav"}).iloc[0]["id"])
    with pytest.raises(DependencyError, match="zavisni redovi"):
        delete("rivers", river_id)


def test_point_coordinates_and_geojson_polygon():
    river_id = int(read_all("rivers", filters={"name": "Dunav"}).iloc[0]["id"])
    settlement_id = create(
        "settlements",
        {
            "name": "CRUD test naselje",
            "municipality": "Test",
            "population": 1,
            "elevation_m": 80,
            "river_id": river_id,
            "risk_level": "low",
        },
        longitude=20.0,
        latitude=45.0,
    )
    zone_id = create(
        "flood_zones",
        {
            "flood_event_id": None,
            "zone_name": "CRUD test GeoJSON zona",
            "risk_class": "low",
            "source": "Test",
            "confidence": 0.5,
            "area_ha": 1,
            "detected_at": "2026-01-01 00:00:00",
            "notes": "Privremeni test zapis.",
        },
        geometry={
            "type": "Polygon",
            "coordinates": [[[20.0, 45.0], [20.01, 45.0], [20.01, 45.01],
                             [20.0, 45.01], [20.0, 45.0]]],
        },
        geometry_format="geojson",
    )
    try:
        assert read_by_id("settlements", settlement_id)["geometry_wkt"].startswith("POINT")
        assert read_by_id("flood_zones", zone_id)["geometry_wkt"].startswith("MULTIPOLYGON")
    finally:
        delete("settlements", settlement_id)
        delete("flood_zones", zone_id)
