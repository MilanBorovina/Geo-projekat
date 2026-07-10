"""CLI for inspecting, preparing and importing one vector layer."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.geodata import (  # noqa: E402
    GeodataError,
    VectorSource,
    classify_source,
    load_vector_source,
)
from src.postgis_import import PostGISImportError, import_geodataframe  # noqa: E402


def build_parser() -> argparse.ArgumentParser:
    """Build command-line arguments for bounded vector import."""
    parser = argparse.ArgumentParser(description="Uvoz vektorskog sloja u PostGIS.")
    parser.add_argument("path", type=Path, help="SHP, GeoJSON ili GeoPackage putanja")
    parser.add_argument("table", help="Ciljna tabela sa obaveznim gis_ prefiksom")
    parser.add_argument("--layer", help="Naziv sloja unutar GeoPackage fajla")
    parser.add_argument("--columns", nargs="*", help="Atributske kolone koje se zadrzavaju")
    parser.add_argument("--bbox", nargs=4, type=float, metavar=("MINX", "MINY", "MAXX", "MAXY"))
    parser.add_argument("--limit", type=int, default=50_000)
    parser.add_argument("--simplify-m", type=float)
    parser.add_argument("--assumed-crs", help="CRS samo kada izvor nema CRS")
    parser.add_argument("--allow-large", action="store_true")
    parser.add_argument("--mode", choices=("fail", "append", "replace"), default="fail")
    parser.add_argument(
        "--confirm-replace",
        action="store_true",
        help="Obavezna potvrda kada je mode=replace",
    )
    return parser


def main() -> int:
    """Prepare a bounded layer, print diagnostics and import it to PostGIS."""
    args = build_parser().parse_args()
    if args.mode == "replace" and not args.confirm_replace:
        print("Za replace je obavezan --confirm-replace.", file=sys.stderr)
        return 2
    if not args.path.exists():
        print(f"Fajl ne postoji: {args.path}", file=sys.stderr)
        return 2
    source = VectorSource(
        args.path,
        args.layer,
        classify_source(args.path, args.layer),
        args.path.stat().st_size,
    )
    try:
        frame, report = load_vector_source(
            source,
            selected_columns=args.columns,
            aoi_bounds=tuple(args.bbox) if args.bbox else None,
            assumed_crs=args.assumed_crs,
            max_features=args.limit,
            allow_large_file=args.allow_large,
            simplify_tolerance_m=args.simplify_m,
        )
        print("Dijagnostika sloja:")
        for key, value in report.items():
            print(f"- {key}: {value}")
        print(f"Bice upisano {len(frame)} redova u {args.table}.")
        result = import_geodataframe(frame, args.table, mode=args.mode)
    except (GeodataError, PostGISImportError) as exc:
        print(f"Greska: {exc}", file=sys.stderr)
        return 1
    print(f"Import je uspesan: {result}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
