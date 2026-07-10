"""Generate five small, reproducible spatial-analysis GeoJSON examples."""

from pathlib import Path
import sys

import geopandas as gpd
from shapely.geometry import box


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.crud import read_geodataframe  # noqa: E402
from src.spatial_analysis import (  # noqa: E402
    difference_safe_area,
    exportable_geodataframe,
    infrastructure_intersecting_flood_zones,
    river_protection_buffer,
    station_influence_buffer,
    union_flood_zones,
)


def main() -> int:
    """Run five analyses and save their EPSG:4326 results as GeoJSON."""
    output = PROJECT_ROOT / "outputs" / "vectors"
    output.mkdir(parents=True, exist_ok=True)
    rivers = read_geodataframe("rivers")
    stations = read_geodataframe("monitoring_stations")
    infrastructure = read_geodataframe("infrastructure_objects")
    flood_zones = read_geodataframe("flood_zones")
    aoi = gpd.GeoDataFrame(
        {"name": ["Demonstracioni AOI Srbije"]},
        geometry=[box(18.8, 42.2, 23.2, 46.2)],
        crs="EPSG:4326",
    )
    analyses = {
        "example_1_river_buffer.geojson": river_protection_buffer(rivers, 5_000),
        "example_2_station_buffer.geojson": station_influence_buffer(stations, 10_000),
        "example_3_flood_zone_union.geojson": union_flood_zones(flood_zones),
        "example_4_safe_area.geojson": difference_safe_area(aoi, flood_zones),
        "example_5_infrastructure_intersection.geojson": infrastructure_intersecting_flood_zones(
            infrastructure, flood_zones
        ),
    }
    for filename, result in analyses.items():
        path = output / filename
        exportable_geodataframe(result.data).to_file(path, driver="GeoJSON")
        print(f"{filename}: {result.result_count} objekata")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
