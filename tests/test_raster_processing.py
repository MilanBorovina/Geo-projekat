"""Tests for bounded raster inspection, processing and Folium previews."""

from pathlib import Path

import folium
import numpy as np
import pytest
import rasterio
from rasterio.transform import Affine, from_origin

from src.raster_processing import (
    RasterProcessingError,
    add_raster_overlay,
    band_statistics,
    clip_raster_to_bounds,
    create_raster_preview,
    discover_rasters,
    raster_metadata,
    reproject_raster,
)


def create_test_raster(path: Path) -> Path:
    """Write a small 3-band UTM raster with a NoData border."""
    height, width = 80, 100
    base = np.arange(height * width, dtype=np.uint16).reshape(height, width) + 1
    data = np.stack((base, base * 2, base * 3))
    data[:, :3, :] = 0
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        width=width,
        height=height,
        count=3,
        dtype="uint16",
        crs="EPSG:32634",
        transform=from_origin(500_000, 5_000_000, 10, 10),
        nodata=0,
    ) as target:
        target.write(data)
    return path


def test_metadata_discovery_and_bounded_statistics(tmp_path):
    path = create_test_raster(tmp_path / "sentinel_test.tif")
    assert discover_rasters(tmp_path) == [path]
    metadata = raster_metadata(path)
    assert metadata["crs"] == "EPSG:32634"
    assert metadata["resolution"] == (10.0, 10.0)
    assert metadata["width"] == 100 and metadata["height"] == 80
    assert metadata["band_count"] == 3
    assert metadata["nodata"] == [0.0, 0.0, 0.0]
    assert metadata["georeferenced"] is True
    statistics = band_statistics(path, max_sample_size=32)
    assert len(statistics) == 3
    assert all(item["valid_samples"] > 0 for item in statistics)
    assert max(item["sample_width"] for item in statistics) <= 32


def test_single_rgb_preview_and_folium_overlay(tmp_path):
    path = create_test_raster(tmp_path / "preview_test.tif")
    single = create_raster_preview(
        path,
        bands=(1,),
        mode="single",
        colormap="terrain",
        max_size=64,
        output_directory=tmp_path / "previews",
    )
    rgb = create_raster_preview(
        path,
        bands=(3, 2, 1),
        mode="rgb",
        max_size=64,
        output_directory=tmp_path / "previews",
    )
    assert single.png_path.exists() and rgb.png_path.exists()
    assert max(single.width, single.height) <= 64
    assert single.bounds[0][0] < single.bounds[1][0]
    map_object = folium.Map(location=[45, 21])
    add_raster_overlay(
        map_object, rgb, layer_name="RGB raster", opacity=0.6
    )
    folium.LayerControl().add_to(map_object)
    html = map_object.get_root().render()
    assert "RGB raster" in html
    assert "imageOverlay" in html


def test_reprojection_and_clipping(tmp_path):
    path = create_test_raster(tmp_path / "process_test.tif")
    reprojected = reproject_raster(path, tmp_path / "wgs84.tif")
    assert raster_metadata(reprojected)["epsg"] == 4326
    clipped = clip_raster_to_bounds(
        path,
        tmp_path / "clipped.tif",
        (500_100, 4_999_300, 500_700, 4_999_900),
        bounds_crs="EPSG:32634",
    )
    clipped_metadata = raster_metadata(clipped)
    assert clipped_metadata["width"] < 100
    assert clipped_metadata["height"] < 80


def test_unreferenced_raster_is_reported(tmp_path):
    path = tmp_path / "unreferenced.tif"
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        width=10,
        height=10,
        count=1,
        dtype="uint8",
        transform=Affine.identity(),
    ) as target:
        target.write(np.ones((1, 10, 10), dtype=np.uint8))
    assert raster_metadata(path)["georeferenced"] is False
    with pytest.raises(RasterProcessingError, match="nije georeferenciran"):
        create_raster_preview(path, output_directory=tmp_path / "previews")
