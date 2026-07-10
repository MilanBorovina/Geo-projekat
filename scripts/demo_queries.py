"""Execute every named SQL query and show/export a short result preview."""

from pathlib import Path
import sys


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.sql_queries import (  # noqa: E402
    QUERY_REGISTRY,
    export_dataframe_to_csv,
)


DEMO_FILTERS = {
    "high_risk_settlements": {"min_population": 50000},
    "alert_measurements": {"min_water_level_m": 4.0},
    "river_water_level_statistics": {
        "date_from": "2026-01-01",
        "date_to": "2026-12-31",
    },
    "settlements_within_distance_of_river": {"distance_m": 50000},
}


def main() -> int:
    """Run all registered reports and export each complete result to CSV."""
    export_dir = PROJECT_ROOT / "data" / "exports" / "query_demo"
    for key, definition in QUERY_REGISTRY.items():
        frame = definition.function(**DEMO_FILTERS.get(key, {}))
        path = export_dataframe_to_csv(frame, export_dir / f"{key}.csv")
        print(f"\n[{key}] {definition.name} - {len(frame)} redova")
        print(definition.description)
        print(frame.head().to_string(index=False) if not frame.empty else "(nema redova)")
        print(f"CSV: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
