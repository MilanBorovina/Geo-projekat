"""Random Forest pixel sampling, training, evaluation and demo data generation."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import json
import os
from pathlib import Path
from typing import Any, Mapping, Sequence

import joblib

PROJECT_ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("MPLCONFIGDIR", str(PROJECT_ROOT / ".matplotlib"))
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import rasterio
from rasterio.enums import Resampling
from rasterio.transform import from_origin
from rasterio.warp import reproject
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
    jaccard_score,
    precision_score,
    recall_score,
)
from sklearn.model_selection import train_test_split


DEFAULT_MODEL_DIRECTORY = PROJECT_ROOT / "models"
DEFAULT_METRICS_DIRECTORY = PROJECT_ROOT / "outputs" / "metrics"
DEFAULT_FIGURES_DIRECTORY = PROJECT_ROOT / "outputs" / "figures"
DEFAULT_DEMO_DIRECTORY = PROJECT_ROOT / "data" / "raw" / "raster" / "demo"
SEMANTIC_BANDS = ("blue", "green", "red", "nir", "swir1")
LABEL_NODATA = 255
EPSILON = 1e-6


class MLTrainingError(RuntimeError):
    """Raised when raster/mask inputs cannot produce a valid training set."""


@dataclass(frozen=True)
class ChannelMapping:
    """One-based raster-band mapping to Sentinel-style semantic names."""

    blue: int | None = None
    green: int | None = None
    red: int | None = None
    nir: int | None = None
    swir1: int | None = None

    def as_dict(self) -> dict[str, int]:
        """Return only configured semantic bands."""
        return {
            name: value
            for name, value in asdict(self).items()
            if value is not None
        }

    @classmethod
    def from_mapping(cls, mapping: Mapping[str, int | None] | None) -> "ChannelMapping":
        """Build a validated mapping from UI/JSON data."""
        if mapping is None:
            return cls()
        normalized = {str(key).lower(): value for key, value in mapping.items()}
        unknown = sorted(set(normalized) - set(SEMANTIC_BANDS))
        if unknown:
            raise MLTrainingError(f"Nepoznata znacenja kanala: {', '.join(unknown)}")
        return cls(**{name: normalized.get(name) for name in SEMANTIC_BANDS})

    def validate(self, band_count: int) -> None:
        """Ensure configured one-based band numbers exist and are unique."""
        configured = self.as_dict()
        invalid = {
            name: number
            for name, number in configured.items()
            if not isinstance(number, int) or number < 1 or number > band_count
        }
        if invalid:
            raise MLTrainingError(
                f"Mapiranje kanala je van opsega 1-{band_count}: {invalid}"
            )
        if len(set(configured.values())) != len(configured):
            raise MLTrainingError("Jedan raster kanal ne moze imati vise znacenja.")


@dataclass(frozen=True)
class TrainingResult:
    """Training metrics, sample counts and every saved artifact path."""

    metrics: dict[str, Any]
    class_counts: dict[int, int]
    feature_names: tuple[str, ...]
    model_path: Path
    configuration_path: Path
    metrics_json_path: Path
    metrics_csv_path: Path
    confusion_matrix_path: Path
    feature_importance_csv_path: Path
    feature_importance_png_path: Path


def validate_raster_mask(
    raster_path: Path | str,
    mask_path: Path | str,
) -> dict[str, Any]:
    """Validate CRS, shape, transform and label values before training."""
    try:
        with rasterio.open(raster_path) as raster, rasterio.open(mask_path) as labels:
            errors = []
            if raster.crs is None:
                errors.append("Satelitski raster nema CRS.")
            if labels.crs is None:
                errors.append("Label maska nema CRS.")
            if raster.crs != labels.crs:
                errors.append("Raster i maska nemaju isti CRS.")
            if raster.width != labels.width or raster.height != labels.height:
                errors.append("Raster i maska nemaju istu sirinu i visinu.")
            if not raster.transform.almost_equals(labels.transform):
                errors.append("Raster i maska nemaju isti affine transform.")
            if labels.count != 1:
                errors.append("Label maska mora imati tacno jedan kanal.")
            if raster.count < 1:
                errors.append("Satelitski raster nema kanale.")
            if errors:
                raise MLTrainingError(" ".join(errors))
            present: set[int] = set()
            valid_pixels = 0
            for _, window in labels.block_windows(1):
                block = labels.read(1, window=window)
                values = np.unique(block)
                present.update(int(value) for value in values if value != LABEL_NODATA)
                valid_pixels += int(np.isin(block, (0, 1)).sum())
            unexpected = present - {0, 1}
            if unexpected:
                raise MLTrainingError(f"Maska sadrzi nedozvoljene klase: {sorted(unexpected)}")
            if present != {0, 1}:
                raise MLTrainingError("Maska mora sadrzati obe klase 0 i 1.")
            if valid_pixels == 0:
                raise MLTrainingError("Maska nema validnih trening piksela.")
            return {
                "crs": str(raster.crs),
                "width": raster.width,
                "height": raster.height,
                "band_count": raster.count,
                "transform": tuple(raster.transform),
                "valid_label_pixels": valid_pixels,
                "classes": sorted(present),
            }
    except rasterio.errors.RasterioError as exc:
        raise MLTrainingError(f"Raster ili maska ne mogu da se otvore: {exc}") from exc


def align_mask_to_raster(
    raster_path: Path | str,
    mask_path: Path | str,
    output_path: Path | str,
) -> Path:
    """Align a label mask to the raster grid using nearest-neighbour resampling."""
    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(raster_path) as raster, rasterio.open(mask_path) as labels:
        if raster.crs is None or labels.crs is None:
            raise MLTrainingError("Poravnanje zahteva CRS na rasteru i maski.")
        profile = labels.profile.copy()
        profile.update(
            crs=raster.crs,
            transform=raster.transform,
            width=raster.width,
            height=raster.height,
            count=1,
            dtype="uint8",
            nodata=LABEL_NODATA,
            compress="deflate",
        )
        with rasterio.open(output, "w", **profile) as target:
            destination = np.full(
                (raster.height, raster.width), LABEL_NODATA, dtype=np.uint8
            )
            reproject(
                source=rasterio.band(labels, 1),
                destination=destination,
                src_transform=labels.transform,
                src_crs=labels.crs,
                src_nodata=labels.nodata if labels.nodata is not None else LABEL_NODATA,
                dst_transform=raster.transform,
                dst_crs=raster.crs,
                dst_nodata=LABEL_NODATA,
                resampling=Resampling.nearest,
            )
            target.write(destination, 1)
    return output.resolve()


def build_feature_matrix(
    band_data: np.ndarray,
    channel_mapping: ChannelMapping | Mapping[str, int | None] | None,
    *,
    selected_bands: Sequence[int] | None = None,
    use_ndwi: bool = True,
    use_mndwi: bool = True,
    use_ndvi: bool = True,
) -> tuple[np.ndarray, tuple[str, ...]]:
    """Flatten all bands and append NDWI/MNDWI/NDVI when inputs exist."""
    if band_data.ndim != 3:
        raise MLTrainingError("Band podaci moraju imati oblik (kanali, visina, sirina).")
    mapping = (
        channel_mapping
        if isinstance(channel_mapping, ChannelMapping)
        else ChannelMapping.from_mapping(channel_mapping)
    )
    mapping.validate(band_data.shape[0])
    selected = tuple(selected_bands or range(1, band_data.shape[0] + 1))
    if not selected or len(set(selected)) != len(selected):
        raise MLTrainingError("Izaberite najmanje jedan jedinstven raster kanal.")
    if min(selected) < 1 or max(selected) > band_data.shape[0]:
        raise MLTrainingError("Izabrani raster kanal je van opsega.")
    reverse = {number: name for name, number in mapping.as_dict().items()}
    features = []
    names = []
    data = band_data.astype("float32", copy=False)
    for band_number in selected:
        features.append(data[band_number - 1].reshape(-1))
        names.append(reverse.get(band_number, f"band_{band_number}"))

    semantic = {
        name: data[number - 1].reshape(-1)
        for name, number in mapping.as_dict().items()
    }

    def normalized_difference(first: np.ndarray, second: np.ndarray) -> np.ndarray:
        denominator = first + second
        safe_denominator = np.where(
            np.abs(denominator) < EPSILON,
            np.where(denominator < 0, -EPSILON, EPSILON),
            denominator,
        )
        return (first - second) / safe_denominator

    if use_ndwi and "green" in semantic and "nir" in semantic:
        features.append(normalized_difference(semantic["green"], semantic["nir"]))
        names.append("ndwi")
    if use_mndwi and "green" in semantic and "swir1" in semantic:
        features.append(normalized_difference(semantic["green"], semantic["swir1"]))
        names.append("mndwi")
    if use_ndvi and "nir" in semantic and "red" in semantic:
        features.append(normalized_difference(semantic["nir"], semantic["red"]))
        names.append("ndvi")
    return np.column_stack(features).astype("float32"), tuple(names)


def _priority_sample(
    current_x: np.ndarray | None,
    current_keys: np.ndarray | None,
    new_x: np.ndarray,
    rng: np.random.Generator,
    capacity: int,
) -> tuple[np.ndarray, np.ndarray]:
    """Keep a uniform fixed-size sample using independent random priorities."""
    new_keys = rng.random(len(new_x))
    combined_x = new_x if current_x is None else np.vstack((current_x, new_x))
    combined_keys = new_keys if current_keys is None else np.concatenate((current_keys, new_keys))
    if len(combined_keys) > capacity:
        indices = np.argpartition(combined_keys, capacity - 1)[:capacity]
        return combined_x[indices], combined_keys[indices]
    return combined_x, combined_keys


def collect_balanced_training_samples(
    raster_path: Path | str,
    mask_path: Path | str,
    channel_mapping: ChannelMapping | Mapping[str, int | None] | None,
    *,
    max_training_pixels: int = 100_000,
    random_state: int = 42,
    selected_bands: Sequence[int] | None = None,
    use_ndwi: bool = True,
    use_mndwi: bool = True,
    use_ndvi: bool = True,
    balance_classes: bool = True,
) -> tuple[np.ndarray, np.ndarray, tuple[str, ...], dict[int, int]]:
    """Read aligned windows and retain a balanced bounded sample per class."""
    metadata = validate_raster_mask(raster_path, mask_path)
    if max_training_pixels < 20:
        raise MLTrainingError("Maksimalan broj trening piksela mora biti najmanje 20.")
    mapping = (
        channel_mapping
        if isinstance(channel_mapping, ChannelMapping)
        else ChannelMapping.from_mapping(channel_mapping)
    )
    mapping.validate(metadata["band_count"])
    capacity = max_training_pixels // 2 if balance_classes else max_training_pixels
    rng = np.random.default_rng(random_state)
    samples: dict[int, np.ndarray | None] = {0: None, 1: None}
    priorities: dict[int, np.ndarray | None] = {0: None, 1: None}
    feature_names: tuple[str, ...] = ()

    with rasterio.open(raster_path) as raster, rasterio.open(mask_path) as labels:
        for _, window in raster.block_windows(1):
            band_block = raster.read(window=window, masked=True)
            label_block = labels.read(1, window=window)
            feature_block, feature_names = build_feature_matrix(
                band_block.filled(np.nan), mapping,
                selected_bands=selected_bands,
                use_ndwi=use_ndwi,
                use_mndwi=use_mndwi,
                use_ndvi=use_ndvi,
            )
            raster_invalid = np.ma.getmaskarray(band_block).any(axis=0).reshape(-1)
            label_flat = label_block.reshape(-1)
            finite = np.isfinite(feature_block).all(axis=1)
            valid = (~raster_invalid) & finite & np.isin(label_flat, (0, 1))
            for class_value in (0, 1):
                class_features = feature_block[valid & (label_flat == class_value)]
                if class_features.size:
                    samples[class_value], priorities[class_value] = _priority_sample(
                        samples[class_value],
                        priorities[class_value],
                        class_features,
                        rng,
                        capacity,
                    )
    if samples[0] is None or samples[1] is None:
        raise MLTrainingError("Posle uklanjanja NoData/NaN vrednosti nisu ostale obe klase.")
    if balance_classes:
        class_sizes = {value: min(len(samples[value]), capacity) for value in (0, 1)}
        shared = min(min(class_sizes.values()), max_training_pixels // 2)
        class_sizes = {0: shared, 1: shared}
    else:
        available = len(samples[0]) + len(samples[1])
        class_sizes = {
            value: min(len(samples[value]), max(2, int(max_training_pixels * len(samples[value]) / available)))
            for value in (0, 1)
        }
    if min(class_sizes.values()) < 2:
        raise MLTrainingError("Nema dovoljno validnih piksela u obe klase.")
    class_zero = samples[0][:class_sizes[0]]
    class_one = samples[1][:class_sizes[1]]
    x = np.vstack((class_zero, class_one))
    y = np.concatenate(
        (np.zeros(len(class_zero), dtype=np.uint8), np.ones(len(class_one), dtype=np.uint8))
    )
    order = rng.permutation(len(y))
    counts = {0: len(class_zero), 1: len(class_one)}
    return x[order], y[order], feature_names, counts


def _json_default(value: Any) -> Any:
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating,)):
        return float(value)
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, Path):
        return str(value)
    raise TypeError(f"Vrednost nije JSON serijalizabilna: {type(value)}")


def train_random_forest(
    raster_path: Path | str,
    mask_path: Path | str,
    channel_mapping: ChannelMapping | Mapping[str, int | None] | None,
    *,
    model_name: str = "flood_random_forest",
    n_estimators: int = 200,
    max_depth: int | None = None,
    min_samples_leaf: int = 2,
    max_training_pixels: int = 100_000,
    test_size: float = 0.2,
    random_state: int = 42,
    model_directory: Path | str = DEFAULT_MODEL_DIRECTORY,
    metrics_directory: Path | str = DEFAULT_METRICS_DIRECTORY,
    figures_directory: Path | str = DEFAULT_FIGURES_DIRECTORY,
    synthetic_demo: bool = False,
    selected_bands: Sequence[int] | None = None,
    use_ndwi: bool = True,
    use_mndwi: bool = True,
    use_ndvi: bool = True,
    balance_classes: bool = True,
) -> TrainingResult:
    """Train/evaluate RandomForestClassifier and save all required artifacts."""
    if n_estimators <= 0 or min_samples_leaf <= 0:
        raise MLTrainingError("Hiperparametri moraju biti pozitivni.")
    if not 0 < test_size < 1:
        raise MLTrainingError("test_size mora biti izmedju 0 i 1.")
    mapping = (
        channel_mapping
        if isinstance(channel_mapping, ChannelMapping)
        else ChannelMapping.from_mapping(channel_mapping)
    )
    x, y, feature_names, class_counts = collect_balanced_training_samples(
        raster_path,
        mask_path,
        mapping,
        max_training_pixels=max_training_pixels,
        random_state=random_state,
        selected_bands=selected_bands,
        use_ndwi=use_ndwi,
        use_mndwi=use_mndwi,
        use_ndvi=use_ndvi,
        balance_classes=balance_classes,
    )
    x_train, x_test, y_train, y_test = train_test_split(
        x,
        y,
        test_size=test_size,
        stratify=y,
        random_state=random_state,
    )
    model = RandomForestClassifier(
        n_estimators=n_estimators,
        max_depth=max_depth,
        min_samples_leaf=min_samples_leaf,
        class_weight="balanced" if balance_classes else None,
        n_jobs=-1,
        random_state=random_state,
    )
    model.fit(x_train, y_train)
    predictions = model.predict(x_test)
    matrix = confusion_matrix(y_test, predictions, labels=[0, 1])
    report = classification_report(
        y_test,
        predictions,
        labels=[0, 1],
        target_names=["non_flooded", "flooded"],
        output_dict=True,
        zero_division=0,
    )
    source_metadata = validate_raster_mask(raster_path, mask_path)
    feature_options = {
        "selected_bands": list(selected_bands or range(1, source_metadata["band_count"] + 1)),
        "use_ndwi": use_ndwi,
        "use_mndwi": use_mndwi,
        "use_ndvi": use_ndvi,
        "balance_classes": balance_classes,
    }
    metrics = {
        "accuracy": accuracy_score(y_test, predictions),
        "precision": precision_score(y_test, predictions, zero_division=0),
        "recall": recall_score(y_test, predictions, zero_division=0),
        "f1": f1_score(y_test, predictions, zero_division=0),
        "iou_jaccard": jaccard_score(y_test, predictions, zero_division=0),
        "confusion_matrix": matrix.tolist(),
        "classification_report": report,
        "train_pixels": len(y_train),
        "test_pixels": len(y_test),
        "class_counts": class_counts,
        "synthetic_demo": synthetic_demo,
        "feature_options": feature_options,
    }

    model_directory = Path(model_directory)
    metrics_directory = Path(metrics_directory)
    figures_directory = Path(figures_directory)
    for directory in (model_directory, metrics_directory, figures_directory):
        directory.mkdir(parents=True, exist_ok=True)
    model_path = model_directory / f"{model_name}.joblib"
    configuration_path = model_directory / f"{model_name}_config.json"
    metrics_json_path = metrics_directory / f"{model_name}_metrics.json"
    metrics_csv_path = metrics_directory / f"{model_name}_metrics.csv"
    confusion_path = figures_directory / f"{model_name}_confusion_matrix.png"
    importance_csv_path = metrics_directory / f"{model_name}_feature_importance.csv"
    importance_png_path = figures_directory / f"{model_name}_feature_importance.png"

    configuration = {
        "model_name": model_name,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "channel_mapping": mapping.as_dict(),
        "feature_names": list(feature_names),
        "raster_band_count": source_metadata["band_count"],
        "feature_options": feature_options,
        "label_values": {"non_flooded": 0, "flooded": 1, "nodata": 255},
        "hyperparameters": model.get_params(),
        "source_raster": str(Path(raster_path).resolve()),
        "source_mask": str(Path(mask_path).resolve()),
        "synthetic_demo": synthetic_demo,
    }
    bundle = {
        "model": model,
        "configuration": configuration,
        "feature_names": feature_names,
        "channel_mapping": mapping.as_dict(),
        "raster_band_count": source_metadata["band_count"],
        "feature_options": feature_options,
    }
    joblib.dump(bundle, model_path)
    configuration_path.write_text(
        json.dumps(configuration, indent=2, default=_json_default), encoding="utf-8"
    )
    metrics_json_path.write_text(
        json.dumps(metrics, indent=2, default=_json_default), encoding="utf-8"
    )
    scalar_metrics = {
        key: value for key, value in metrics.items()
        if isinstance(value, (int, float, np.integer, np.floating))
    }
    pd.DataFrame([scalar_metrics]).to_csv(metrics_csv_path, index=False)

    figure, axis = plt.subplots(figsize=(5, 4))
    image = axis.imshow(matrix, cmap="Blues")
    for row in range(2):
        for column in range(2):
            axis.text(column, row, str(matrix[row, column]), ha="center", va="center")
    axis.set(
        xticks=[0, 1], yticks=[0, 1],
        xticklabels=["0", "1"], yticklabels=["0", "1"],
        xlabel="Predikcija", ylabel="Stvarna klasa", title="Confusion matrix",
    )
    figure.colorbar(image, ax=axis)
    figure.tight_layout()
    figure.savefig(confusion_path, dpi=160)
    plt.close(figure)

    importance = pd.DataFrame(
        {"feature": feature_names, "importance": model.feature_importances_}
    ).sort_values("importance", ascending=False)
    importance.to_csv(importance_csv_path, index=False)
    figure, axis = plt.subplots(figsize=(8, max(4, len(importance) * 0.4)))
    axis.barh(importance["feature"], importance["importance"], color="#246BCE")
    axis.invert_yaxis()
    axis.set(xlabel="Importance", title="Random Forest feature importance")
    figure.tight_layout()
    figure.savefig(importance_png_path, dpi=160)
    plt.close(figure)

    return TrainingResult(
        metrics=metrics,
        class_counts=class_counts,
        feature_names=feature_names,
        model_path=model_path.resolve(),
        configuration_path=configuration_path.resolve(),
        metrics_json_path=metrics_json_path.resolve(),
        metrics_csv_path=metrics_csv_path.resolve(),
        confusion_matrix_path=confusion_path.resolve(),
        feature_importance_csv_path=importance_csv_path.resolve(),
        feature_importance_png_path=importance_png_path.resolve(),
    )


def generate_synthetic_demo_data(
    directory: Path | str = DEFAULT_DEMO_DIRECTORY,
    *,
    width: int = 256,
    height: int = 224,
    random_state: int = 42,
) -> tuple[Path, Path, ChannelMapping]:
    """Create a clearly tagged synthetic 5-band raster and aligned label mask."""
    output = Path(directory)
    output.mkdir(parents=True, exist_ok=True)
    raster_path = output / "synthetic_demo_multiband.tif"
    mask_path = output / "synthetic_demo_labels.tif"
    rng = np.random.default_rng(random_state)
    rows, columns = np.mgrid[0:height, 0:width]
    x = columns / max(1, width - 1)
    y = rows / max(1, height - 1)
    river = np.abs(y - (0.5 + 0.09 * np.sin(x * np.pi * 4))) < 0.055
    flood_pool = ((x - 0.62) ** 2 / 0.15 ** 2 + (y - 0.48) ** 2 / 0.2 ** 2) < 1
    flooded = river | flood_pool
    cloud = ((x - 0.18) ** 2 + (y - 0.2) ** 2) < 0.025 ** 2
    border = (rows < 3) | (rows >= height - 3) | (columns < 3) | (columns >= width - 3)
    nodata_mask = cloud | border

    noise = lambda scale: rng.normal(0, scale, size=(height, width)).astype("float32")
    blue = np.where(flooded, 0.18, 0.12 + 0.04 * x) + noise(0.015)
    green = np.where(flooded, 0.55, 0.28 + 0.08 * y) + noise(0.02)
    red = np.where(flooded, 0.10, 0.24 + 0.06 * x) + noise(0.018)
    nir = np.where(flooded, 0.07, 0.58 - 0.12 * y) + noise(0.025)
    swir1 = np.where(flooded, 0.05, 0.36 + 0.05 * x) + noise(0.02)
    data = np.clip(np.stack((blue, green, red, nir, swir1)), 0, 1).astype("float32")
    raster_nodata = -9999.0
    data[:, nodata_mask] = raster_nodata
    labels = flooded.astype(np.uint8)
    labels[nodata_mask] = LABEL_NODATA
    transform = from_origin(500_000, 5_000_000, 20, 20)
    profile = {
        "driver": "GTiff", "width": width, "height": height, "count": 5,
        "dtype": "float32", "crs": "EPSG:32634", "transform": transform,
        "nodata": raster_nodata, "compress": "deflate", "tiled": True,
        "blockxsize": 64, "blockysize": 64,
    }
    with rasterio.open(raster_path, "w", **profile) as target:
        target.write(data)
        for band_number, name in enumerate(SEMANTIC_BANDS, start=1):
            target.set_band_description(band_number, name)
        target.update_tags(
            SYNTHETIC_DEMO="true",
            DISCLAIMER="Synthetic demonstration data; not an official satellite image.",
        )
    mask_profile = profile.copy()
    mask_profile.update(count=1, dtype="uint8", nodata=LABEL_NODATA)
    with rasterio.open(mask_path, "w", **mask_profile) as target:
        target.write(labels, 1)
        target.set_band_description(1, "flood_label_0_1_255")
        target.update_tags(
            SYNTHETIC_DEMO="true",
            DISCLAIMER="Synthetic demonstration labels; not official flood observations.",
        )
    return raster_path.resolve(), mask_path.resolve(), ChannelMapping(1, 2, 3, 4, 5)
