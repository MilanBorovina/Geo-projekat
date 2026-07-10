"""Synthetic tests for metric overlays and spatial relations."""

import geopandas as gpd
import pytest
from shapely.geometry import LineString, Point, Polygon

from src.spatial_analysis import (
    SPATIAL_PREDICATES,
    SpatialAnalysisError,
    buffer_layer,
    clip_layer,
    difference_safe_area,
    distance_within_query,
    intersection_area_query,
    intersection_layers,
    nearest_query,
    spatial_relation_query,
    symmetric_difference_layers,
    union_flood_zones,
)


def polygon_layer(polygons, **columns):
    return gpd.GeoDataFrame(columns, geometry=polygons, crs="EPSG:4326")


def test_eight_overlay_operations_and_area_units():
    aoi = polygon_layer(
        [Polygon([(20, 44), (20.1, 44), (20.1, 44.1), (20, 44.1)])],
        name=["AOI"],
    )
    zones = polygon_layer(
        [Polygon([(20.04, 44.04), (20.12, 44.04), (20.12, 44.12), (20.04, 44.12)])],
        zone=["Z1"],
    )
    buildings = polygon_layer(
        [
            Polygon([(20.02, 44.02), (20.05, 44.02), (20.05, 44.05), (20.02, 44.05)]),
            Polygon([(20.2, 44.2), (20.21, 44.2), (20.21, 44.21), (20.2, 44.21)]),
        ],
        building=["B1", "B2"],
    )
    settlements = gpd.GeoDataFrame(
        {"name": ["Inside", "Outside"]},
        geometry=[Point(20.05, 44.05), Point(20.3, 44.3)],
        crs="EPSG:4326",
    )
    rivers = gpd.GeoDataFrame(
        {"name": ["River"]},
        geometry=[LineString([(20, 44), (20.1, 44.1)])],
        crs="EPSG:4326",
    )
    stations = gpd.GeoDataFrame(
        {"name": ["Station"]}, geometry=[Point(20.05, 44.05)], crs="EPSG:4326"
    )

    clipped_buildings = clip_layer(buildings, aoi)
    clipped_settlements = clip_layer(settlements, aoi)
    river_buffer = buffer_layer(rivers, 1_000)
    station_buffer = buffer_layer(stations, 1_000)
    building_intersection = intersection_layers(zones, buildings)
    settlement_intersection = intersection_layers(zones, settlements)
    union = union_flood_zones(aoi, zones)
    safe = difference_safe_area(aoi, zones)
    symmetric = symmetric_difference_layers(aoi, zones)

    assert clipped_buildings.result_count == 1
    assert clipped_settlements.result_count == 1
    assert river_buffer.total_area_m2 > 0
    assert station_buffer.total_area_ha > 0
    assert building_intersection.result_count == 1
    assert settlement_intersection.result_count == 1
    assert union.result_count == 1
    assert safe.total_area_m2 > 0
    assert symmetric.total_area_km2 > 0
    assert river_buffer.data.crs.to_epsg() == 4326
    assert river_buffer.total_area_ha == pytest.approx(
        river_buffer.total_area_m2 / 10_000
    )


def test_all_topological_predicates_execute():
    left = polygon_layer(
        [Polygon([(20, 44), (20.1, 44), (20.1, 44.1), (20, 44.1)])],
        left_name=["A"],
    )
    right = polygon_layer(
        [Polygon([(20.05, 44.05), (20.15, 44.05), (20.15, 44.15), (20.05, 44.15)])],
        right_name=["B"],
    )
    for predicate in SPATIAL_PREDICATES:
        result = spatial_relation_query(left, right, predicate)
        assert result.operation == predicate
        assert result.data.crs.to_epsg() == 4326
    with pytest.raises(SpatialAnalysisError):
        spatial_relation_query(left, right, "drop")


def test_nearest_distance_within_and_intersection_area():
    settlements = gpd.GeoDataFrame(
        {"name": ["S1", "S2"]},
        geometry=[Point(20.0, 44.0), Point(21.0, 45.0)],
        crs="EPSG:4326",
    )
    stations = gpd.GeoDataFrame(
        {"code": ["A", "B"]},
        geometry=[Point(20.01, 44.01), Point(21.01, 45.01)],
        crs="EPSG:4326",
    )
    nearest = nearest_query(settlements, stations)
    assert nearest.result_count == 2
    assert nearest.data["distance_m"].max() < 2_000

    rivers = gpd.GeoDataFrame(
        {"river": ["R"]},
        geometry=[LineString([(19.9, 44.0), (20.1, 44.0)])],
        crs="EPSG:4326",
    )
    near = distance_within_query(settlements, rivers, 5_000)
    assert near.result_count == 1
    assert near.data["distance_m"].iloc[0] < 5_000

    buildings = polygon_layer(
        [Polygon([(20, 44), (20.04, 44), (20.04, 44.04), (20, 44.04)])],
        building=["B"],
    )
    zones = polygon_layer(
        [Polygon([(20.02, 44.02), (20.06, 44.02), (20.06, 44.06), (20.02, 44.06)])],
        zone=["Z"],
    )
    area = intersection_area_query(buildings, zones)
    assert area.result_count == 1
    assert area.data.loc[0, "area_m2"] > 0
    assert area.data.loc[0, "area_ha"] > 0
    assert area.data.loc[0, "area_km2"] > 0
