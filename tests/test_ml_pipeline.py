"""End-to-end synthetic tests for training, prediction and vectorization."""

from pathlib import Path

import joblib
import numpy as np
import pytest
import rasterio

from src.database import cursor_context
from src.ml_prediction import predict_raster
from src.ml_training import (
    ChannelMapping,
    MLTrainingError,
    align_mask_to_raster,
    build_feature_matrix,
    generate_synthetic_demo_data,
    train_random_forest,
    validate_raster_mask,
)
from src.vectorization import insert_flood_zones, vectorize_flood_raster


def test_channel_mapping_indices_and_input_validation(tmp_path):
    raster_path, mask_path, mapping = generate_synthetic_demo_data(
        tmp_path / "demo", width=96, height=80
    )
    metadata = validate_raster_mask(raster_path, mask_path)
    assert metadata["classes"] == [0, 1]
    with rasterio.open(raster_path) as source:
        data = source.read(window=rasterio.windows.Window(0, 0, 8, 8))
    features, names = build_feature_matrix(data, mapping)
    assert features.shape == (64, 8)
    assert names == ("blue", "green", "red", "nir", "swir1", "ndwi", "mndwi", "ndvi")
    assert np.isfinite(features).all()
    selected, selected_names = build_feature_matrix(
        data, mapping, selected_bands=[2, 4], use_mndwi=False, use_ndvi=False
    )
    assert selected_names == ("green", "nir", "ndwi")
    assert selected.shape == (64, 3)

    shifted_path = tmp_path / "shifted_labels.tif"
    with rasterio.open(mask_path) as labels:
        profile = labels.profile.copy()
        profile["transform"] = labels.transform * rasterio.Affine.translation(1, 0)
        values = labels.read(1)
    with rasterio.open(shifted_path, "w", **profile) as target:
        target.write(values, 1)
    with pytest.raises(MLTrainingError, match="transform"):
        validate_raster_mask(raster_path, shifted_path)
    aligned_path = align_mask_to_raster(
        raster_path, shifted_path, tmp_path / "aligned_labels.tif"
    )
    assert validate_raster_mask(raster_path, aligned_path)["classes"] == [0, 1]


def test_complete_synthetic_pipeline_and_postgis(tmp_path):
    raster_path, mask_path, mapping = generate_synthetic_demo_data(
        tmp_path / "demo", width=128, height=112
    )
    training = train_random_forest(
        raster_path,
        mask_path,
        mapping,
        model_name="test_synthetic_rf",
        n_estimators=30,
        max_training_pixels=12_000,
        model_directory=tmp_path / "models",
        metrics_directory=tmp_path / "metrics",
        figures_directory=tmp_path / "figures",
        synthetic_demo=True,
    )
    for key in ("accuracy", "precision", "recall", "f1", "iou_jaccard"):
        assert 0 <= training.metrics[key] <= 1
    assert training.metrics["f1"] > 0.9
    for path in (
        training.model_path,
        training.configuration_path,
        training.metrics_json_path,
        training.metrics_csv_path,
        training.confusion_matrix_path,
        training.feature_importance_csv_path,
        training.feature_importance_png_path,
    ):
        assert path.exists()
    bundle = joblib.load(training.model_path)
    assert bundle["channel_mapping"] == mapping.as_dict()
    assert "ndwi" in bundle["feature_names"]

    prediction = predict_raster(
        training.model_path,
        raster_path,
        output_directory=tmp_path / "rasters",
        output_stem="test_prediction",
    )
    assert prediction.classified_raster_path.exists()
    assert prediction.probability_raster_path.exists()
    assert prediction.valid_pixels > 0
    assert prediction.flooded_pixels > 0
    with rasterio.open(prediction.classified_raster_path) as classified:
        values = set(np.unique(classified.read(1)).tolist())
        assert values <= {0, 1, 255}
        assert classified.nodata == 255
    with rasterio.open(prediction.probability_raster_path) as probability:
        valid = probability.read(1, masked=True).compressed()
        assert valid.min() >= 0 and valid.max() <= 1

    vector_path = tmp_path / "vectors" / "test_zones.geojson"
    zones = vectorize_flood_raster(
        prediction.classified_raster_path,
        probability_raster_path=prediction.probability_raster_path,
        minimum_area_m2=100,
        source_raster_name=raster_path.name,
        model_name="test_synthetic_rf",
        output_path=vector_path,
        synthetic_demo=True,
    )
    assert vector_path.exists()
    assert not zones.empty
    assert zones.crs.to_epsg() == 4326
    assert set(zones.geometry.geom_type) == {"MultiPolygon"}
    assert zones["area_m2"].min() >= 100
    assert zones["confidence"].between(0, 1).all()
    assert zones["synthetic_demo"].all()

    try:
        saved = insert_flood_zones(zones, notes="Automatski ML integracioni test.")
        assert saved["inserted_or_updated"] == len(zones)
        with cursor_context() as cursor:
            cursor.execute(
                "SELECT COUNT(*), MIN(ST_SRID(geom)), MIN(GeometryType(geom)) "
                "FROM flood_zones WHERE zone_name LIKE %s;",
                ("test_synthetic_rf_%",),
            )
            count, srid, geometry_type = cursor.fetchone()
            assert count == len(zones)
            assert srid == 4326
            assert geometry_type == "MULTIPOLYGON"
    finally:
        with cursor_context() as cursor:
            cursor.execute(
                "DELETE FROM flood_zones WHERE zone_name LIKE %s;",
                ("test_synthetic_rf_%",),
            )
