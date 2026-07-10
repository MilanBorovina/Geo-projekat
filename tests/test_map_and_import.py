"""Tests for Folium rendering and isolated PostGIS vector import."""

import geopandas as gpd
from psycopg2 import sql
import pytest
from shapely.geometry import Point

from src.database import cursor_context
from src.map_utils import (
    LayerStyle,
    add_geodataframe_layer,
    add_layer_control,
    add_osm_basemap,
    create_base_map,
)
from src.postgis_import import (
    PostGISImportError,
    import_geodataframe,
    validate_target_table,
)


def test_map_renders_category_legend_and_layer_control():
    frame = gpd.GeoDataFrame(
        {"name": ["A", "B"], "risk": ["low", "high"]},
        geometry=[Point(20.0, 44.0), Point(20.2, 44.2)],
        crs="EPSG:4326",
    )
    map_object = create_base_map()
    add_osm_basemap(map_object)
    report = add_geodataframe_layer(
        map_object,
        frame,
        "Test sloj",
        style=LayerStyle(
            color_column="risk", tooltip_fields=("name", "risk"),
            cluster_points=True,
        ),
    )
    add_layer_control(map_object)
    html = map_object.get_root().render()
    assert report["rendered"] == 2
    assert "Test sloj" in html
    assert "OpenStreetMap" in html
    assert "low" in html and "high" in html


def test_target_table_validation():
    assert validate_target_table("gis_places") == "gis_places"
    with pytest.raises(PostGISImportError):
        validate_target_table("rivers")
    with pytest.raises(PostGISImportError):
        validate_target_table("gis_bad;drop_table")


def test_psycopg2_geodataframe_import():
    table_name = "gis_test_vector_import"
    frame = gpd.GeoDataFrame(
        {"Naziv objekta": ["A", "B"], "value": [1, 2]},
        geometry=[Point(20.0, 44.0), Point(20.1, 44.1)],
        crs="EPSG:4326",
    )
    try:
        result = import_geodataframe(frame, table_name, mode="replace")
        assert result["inserted_rows"] == 2
        assert result["total_rows"] == 2
        assert result["column_mapping"]["Naziv objekta"] == "naziv_objekta"
        with cursor_context() as cursor:
            cursor.execute(
                sql.SQL("SELECT COUNT(*), MIN(ST_SRID(geom)) FROM {}").format(
                    sql.Identifier(table_name)
                )
            )
            assert cursor.fetchone() == (2, 4326)
    finally:
        with cursor_context() as cursor:
            cursor.execute(
                sql.SQL("DROP TABLE IF EXISTS {}").format(sql.Identifier(table_name))
            )
