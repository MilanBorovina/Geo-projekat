"""Discovery, validation, preparation and joining of external vector data."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import re
import unicodedata
from typing import Any, Iterable, Sequence

import fiona
import geopandas as gpd
import pandas as pd
from shapely.geometry import box
from shapely.validation import make_valid


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_VECTOR_DIRECTORY = PROJECT_ROOT / "data" / "raw" / "geofabrik"
SUPPORTED_EXTENSIONS = {".shp", ".geojson", ".json", ".gpkg"}
DEFAULT_MAX_FILE_SIZE_MB = 500
DEFAULT_MAX_FEATURES = 50_000

EXPECTED_FILES = {
    "waterways": (
        "waterways.shp", "waterways.geojson", "waterways.gpkg",
        "gis_osm_waterways_free_1.shp", "gis_osm_water_a_free_1.shp",
    ),
    "roads": (
        "roads.shp", "roads.geojson", "roads.gpkg", "gis_osm_roads_free_1.shp",
    ),
    "places": (
        "places.shp", "places.geojson", "places.gpkg", "gis_osm_places_free_1.shp",
    ),
    "buildings": (
        "buildings.shp", "buildings.geojson", "buildings.gpkg",
        "gis_osm_buildings_a_free_1.shp",
    ),
    "landuse": (
        "landuse.shp", "landuse.geojson", "landuse.gpkg",
        "gis_osm_landuse_a_free_1.shp",
    ),
    "administrative_boundaries": (
        "administrative_boundaries.shp", "administrative_boundaries.geojson",
        "administrative_boundaries.gpkg", "gis_osm_boundaries_a_free_1.shp",
    ),
}

CATEGORY_TOKENS = {
    "waterways": ("waterway", "waterways", "water_"),
    "roads": ("road", "roads", "transport"),
    "places": ("place", "places", "settlement"),
    "buildings": ("building", "buildings"),
    "landuse": ("landuse", "land_use"),
    "administrative_boundaries": ("boundar", "admin"),
}


class GeodataError(RuntimeError):
    """Raised when external vector data cannot be safely prepared."""


@dataclass(frozen=True)
class VectorSource:
    """One readable file/layer combination discovered on disk."""

    path: Path
    layer: str | None
    category: str
    size_bytes: int

    @property
    def key(self) -> str:
        """Return a stable UI/CLI key for the source."""
        suffix = f"::{self.layer}" if self.layer else ""
        return f"{self.path.resolve()}{suffix}"

    @property
    def label(self) -> str:
        """Return a compact readable source label."""
        layer = f" / {self.layer}" if self.layer else ""
        return f"{self.category}: {self.path.name}{layer}"


@dataclass(frozen=True)
class JoinResult:
    """A left-preserving join and its match statistics."""

    data: gpd.GeoDataFrame
    total: int
    matched: int

    @property
    def match_percent(self) -> float:
        """Return the percentage of left-side records with a match."""
        return 0.0 if self.total == 0 else round(self.matched * 100.0 / self.total, 2)


def expected_file_help(directory: Path = DEFAULT_VECTOR_DIRECTORY) -> str:
    """Return exact placement instructions and accepted example names."""
    lines = [f"Postavite vektorske fajlove u: {directory}", "Ocekivani primeri:"]
    for category, names in EXPECTED_FILES.items():
        lines.append(f"- {category}: {', '.join(names)}")
    lines.append("Podrzani formati: SHP (sa .dbf/.shx/.prj), GeoJSON i GeoPackage.")
    return "\n".join(lines)


def classify_source(path: Path, layer: str | None = None) -> str:
    """Classify a source using only file/layer-name tokens."""
    text = f"{path.stem} {layer or ''}".lower()
    for category, tokens in CATEGORY_TOKENS.items():
        if any(token in text for token in tokens):
            return category
    return "other"


def discover_vector_sources(
    directory: Path | str = DEFAULT_VECTOR_DIRECTORY,
) -> list[VectorSource]:
    """Discover supported vector files and individual GeoPackage layers."""
    root = Path(directory)
    if not root.exists():
        return []
    sources: list[VectorSource] = []
    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in SUPPORTED_EXTENSIONS:
            continue
        size = path.stat().st_size
        if path.suffix.lower() == ".gpkg":
            try:
                layers = fiona.listlayers(path)
            except Exception as exc:
                raise GeodataError(f"GeoPackage slojevi ne mogu da se procitaju: {path}") from exc
            for layer in layers:
                sources.append(VectorSource(path, layer, classify_source(path, layer), size))
        else:
            sources.append(VectorSource(path, None, classify_source(path), size))
    return sources


def inspect_vector_source(source: VectorSource) -> dict[str, Any]:
    """Read lightweight metadata without loading all feature geometries."""
    try:
        with fiona.open(source.path, layer=source.layer) as collection:
            return {
                "path": str(source.path),
                "layer": source.layer,
                "category": source.category,
                "feature_count": len(collection),
                "columns": list(collection.schema.get("properties", {})),
                "geometry_type": collection.schema.get("geometry"),
                "crs": collection.crs_wkt or str(collection.crs or ""),
                "bounds": tuple(collection.bounds),
                "size_mb": round(source.size_bytes / 1024 / 1024, 2),
            }
    except Exception as exc:
        raise GeodataError(f"Metapodaci ne mogu da se procitaju: {source.label}") from exc


def _repair_geometry(geometry):
    if geometry is None or geometry.is_empty or geometry.is_valid:
        return geometry
    try:
        return make_valid(geometry)
    except Exception:
        return geometry.buffer(0)


def validate_and_prepare_geodataframe(
    frame: gpd.GeoDataFrame,
    *,
    selected_columns: Sequence[str] | None = None,
    aoi_bounds: tuple[float, float, float, float] | None = None,
    repair_invalid: bool = True,
    drop_empty: bool = True,
    assumed_crs: str | None = None,
    max_features: int = DEFAULT_MAX_FEATURES,
    simplify_tolerance_m: float | None = None,
) -> tuple[gpd.GeoDataFrame, dict[str, Any]]:
    """Validate, repair, limit and reproject a GeoDataFrame to EPSG:4326."""
    if not isinstance(frame, gpd.GeoDataFrame) or frame.geometry.name not in frame:
        raise GeodataError("Sloj nema aktivnu geometry kolonu.")
    if frame.crs is None:
        if not assumed_crs:
            raise GeodataError("Sloj nema CRS. Izaberite pretpostavljeni CRS pre obrade.")
        frame = frame.set_crs(assumed_crs, allow_override=True)

    original_count = len(frame)
    empty_before = int((frame.geometry.isna() | frame.geometry.is_empty).sum())
    invalid_before = int((~frame.geometry.isna() & ~frame.geometry.is_empty & ~frame.geometry.is_valid).sum())
    prepared = frame.copy()
    if repair_invalid and invalid_before:
        prepared["geometry"] = prepared.geometry.apply(_repair_geometry)
    if drop_empty:
        prepared = prepared[~prepared.geometry.isna() & ~prepared.geometry.is_empty].copy()
    prepared = prepared.to_crs(epsg=4326)

    if aoi_bounds is not None:
        min_lon, min_lat, max_lon, max_lat = aoi_bounds
        if min_lon >= max_lon or min_lat >= max_lat:
            raise GeodataError("AOI granice nisu ispravne.")
        prepared = prepared[prepared.intersects(box(*aoi_bounds))].copy()

    if simplify_tolerance_m and simplify_tolerance_m > 0 and not prepared.empty:
        metric = prepared.to_crs(epsg=32634)
        metric["geometry"] = metric.geometry.simplify(
            simplify_tolerance_m, preserve_topology=True
        )
        prepared = metric.to_crs(epsg=4326)

    truncated = len(prepared) > max_features
    if truncated:
        prepared = prepared.iloc[:max_features].copy()

    if selected_columns is not None:
        missing = sorted(set(selected_columns) - set(prepared.columns))
        if missing:
            raise GeodataError(f"Nepostojece kolone: {', '.join(missing)}")
        columns = [column for column in selected_columns if column != "geometry"]
        prepared = prepared[columns + ["geometry"]].copy()

    invalid_after = int((~prepared.geometry.is_valid).sum()) if not prepared.empty else 0
    report = {
        "original_count": original_count,
        "prepared_count": len(prepared),
        "columns": list(prepared.columns),
        "original_crs": str(frame.crs),
        "display_crs": str(prepared.crs),
        "empty_geometries_before": empty_before,
        "invalid_geometries_before": invalid_before,
        "invalid_geometries_after": invalid_after,
        "truncated": truncated,
    }
    return prepared.reset_index(drop=True), report


def load_vector_source(
    source: VectorSource,
    *,
    selected_columns: Sequence[str] | None = None,
    aoi_bounds: tuple[float, float, float, float] | None = None,
    repair_invalid: bool = True,
    assumed_crs: str | None = None,
    max_features: int = DEFAULT_MAX_FEATURES,
    max_file_size_mb: int = DEFAULT_MAX_FILE_SIZE_MB,
    allow_large_file: bool = False,
    simplify_tolerance_m: float | None = None,
) -> tuple[gpd.GeoDataFrame, dict[str, Any]]:
    """Safely load one vector source and return prepared data plus diagnostics."""
    size_mb = source.size_bytes / 1024 / 1024
    if size_mb > max_file_size_mb and not allow_large_file:
        raise GeodataError(
            f"Fajl ima {size_mb:.1f} MB. Potvrdite ucitavanje fajla veceg od "
            f"{max_file_size_mb} MB."
        )
    if max_features <= 0:
        raise GeodataError("Ogranicenje broja objekata mora biti vece od nule.")
    try:
        # Read at most max_features + 1 so the report can say whether it was truncated.
        raw = gpd.read_file(
            source.path,
            layer=source.layer,
            rows=slice(0, max_features + 1),
        )
    except Exception as exc:
        raise GeodataError(f"Sloj ne moze da se ucita: {source.label}") from exc
    prepared, report = validate_and_prepare_geodataframe(
        raw,
        selected_columns=selected_columns,
        aoi_bounds=aoi_bounds,
        repair_invalid=repair_invalid,
        assumed_crs=assumed_crs,
        max_features=max_features,
        simplify_tolerance_m=simplify_tolerance_m,
    )
    report.update({"source": source.label, "size_mb": round(size_mb, 2)})
    return prepared, report


def attributes_dataframe(frame: gpd.GeoDataFrame) -> pd.DataFrame:
    """Return a plain pandas attribute table without binary geometry."""
    return pd.DataFrame(frame.drop(columns=[frame.geometry.name])).copy()


def normalize_name(value: Any) -> str:
    """Normalize names for tolerant Serbian/Latin attribute matching."""
    if value is None or pd.isna(value):
        return ""
    text = unicodedata.normalize("NFKD", str(value))
    text = "".join(character for character in text if not unicodedata.combining(character))
    text = text.casefold().strip()
    return re.sub(r"[^a-z0-9]+", "", text)


def join_by_normalized_name(
    external: gpd.GeoDataFrame,
    database: gpd.GeoDataFrame,
    *,
    external_name_column: str,
    database_name_column: str = "name",
    database_columns: Iterable[str] = ("id", "name"),
) -> JoinResult:
    """Left-join external features to DB features using normalized names."""
    if external_name_column not in external or database_name_column not in database:
        raise GeodataError("Kolona za spajanje ne postoji u jednom od slojeva.")
    left = external.copy()
    right_columns = list(dict.fromkeys(database_columns))
    missing = sorted(set(right_columns) - set(database.columns))
    if missing:
        raise GeodataError(f"Nedostaju DB kolone: {', '.join(missing)}")
    left["_normalized_name"] = left[external_name_column].map(normalize_name)
    right = pd.DataFrame(database[right_columns]).copy()
    right["_normalized_name"] = database[database_name_column].map(normalize_name)
    right = right[right["_normalized_name"] != ""].drop_duplicates("_normalized_name")
    right = right.rename(columns={column: f"db_{column}" for column in right_columns})
    joined = left.merge(right, on="_normalized_name", how="left", validate="m:1")
    result = gpd.GeoDataFrame(joined, geometry=external.geometry.name, crs=external.crs)
    match_column = f"db_{right_columns[0]}"
    matched = int(result[match_column].notna().sum())
    return JoinResult(result.drop(columns=["_normalized_name"]), len(result), matched)


def join_places_with_settlements(
    places: gpd.GeoDataFrame,
    settlements: gpd.GeoDataFrame,
    name_column: str,
) -> JoinResult:
    """Join an external places layer to the settlements database table."""
    return join_by_normalized_name(
        places,
        settlements,
        external_name_column=name_column,
        database_columns=("id", "name", "municipality", "risk_level"),
    )


def join_rivers_by_name(
    waterways: gpd.GeoDataFrame,
    rivers: gpd.GeoDataFrame,
    name_column: str,
) -> JoinResult:
    """Join an external waterways layer to the rivers database table."""
    return join_by_normalized_name(
        waterways,
        rivers,
        external_name_column=name_column,
        database_columns=("id", "name", "river_type", "flood_risk"),
    )


def spatial_join_nearest_settlement(
    objects: gpd.GeoDataFrame,
    settlements: gpd.GeoDataFrame,
    *,
    max_distance_m: float | None = None,
) -> JoinResult:
    """Attach the nearest settlement to each object in metric EPSG:32634."""
    left = objects.to_crs(epsg=32634).copy()
    right = settlements.to_crs(epsg=32634)[["id", "name", "municipality", "geometry"]]
    right = right.rename(columns={"id": "settlement_id", "name": "settlement_name"})
    joined = gpd.sjoin_nearest(
        left,
        right,
        how="left",
        max_distance=max_distance_m,
        distance_col="distance_to_settlement_m",
    ).drop(columns=["index_right"], errors="ignore")
    joined = joined.to_crs(objects.crs or "EPSG:4326")
    matched = int(joined["settlement_id"].notna().sum())
    return JoinResult(joined, len(joined), matched)


def spatial_join_buildings_flood_zones(
    buildings: gpd.GeoDataFrame,
    flood_zones: gpd.GeoDataFrame,
) -> JoinResult:
    """Left-join buildings intersecting flood-zone polygons."""
    left = buildings.to_crs(epsg=4326).copy()
    zones = flood_zones.to_crs(epsg=4326)[
        ["id", "zone_name", "risk_class", "geometry"]
    ].rename(columns={"id": "flood_zone_id"})
    joined = gpd.sjoin(left, zones, how="left", predicate="intersects")
    joined = joined.drop(columns=["index_right"], errors="ignore")
    matched = int(joined["flood_zone_id"].notna().sum())
    return JoinResult(joined, len(joined), matched)
