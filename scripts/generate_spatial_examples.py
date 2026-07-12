"""Generate five small, reproducible spatial-analysis GeoJSON examples."""

from pathlib import Path
import sys
import json

import geopandas as gpd
from shapely.geometry import box


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.crud import read_geodataframe  # noqa: E402
from src.spatial_analysis import (  # noqa: E402
    difference_safe_area,
    clip_layer,
    distance_within_query,
    exportable_geodataframe,
    infrastructure_intersecting_flood_zones,
    river_protection_buffer,
)


def main() -> int:
    """Run five analyses and save their EPSG:4326 results as GeoJSON."""
    output = PROJECT_ROOT / "outputs" / "vectors"
    output.mkdir(parents=True, exist_ok=True)
    rivers = read_geodataframe("rivers")
    settlements = read_geodataframe("settlements")
    infrastructure = read_geodataframe("infrastructure_objects")
    flood_zones = read_geodataframe("flood_zones")
    flood_zones = flood_zones[flood_zones["flood_event_id"].notna()].copy()
    aoi = gpd.GeoDataFrame(
        {"name": ["Demonstracioni AOI Srbije"]},
        geometry=[box(18.8, 42.2, 23.2, 46.2)],
        crs="EPSG:4326",
    )
    clip_aoi = gpd.GeoDataFrame(
        {"name": ["AOI severne i centralne Srbije"]},
        geometry=[box(19.0, 44.4, 21.2, 45.6)],
        crs="EPSG:4326",
    )
    analyses = {
        "example_1_river_buffer.geojson": river_protection_buffer(rivers, 5_000),
        "example_2_infrastructure_intersection.geojson": infrastructure_intersecting_flood_zones(
            infrastructure, flood_zones
        ),
        "example_3_settlements_clip.geojson": clip_layer(settlements, clip_aoi),
        "example_4_safe_area.geojson": difference_safe_area(aoi, flood_zones),
        "example_5_infrastructure_near_rivers.geojson": distance_within_query(
            infrastructure, rivers, 10_000
        ),
    }
    manifest = []
    for filename, result in analyses.items():
        path = output / filename
        exportable = exportable_geodataframe(result.data)
        exportable.to_file(path, driver="GeoJSON")
        record = {
            "file": filename,
            "operation": result.operation,
            "crs": str(exportable.crs),
            "feature_count": result.result_count,
            "all_geometries_valid": bool(exportable.geometry.is_valid.all()),
            "total_area_m2": result.total_area_m2,
            "maximum_distance_m": float(exportable["distance_m"].max())
            if "distance_m" in exportable and not exportable.empty else None,
            "displayable": not exportable.empty,
            "saved": path.exists(),
        }
        manifest.append(record)
        print(json.dumps(record, ensure_ascii=True))
    (output / "spatial_analysis_manifest.json").write_text(
        json.dumps(manifest, indent=2), encoding="utf-8"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
