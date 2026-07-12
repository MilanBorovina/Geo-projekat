"""Tests for official-source parsing and ML label normalization."""

from pathlib import Path

import numpy as np
import rasterio
from rasterio.transform import from_origin

from src.official_data import parse_rhmz_daily_html, prepare_sen1floods11_pair


def test_parse_rhmz_daily_water_table():
    html = """
    <h1>Hydrological data: SUNDAY 12.07.2026. time: 8:00 (06:00 UTC)</h1>
    <table summary="Water status"><tr>
      <td>DUNAV</td><td></td><td>NOVI SAD</td><td></td><td></td>
      <td>-16</td><td>-10</td><td>*</td><td>25.5</td><td></td>
    </tr></table>
    """
    observed, rows = parse_rhmz_daily_html(html)
    assert observed.isoformat() == "2026-07-12T06:00:00"
    assert rows[0]["station_normalized"] == "NOVI SAD"
    assert rows[0]["water_level_m"] == -0.16
    assert rows[0]["flow_rate_m3s"] is None
    assert rows[0]["temperature_c"] == 25.5


def test_prepare_hand_label_mask_contract(tmp_path):
    transform = from_origin(20, 45, 0.001, 0.001)
    raster = tmp_path / "s1.tif"
    original = tmp_path / "label_original.tif"
    prepared = tmp_path / "label_prepared.tif"
    raster_profile = {
        "driver": "GTiff", "width": 3, "height": 2, "count": 2,
        "dtype": "float32", "crs": "EPSG:4326", "transform": transform,
    }
    with rasterio.open(raster, "w", **raster_profile) as target:
        target.write(np.ones((2, 2, 3), dtype="float32"))
    label_profile = {**raster_profile, "count": 1, "dtype": "int16"}
    with rasterio.open(original, "w", **label_profile) as target:
        target.write(np.array([[-1, 0, 1], [0, 1, 0]], dtype="int16"), 1)
    report = prepare_sen1floods11_pair(raster, original, prepared)
    assert report["validation"]["classes"] == [0, 1]
    with rasterio.open(prepared) as source:
        assert source.nodata == 255
        assert set(np.unique(source.read(1))) == {0, 1, 255}
