"""Windowed full-raster prediction with classification and probability outputs."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import rasterio

from src.ml_training import (
    ChannelMapping,
    LABEL_NODATA,
    MLTrainingError,
    build_feature_matrix,
)


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT_DIRECTORY = PROJECT_ROOT / "outputs" / "rasters"
PROBABILITY_NODATA = -9999.0


class MLPredictionError(RuntimeError):
    """Raised when a saved model and prediction raster are incompatible."""


@dataclass(frozen=True)
class PredictionResult:
    """Paths and pixel counts produced by a full-raster prediction."""

    classified_raster_path: Path
    probability_raster_path: Path | None
    valid_pixels: int
    flooded_pixels: int
    nodata_pixels: int


def load_model_bundle(model_path: Path | str) -> dict[str, Any]:
    """Load and validate a model bundle written by train_random_forest."""
    try:
        bundle = joblib.load(model_path)
    except Exception as exc:
        raise MLPredictionError(f"Model ne moze da se ucita: {model_path}") from exc
    required = {"model", "feature_names", "channel_mapping", "raster_band_count"}
    missing = required - set(bundle)
    if missing:
        raise MLPredictionError(f"Model bundle nema polja: {sorted(missing)}")
    if not hasattr(bundle["model"], "predict"):
        raise MLPredictionError("Sacuvani objekat nije klasifikacioni model.")
    return bundle


def predict_raster(
    model_path: Path | str,
    raster_path: Path | str,
    *,
    output_directory: Path | str = DEFAULT_OUTPUT_DIRECTORY,
    output_stem: str | None = None,
    write_probability: bool = True,
) -> PredictionResult:
    """Predict every valid raster pixel block-by-block and write GeoTIFFs."""
    bundle = load_model_bundle(model_path)
    model = bundle["model"]
    mapping = ChannelMapping.from_mapping(bundle["channel_mapping"])
    feature_options = bundle.get("feature_options", {})
    output_directory = Path(output_directory)
    output_directory.mkdir(parents=True, exist_ok=True)
    raster_path = Path(raster_path)
    stem = output_stem or f"{raster_path.stem}_flood_prediction"
    classified_path = output_directory / f"{stem}.tif"
    probability_path = output_directory / f"{stem}_probability.tif" if write_probability else None

    valid_pixels = 0
    flooded_pixels = 0
    nodata_pixels = 0
    try:
        with rasterio.open(raster_path) as source:
            if source.crs is None:
                raise MLPredictionError("Raster za predikciju nema CRS.")
            if source.count != int(bundle["raster_band_count"]):
                raise MLPredictionError(
                    f"Model ocekuje {bundle['raster_band_count']} kanala, a raster ima {source.count}."
                )
            mapping.validate(source.count)
            class_profile = source.profile.copy()
            class_profile.update(
                count=1,
                dtype="uint8",
                nodata=LABEL_NODATA,
                compress="deflate",
            )
            probability_profile = source.profile.copy()
            probability_profile.update(
                count=1,
                dtype="float32",
                nodata=PROBABILITY_NODATA,
                compress="deflate",
            )
            probability_target = (
                rasterio.open(probability_path, "w", **probability_profile)
                if probability_path is not None
                else None
            )
            try:
                with rasterio.open(classified_path, "w", **class_profile) as class_target:
                    class_target.update_tags(
                        MODEL_PATH=str(Path(model_path).resolve()),
                        CLASSES="0=non_flooded,1=flooded,255=NoData",
                    )
                    if probability_target:
                        probability_target.update_tags(
                            MODEL_PATH=str(Path(model_path).resolve()),
                            DESCRIPTION="Probability of flooded class 1",
                        )
                    class_index = None
                    if probability_target is not None:
                        if not hasattr(model, "predict_proba"):
                            probability_target.close()
                            probability_target = None
                            probability_path = None
                        else:
                            classes = list(model.classes_)
                            if 1 not in classes:
                                raise MLPredictionError("Model nema klasu 1 za probability raster.")
                            class_index = classes.index(1)
                    for _, window in source.block_windows(1):
                        block = source.read(window=window, masked=True)
                        features, names = build_feature_matrix(
                            block.filled(np.nan), mapping,
                            selected_bands=feature_options.get("selected_bands"),
                            use_ndwi=feature_options.get("use_ndwi", True),
                            use_mndwi=feature_options.get("use_mndwi", True),
                            use_ndvi=feature_options.get("use_ndvi", True),
                        )
                        if tuple(names) != tuple(bundle["feature_names"]):
                            raise MLPredictionError(
                                "Atributi predikcije se ne poklapaju sa trening konfiguracijom."
                            )
                        invalid = np.ma.getmaskarray(block).any(axis=0).reshape(-1)
                        invalid |= ~np.isfinite(features).all(axis=1)
                        valid = ~invalid
                        classification = np.full(len(features), LABEL_NODATA, dtype=np.uint8)
                        probability = np.full(len(features), PROBABILITY_NODATA, dtype=np.float32)
                        if valid.any():
                            predicted = model.predict(features[valid]).astype(np.uint8)
                            classification[valid] = predicted
                            valid_pixels += int(valid.sum())
                            flooded_pixels += int((predicted == 1).sum())
                            if probability_target is not None and class_index is not None:
                                probability[valid] = model.predict_proba(features[valid])[:, class_index]
                        nodata_pixels += int(invalid.sum())
                        shape = (int(window.height), int(window.width))
                        class_target.write(classification.reshape(shape), 1, window=window)
                        if probability_target is not None:
                            probability_target.write(probability.reshape(shape), 1, window=window)
            finally:
                if probability_target is not None:
                    probability_target.close()
    except rasterio.errors.RasterioError as exc:
        raise MLPredictionError(f"Predikcija rastera nije uspela: {exc}") from exc
    except MLTrainingError as exc:
        raise MLPredictionError(str(exc)) from exc
    return PredictionResult(
        classified_raster_path=classified_path.resolve(),
        probability_raster_path=probability_path.resolve() if probability_path else None,
        valid_pixels=valid_pixels,
        flooded_pixels=flooded_pixels,
        nodata_pixels=nodata_pixels,
    )
