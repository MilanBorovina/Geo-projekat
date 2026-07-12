"""Flood-class polygonization, confidence attribution and PostGIS persistence."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import geopandas as gpd
import numpy as np
import rasterio
from rasterio.features import shapes
from rasterio.mask import mask
from shapely.geometry import MultiPolygon, Polygon, mapping, shape
from shapely.ops import unary_union
from shapely.validation import make_valid

from src.database import cursor_context


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_VECTOR_DIRECTORY = PROJECT_ROOT / "outputs" / "vectors"
DEFAULT_METRIC_CRS = "EPSG:32634"


class VectorizationError(RuntimeError):
    """Raised when classified pixels cannot be converted to valid polygons."""


def _valid_polygon(geometry):
    if geometry is None or geometry.is_empty:
        return None
    if not geometry.is_valid:
        try:
            geometry = make_valid(geometry)
        except Exception:
            geometry = geometry.buffer(0)
    if geometry.geom_type == "Polygon":
        return geometry
    if geometry.geom_type == "MultiPolygon":
        return geometry
    polygons = [part for part in getattr(geometry, "geoms", []) if part.geom_type in ("Polygon", "MultiPolygon")]
    return unary_union(polygons) if polygons else None


def _polygonize_flood_blocks(classified_path: Path | str) -> tuple[list[Any], Any]:
    geometries = []
    with rasterio.open(classified_path) as classified:
        if classified.crs is None:
            raise VectorizationError("Klasifikovani raster nema CRS.")
        for _, window in classified.block_windows(1):
            block = classified.read(1, window=window)
            flood_mask = block == 1
            if not flood_mask.any():
                continue
            for geometry_mapping, value in shapes(
                block,
                mask=flood_mask,
                transform=classified.window_transform(window),
                connectivity=8,
            ):
                if int(value) == 1:
                    geometry = _valid_polygon(shape(geometry_mapping))
                    if geometry is not None:
                        geometries.append(geometry)
        return geometries, classified.crs


def _mean_probability(
    probability_dataset: rasterio.io.DatasetReader,
    geometry,
    geometry_crs,
) -> float | None:
    if probability_dataset.crs != geometry_crs:
        temporary = gpd.GeoSeries([geometry], crs=geometry_crs).to_crs(probability_dataset.crs)
        geometry = temporary.iloc[0]
    try:
        values, _ = mask(
            probability_dataset,
            [mapping(geometry)],
            crop=True,
            filled=False,
            indexes=1,
        )
    except ValueError:
        return None
    compressed = values.compressed()
    compressed = compressed[np.isfinite(compressed)]
    compressed = compressed[compressed >= 0]
    return float(compressed.mean()) if compressed.size else None


def _risk_class(area_ha: float, confidence: float | None) -> str:
    if confidence is not None:
        if confidence >= 0.85:
            return "high"
        if confidence >= 0.65:
            return "medium"
        return "low"
    if area_ha >= 100:
        return "high"
    if area_ha >= 10:
        return "medium"
    return "low"


def vectorize_flood_raster(
    classified_raster_path: Path | str,
    *,
    probability_raster_path: Path | str | None = None,
    minimum_area_m2: float = 1_000,
    metric_crs: str | None = None,
    source_raster_name: str | None = None,
    model_name: str = "flood_random_forest",
    output_path: Path | str | None = None,
    dissolve_adjacent: bool = True,
    minimum_confidence: float = 0.0,
    synthetic_demo: bool = False,
) -> gpd.GeoDataFrame:
    """Polygonize class 1, merge neighbours, filter area and save GeoJSON."""
    if minimum_area_m2 < 0:
        raise VectorizationError("Minimalna povrsina ne moze biti negativna.")
    if not 0 <= minimum_confidence <= 1:
        raise VectorizationError("Minimalni confidence mora biti izmedju 0 i 1.")
    classified_raster_path = Path(classified_raster_path)
    raw_geometries, source_crs = _polygonize_flood_blocks(classified_raster_path)
    if not raw_geometries:
        result = gpd.GeoDataFrame(
            columns=[
                "detection_id", "detected_at", "source_raster", "model_name",
                "confidence", "risk_class", "area_m2", "area_ha", "area_km2",
                "synthetic_demo", "geometry",
            ],
            geometry="geometry",
            crs="EPSG:4326",
        )
        return result
    if dissolve_adjacent:
        merged = unary_union(raw_geometries)
        if merged.geom_type == "Polygon":
            geometries = [merged]
        else:
            geometries = [part for part in merged.geoms if part.geom_type == "Polygon"]
    else:
        geometries = [
            part for geometry in raw_geometries
            for part in ([geometry] if geometry.geom_type == "Polygon" else geometry.geoms)
            if part.geom_type == "Polygon"
        ]
    source_frame = gpd.GeoDataFrame(geometry=geometries, crs=source_crs)
    if metric_crs is None:
        metric_crs = source_frame.estimate_utm_crs()
        if metric_crs is None:
            raise VectorizationError("Metricki CRS nije moguce automatski odrediti.")
    metric = source_frame.to_crs(metric_crs)
    metric["area_m2"] = metric.geometry.area.astype(float)
    metric = metric[metric["area_m2"] >= minimum_area_m2].copy()
    if metric.empty:
        result = metric.to_crs(epsg=4326)
        return result
    source_filtered = metric.to_crs(source_crs)
    probability_dataset = (
        rasterio.open(probability_raster_path) if probability_raster_path else None
    )
    try:
        confidences = [
            _mean_probability(probability_dataset, geometry, source_crs)
            if probability_dataset is not None
            else None
            for geometry in source_filtered.geometry
        ]
    finally:
        if probability_dataset is not None:
            probability_dataset.close()

    detected_at = datetime.now(timezone.utc).isoformat()
    source_name = source_raster_name or classified_raster_path.name
    metric = metric.reset_index(drop=True)
    metric["area_ha"] = metric["area_m2"] / 10_000
    metric["area_km2"] = metric["area_m2"] / 1_000_000
    metric["confidence"] = confidences
    if probability_dataset is not None:
        keep = metric["confidence"].fillna(-1) >= minimum_confidence
        metric = metric.loc[keep].copy()
        confidences = list(metric["confidence"])
    if metric.empty:
        return gpd.GeoDataFrame(metric, geometry="geometry", crs=metric_crs).to_crs(4326)
    metric["risk_class"] = [
        _risk_class(area, confidence)
        for area, confidence in zip(metric["area_ha"], confidences)
    ]
    metric["detection_id"] = [f"{model_name}_{index + 1:05d}" for index in range(len(metric))]
    metric["detected_at"] = detected_at
    metric["source_raster"] = source_name
    metric["model_name"] = model_name
    metric["synthetic_demo"] = synthetic_demo
    result = metric.to_crs(epsg=4326)
    result["geometry"] = result.geometry.map(
        lambda geometry: MultiPolygon([geometry])
        if geometry.geom_type == "Polygon"
        else geometry
    )
    ordered = [
        "detection_id", "detected_at", "source_raster", "model_name",
        "confidence", "risk_class", "area_m2", "area_ha", "area_km2",
        "synthetic_demo", "geometry",
    ]
    result = result[ordered]
    if output_path is not None:
        output = Path(output_path)
    else:
        DEFAULT_VECTOR_DIRECTORY.mkdir(parents=True, exist_ok=True)
        output = DEFAULT_VECTOR_DIRECTORY / f"{classified_raster_path.stem}_polygons.geojson"
    output.parent.mkdir(parents=True, exist_ok=True)
    result.to_file(output, driver="GeoJSON")
    return result


def insert_flood_zones(
    zones: gpd.GeoDataFrame,
    *,
    notes: str | None = None,
    detection_name: str | None = None,
    source: str | None = None,
    flood_event_id: int | None = None,
) -> dict[str, int]:
    """Upsert detected MultiPolygon zones into the application flood_zones table."""
    if zones.empty:
        return {"inserted_or_updated": 0}
    if zones.crs is None:
        raise VectorizationError("Detektovane zone nemaju CRS.")
    prepared = zones.to_crs(epsg=4326).copy()
    invalid = prepared.geometry.isna() | prepared.geometry.is_empty | ~prepared.geometry.is_valid
    if invalid.any():
        raise VectorizationError("Detektovane zone sadrze neispravne geometrije.")
    default_notes = notes or "ML detekcija; proveriti pre operativne upotrebe."
    with cursor_context() as cursor:
        for _, row in prepared.iterrows():
            geometry = row.geometry
            if geometry.geom_type == "Polygon":
                geometry = MultiPolygon([geometry])
            detection_id = str(row.get("detection_id") or f"ml_zone_{row.name}")
            zone_name = f"{detection_name}_{row.name + 1:05d}" if detection_name else detection_id
            row_source = str(source or row.get("source_raster") or "ML raster")
            confidence = row.get("confidence")
            confidence = None if confidence is None or np.isnan(confidence) else float(confidence)
            area_ha = float(row.get("area_ha", 0))
            detected_at = row.get("detected_at") or datetime.now(timezone.utc)
            synthetic = bool(row.get("synthetic_demo", False))
            row_notes = (
                f"{default_notes} Synthetic demonstration result."
                if synthetic else default_notes
            )
            cursor.execute(
                """
                INSERT INTO flood_zones
                    (flood_event_id, zone_name, risk_class, source, confidence,
                     area_ha, detected_at, notes, geom)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s,
                        ST_Multi(ST_GeomFromText(%s, 4326)))
                ON CONFLICT (zone_name) DO UPDATE SET
                    risk_class = EXCLUDED.risk_class,
                    source = EXCLUDED.source,
                    confidence = EXCLUDED.confidence,
                    area_ha = EXCLUDED.area_ha,
                    detected_at = EXCLUDED.detected_at,
                    notes = EXCLUDED.notes,
                    geom = EXCLUDED.geom;
                """,
                (
                    flood_event_id,
                    zone_name,
                    str(row["risk_class"]),
                    row_source,
                    confidence,
                    area_ha,
                    detected_at,
                    row_notes,
                    geometry.wkt,
                ),
            )
    return {"inserted_or_updated": len(prepared)}
