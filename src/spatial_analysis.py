"""CRS-safe GeoPandas overlay operations and spatial queries."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from typing import Any, Mapping

import geopandas as gpd
import pandas as pd
from shapely.geometry import GeometryCollection
from shapely.ops import unary_union
from shapely.validation import make_valid


DEFAULT_METRIC_CRS = "EPSG:32634"
SPATIAL_PREDICATES = ("within", "contains", "intersects", "overlaps", "touches", "crosses")


class SpatialAnalysisError(RuntimeError):
    """Raised when an analysis input or operation is invalid."""


@dataclass(frozen=True)
class AnalysisResult:
    """One spatial result with operation metadata and area totals."""

    operation: str
    description: str
    data: gpd.GeoDataFrame
    first_input_count: int
    second_input_count: int

    @property
    def result_count(self) -> int:
        """Return the number of result features."""
        return len(self.data)

    @property
    def total_area_m2(self) -> float:
        """Return the sum of result-feature areas in square metres."""
        if self.data.empty or "area_m2" not in self.data:
            return 0.0
        return float(self.data["area_m2"].fillna(0).sum())

    @property
    def total_area_ha(self) -> float:
        return self.total_area_m2 / 10_000

    @property
    def total_area_km2(self) -> float:
        return self.total_area_m2 / 1_000_000


def _repair(geometry):
    if geometry is None or geometry.is_empty or geometry.is_valid:
        return geometry
    try:
        return make_valid(geometry)
    except Exception:
        return geometry.buffer(0)


def prepare_layer(
    frame: gpd.GeoDataFrame,
    *,
    target_crs: str | None = None,
    drop_empty: bool = True,
) -> gpd.GeoDataFrame:
    """Validate/repair a layer and optionally reproject it."""
    if not isinstance(frame, gpd.GeoDataFrame):
        raise SpatialAnalysisError("Ulaz mora biti GeoDataFrame.")
    if frame.crs is None:
        raise SpatialAnalysisError("Ulazni sloj nema CRS.")
    prepared = frame.copy()
    prepared[prepared.geometry.name] = prepared.geometry.apply(_repair)
    if drop_empty:
        prepared = prepared[
            ~prepared.geometry.isna() & ~prepared.geometry.is_empty
        ].copy()
    if target_crs:
        try:
            prepared = prepared.to_crs(target_crs)
        except Exception as exc:
            raise SpatialAnalysisError(f"CRS nije moguce primeniti: {target_crs}") from exc
    return prepared


def filter_layer(
    frame: gpd.GeoDataFrame,
    filters: Mapping[str, Any] | None = None,
) -> gpd.GeoDataFrame:
    """Apply validated equality or case-insensitive contains filters."""
    if not filters:
        return frame.copy()
    result = frame.copy()
    for key, value in filters.items():
        column, separator, operator = key.partition("__")
        operator = operator if separator else "eq"
        if column not in result.columns or column == result.geometry.name:
            raise SpatialAnalysisError(f"Kolona filtera nije dozvoljena: {column}")
        if operator == "eq":
            result = result[result[column] == value]
        elif operator == "contains":
            result = result[
                result[column].astype(str).str.contains(str(value), case=False, na=False)
            ]
        else:
            raise SpatialAnalysisError(f"Operator filtera nije podrzan: {operator}")
    return result.copy()


def add_area_columns(
    frame: gpd.GeoDataFrame,
    metric_crs: str = DEFAULT_METRIC_CRS,
) -> gpd.GeoDataFrame:
    """Add square-metre, hectare and square-kilometre area columns."""
    if frame.empty:
        result = frame.to_crs(epsg=4326).copy()
        for column in ("area_m2", "area_ha", "area_km2"):
            result[column] = pd.Series(dtype="float64")
        return result
    metric = prepare_layer(frame, target_crs=metric_crs)
    areas = metric.geometry.area.astype(float)
    result = metric.to_crs(epsg=4326)
    result["area_m2"] = areas.to_numpy()
    result["area_ha"] = result["area_m2"] / 10_000
    result["area_km2"] = result["area_m2"] / 1_000_000
    return result.reset_index(drop=True)


def exportable_geodataframe(frame: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """Normalize non-GeoJSON attribute scalars while preserving geometry/CRS."""
    exportable = frame.copy()
    geometry_name = exportable.geometry.name
    for column in exportable.columns:
        if column == geometry_name:
            continue
        if pd.api.types.is_datetime64_any_dtype(exportable[column]):
            exportable[column] = exportable[column].map(
                lambda value: None if pd.isna(value) else value.isoformat()
            )
        elif exportable[column].dtype == "object":
            exportable[column] = exportable[column].map(
                lambda value: value.isoformat()
                if isinstance(value, (date, datetime))
                else value
                if value is None or isinstance(value, (str, int, float, bool))
                else str(value)
            )
    return exportable


def _result(
    operation: str,
    description: str,
    data: gpd.GeoDataFrame,
    first_count: int,
    second_count: int,
    metric_crs: str,
) -> AnalysisResult:
    return AnalysisResult(
        operation,
        description,
        add_area_columns(data, metric_crs),
        first_count,
        second_count,
    )


def clip_layer(
    features: gpd.GeoDataFrame,
    area_of_interest: gpd.GeoDataFrame,
    *,
    metric_crs: str = DEFAULT_METRIC_CRS,
) -> AnalysisResult:
    """Clip buildings, settlements or any features by an AOI polygon."""
    left = prepare_layer(features, target_crs=metric_crs)
    aoi = prepare_layer(area_of_interest, target_crs=metric_crs)
    if aoi.empty:
        raise SpatialAnalysisError("Podrucje interesa je prazno.")
    clipped = gpd.clip(left, aoi)
    return _result("clip", "Isecanje prvog sloja podrucjem interesa.", clipped,
                   len(left), len(aoi), metric_crs)


def buffer_layer(
    features: gpd.GeoDataFrame,
    distance_m: float,
    *,
    metric_crs: str = DEFAULT_METRIC_CRS,
    dissolve: bool = False,
    operation: str = "buffer",
) -> AnalysisResult:
    """Create metric buffers around input geometries."""
    if distance_m <= 0:
        raise SpatialAnalysisError("Rastojanje buffera mora biti vece od nule.")
    metric = prepare_layer(features, target_crs=metric_crs)
    buffered = metric.copy()
    buffered[buffered.geometry.name] = metric.geometry.buffer(distance_m)
    if dissolve and not buffered.empty:
        buffered = gpd.GeoDataFrame(
            {"distance_m": [distance_m]},
            geometry=[unary_union(buffered.geometry.tolist())],
            crs=metric_crs,
        )
    return _result(operation, f"Buffer zona od {distance_m:g} m.", buffered,
                   len(metric), 0, metric_crs)


def river_protection_buffer(
    rivers: gpd.GeoDataFrame,
    distance_m: float,
    *,
    metric_crs: str = DEFAULT_METRIC_CRS,
) -> AnalysisResult:
    """Create a protective buffer around rivers."""
    return buffer_layer(
        rivers, distance_m, metric_crs=metric_crs,
        operation="river_buffer",
    )


def station_influence_buffer(
    stations: gpd.GeoDataFrame,
    distance_m: float,
    *,
    metric_crs: str = DEFAULT_METRIC_CRS,
) -> AnalysisResult:
    """Create an influence buffer around monitoring stations."""
    return buffer_layer(
        stations, distance_m, metric_crs=metric_crs,
        operation="station_buffer",
    )


def intersection_layers(
    first: gpd.GeoDataFrame,
    second: gpd.GeoDataFrame,
    *,
    metric_crs: str = DEFAULT_METRIC_CRS,
) -> AnalysisResult:
    """Return geometric intersections and attributes from both layers."""
    left = prepare_layer(first, target_crs=metric_crs)
    right = prepare_layer(second, target_crs=metric_crs)
    intersected = gpd.overlay(left, right, how="intersection", keep_geom_type=False)
    return _result("intersection", "Geometrijski presek dva sloja.", intersected,
                   len(left), len(right), metric_crs)


def union_flood_zones(
    first: gpd.GeoDataFrame,
    second: gpd.GeoDataFrame | None = None,
    *,
    metric_crs: str = DEFAULT_METRIC_CRS,
) -> AnalysisResult:
    """Dissolve one or two flood-zone layers into a unified geometry."""
    left = prepare_layer(first, target_crs=metric_crs)
    frames = [left]
    second_count = 0
    if second is not None:
        right = prepare_layer(second, target_crs=metric_crs)
        frames.append(right)
        second_count = len(right)
    geometries = [geometry for frame in frames for geometry in frame.geometry]
    union_geometry = unary_union(geometries) if geometries else GeometryCollection()
    unioned = gpd.GeoDataFrame(
        {"source_feature_count": [sum(len(frame) for frame in frames)]},
        geometry=[union_geometry],
        crs=metric_crs,
    )
    return _result("union", "Spajanje poplavnih zona u jednu geometriju.", unioned,
                   len(left), second_count, metric_crs)


def difference_safe_area(
    area_of_interest: gpd.GeoDataFrame,
    flood_zones: gpd.GeoDataFrame,
    *,
    metric_crs: str = DEFAULT_METRIC_CRS,
) -> AnalysisResult:
    """Subtract flood zones from an AOI to obtain a safe area."""
    aoi = prepare_layer(area_of_interest, target_crs=metric_crs)
    hazards = prepare_layer(flood_zones, target_crs=metric_crs)
    difference = gpd.overlay(aoi, hazards, how="difference", keep_geom_type=False)
    return _result("difference", "Podrucje interesa bez poplavnih zona.", difference,
                   len(aoi), len(hazards), metric_crs)


def symmetric_difference_layers(
    first: gpd.GeoDataFrame,
    second: gpd.GeoDataFrame,
    *,
    metric_crs: str = DEFAULT_METRIC_CRS,
) -> AnalysisResult:
    """Return areas belonging exclusively to one of two layers."""
    left = prepare_layer(first, target_crs=metric_crs)
    right = prepare_layer(second, target_crs=metric_crs)
    difference = gpd.overlay(
        left, right, how="symmetric_difference", keep_geom_type=False
    )
    return _result(
        "symmetric_difference",
        "Delovi koji pripadaju samo jednom od dva sloja.",
        difference,
        len(left),
        len(right),
        metric_crs,
    )


def _prefix_right_attributes(frame: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    geometry_name = frame.geometry.name
    return frame.rename(
        columns={
            column: f"right_{column}"
            for column in frame.columns
            if column != geometry_name
        }
    )


def spatial_relation_query(
    first: gpd.GeoDataFrame,
    second: gpd.GeoDataFrame,
    predicate: str,
    *,
    metric_crs: str = DEFAULT_METRIC_CRS,
) -> AnalysisResult:
    """Execute within/contains/intersects/overlaps/touches/crosses relation."""
    if predicate not in SPATIAL_PREDICATES:
        raise SpatialAnalysisError(f"Nepodrzana prostorna relacija: {predicate}")
    left = prepare_layer(first, target_crs=metric_crs)
    right = _prefix_right_attributes(prepare_layer(second, target_crs=metric_crs))
    joined = gpd.sjoin(left, right, how="inner", predicate=predicate)
    joined = joined.drop(columns=["index_right"], errors="ignore")
    return _result(predicate, f"Prostorna relacija: {predicate}.", joined,
                   len(left), len(right), metric_crs)


def nearest_query(
    first: gpd.GeoDataFrame,
    second: gpd.GeoDataFrame,
    *,
    max_distance_m: float | None = None,
    metric_crs: str = DEFAULT_METRIC_CRS,
) -> AnalysisResult:
    """Attach the nearest second-layer feature to each first-layer feature."""
    if max_distance_m is not None and max_distance_m <= 0:
        raise SpatialAnalysisError("Maksimalno rastojanje mora biti vece od nule.")
    left = prepare_layer(first, target_crs=metric_crs)
    right = _prefix_right_attributes(prepare_layer(second, target_crs=metric_crs))
    joined = gpd.sjoin_nearest(
        left,
        right,
        how="left",
        max_distance=max_distance_m,
        distance_col="distance_m",
    ).drop(columns=["index_right"], errors="ignore")
    return _result("nearest", "Najblizi objekat drugog sloja.", joined,
                   len(left), len(right), metric_crs)


def distance_within_query(
    first: gpd.GeoDataFrame,
    second: gpd.GeoDataFrame,
    distance_m: float,
    *,
    metric_crs: str = DEFAULT_METRIC_CRS,
) -> AnalysisResult:
    """Return all first/second feature pairs within a metric distance."""
    if distance_m <= 0:
        raise SpatialAnalysisError("Rastojanje mora biti vece od nule.")
    left = prepare_layer(first, target_crs=metric_crs)
    raw_right = prepare_layer(second, target_crs=metric_crs)
    right = _prefix_right_attributes(raw_right)
    search = right.copy()
    search[search.geometry.name] = right.geometry.buffer(distance_m)
    joined = gpd.sjoin(left, search, how="inner", predicate="intersects")
    if not joined.empty:
        joined["distance_m"] = [
            geometry.distance(raw_right.geometry.loc[right_index])
            for geometry, right_index in zip(joined.geometry, joined["index_right"])
        ]
        joined = joined[joined["distance_m"] <= distance_m].copy()
    joined = joined.drop(columns=["index_right"], errors="ignore")
    return _result(
        "distance_within",
        f"Parovi na rastojanju do {distance_m:g} m.",
        joined,
        len(left),
        len(right),
        metric_crs,
    )


def intersection_area_query(
    first: gpd.GeoDataFrame,
    flood_zones: gpd.GeoDataFrame,
    *,
    metric_crs: str = DEFAULT_METRIC_CRS,
) -> AnalysisResult:
    """Calculate building/settlement overlap area with flood zones."""
    result = intersection_layers(first, flood_zones, metric_crs=metric_crs)
    return AnalysisResult(
        "intersection_area",
        "Povrsina preseka objekata sa poplavnim zonama.",
        result.data,
        result.first_input_count,
        result.second_input_count,
    )


def settlements_within_flood_zones(
    settlements: gpd.GeoDataFrame,
    flood_zones: gpd.GeoDataFrame,
    *,
    metric_crs: str = DEFAULT_METRIC_CRS,
) -> AnalysisResult:
    return spatial_relation_query(
        settlements, flood_zones, "within", metric_crs=metric_crs
    )


def infrastructure_intersecting_flood_zones(
    infrastructure: gpd.GeoDataFrame,
    flood_zones: gpd.GeoDataFrame,
    *,
    metric_crs: str = DEFAULT_METRIC_CRS,
) -> AnalysisResult:
    return spatial_relation_query(
        infrastructure, flood_zones, "intersects", metric_crs=metric_crs
    )


def buildings_near_rivers(
    buildings: gpd.GeoDataFrame,
    rivers: gpd.GeoDataFrame,
    distance_m: float,
    *,
    metric_crs: str = DEFAULT_METRIC_CRS,
) -> AnalysisResult:
    return distance_within_query(
        buildings, rivers, distance_m, metric_crs=metric_crs
    )


def nearest_station_to_settlement(
    settlements: gpd.GeoDataFrame,
    stations: gpd.GeoDataFrame,
    *,
    metric_crs: str = DEFAULT_METRIC_CRS,
) -> AnalysisResult:
    return nearest_query(settlements, stations, metric_crs=metric_crs)


def overlapping_flood_zones(
    flood_zones: gpd.GeoDataFrame,
    *,
    metric_crs: str = DEFAULT_METRIC_CRS,
) -> AnalysisResult:
    """Return flood-zone pairs whose interiors overlap."""
    return spatial_relation_query(
        flood_zones, flood_zones, "overlaps", metric_crs=metric_crs
    )


def flood_zones_touching_boundaries(
    flood_zones: gpd.GeoDataFrame,
    boundaries: gpd.GeoDataFrame,
    *,
    metric_crs: str = DEFAULT_METRIC_CRS,
) -> AnalysisResult:
    """Return flood zones touching settlement/municipality boundaries."""
    return spatial_relation_query(
        flood_zones, boundaries, "touches", metric_crs=metric_crs
    )


def waterways_crossing_area(
    waterways: gpd.GeoDataFrame,
    area: gpd.GeoDataFrame,
    *,
    metric_crs: str = DEFAULT_METRIC_CRS,
) -> AnalysisResult:
    """Return waterways crossing a selected polygonal area."""
    return spatial_relation_query(
        waterways, area, "crosses", metric_crs=metric_crs
    )
