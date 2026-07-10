"""Tests for vector discovery, preparation and spatial/name joins."""

import geopandas as gpd
from shapely.geometry import LineString, Point, Polygon

from src.geodata import (
    attributes_dataframe,
    discover_vector_sources,
    join_places_with_settlements,
    join_rivers_by_name,
    load_vector_source,
    normalize_name,
    spatial_join_buildings_flood_zones,
    spatial_join_nearest_settlement,
)


def test_discovery_load_columns_and_aoi(tmp_path):
    source_frame = gpd.GeoDataFrame(
        {"name": ["Unutra", "Spolja"], "kind": ["city", "village"]},
        geometry=[Point(20.0, 44.0), Point(25.0, 48.0)],
        crs="EPSG:4326",
    )
    path = tmp_path / "places.geojson"
    source_frame.to_file(path, driver="GeoJSON")
    sources = discover_vector_sources(tmp_path)
    assert len(sources) == 1
    assert sources[0].category == "places"
    prepared, report = load_vector_source(
        sources[0],
        selected_columns=["name"],
        aoi_bounds=(19.0, 43.0, 21.0, 45.0),
        max_features=10,
    )
    assert len(prepared) == 1
    assert prepared.crs.to_epsg() == 4326
    assert report["prepared_count"] == 1
    assert list(attributes_dataframe(prepared)) == ["name"]


def test_name_joins_keep_unmatched_rows():
    places = gpd.GeoDataFrame(
        {"osm_name": ["Sabac", "Nepoznato"]},
        geometry=[Point(19.69, 44.75), Point(20.0, 44.0)],
        crs="EPSG:4326",
    )
    settlements = gpd.GeoDataFrame(
        {"id": [1], "name": ["Šabac"], "municipality": ["Šabac"], "risk_level": ["high"]},
        geometry=[Point(19.69, 44.75)],
        crs="EPSG:4326",
    )
    result = join_places_with_settlements(places, settlements, "osm_name")
    assert result.total == 2
    assert result.matched == 1
    assert result.match_percent == 50.0
    assert result.data["db_id"].isna().sum() == 1
    assert normalize_name("Šabac") == normalize_name("Sabac")

    waterways = gpd.GeoDataFrame(
        {"water_name": ["Dunav", "Druga"]},
        geometry=[LineString([(19, 45), (20, 45)]), LineString([(21, 44), (22, 44)])],
        crs="EPSG:4326",
    )
    rivers = gpd.GeoDataFrame(
        {"id": [1], "name": ["Dunav"], "river_type": ["international"], "flood_risk": ["high"]},
        geometry=[LineString([(19, 45), (20, 45)])],
        crs="EPSG:4326",
    )
    river_result = join_rivers_by_name(waterways, rivers, "water_name")
    assert river_result.matched == 1


def test_spatial_joins_keep_control_rows():
    objects = gpd.GeoDataFrame(
        {"object": ["A", "B"]},
        geometry=[Point(20.0, 44.0), Point(22.0, 46.0)],
        crs="EPSG:4326",
    )
    settlements = gpd.GeoDataFrame(
        {"id": [1], "name": ["Blizu"], "municipality": ["Test"]},
        geometry=[Point(20.001, 44.001)],
        crs="EPSG:4326",
    )
    nearest = spatial_join_nearest_settlement(
        objects, settlements, max_distance_m=20_000
    )
    assert nearest.total == 2
    assert nearest.matched == 1

    buildings = gpd.GeoDataFrame(
        {"building": ["A", "B"]},
        geometry=[
            Polygon([(20, 44), (20.01, 44), (20.01, 44.01), (20, 44.01)]),
            Polygon([(22, 46), (22.01, 46), (22.01, 46.01), (22, 46.01)]),
        ],
        crs="EPSG:4326",
    )
    zones = gpd.GeoDataFrame(
        {"id": [1], "zone_name": ["Zona"], "risk_class": ["high"]},
        geometry=[Polygon([(19.9, 43.9), (20.1, 43.9), (20.1, 44.1), (19.9, 44.1)])],
        crs="EPSG:4326",
    )
    intersection = spatial_join_buildings_flood_zones(buildings, zones)
    assert intersection.total == 2
    assert intersection.matched == 1
    assert intersection.data["flood_zone_id"].isna().sum() == 1
