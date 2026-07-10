"""CLI for creating, seeding and verifying the PostGIS database."""

import argparse
import json
from pathlib import Path
import sys


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.config import ConfigurationError  # noqa: E402
from src.database import DatabaseError  # noqa: E402
from src.database_setup import (  # noqa: E402
    setup_database,
    verification_errors,
    verify_database,
)
from src.seed_data import seed_database  # noqa: E402


def build_parser() -> argparse.ArgumentParser:
    """Build the command-line parser and supported database actions."""
    parser = argparse.ArgumentParser(
        description="Postavljanje i provera Flood Monitoring PostGIS baze."
    )
    parser.add_argument(
        "action",
        choices=("setup", "seed", "all", "verify"),
        nargs="?",
        default="all",
        help="setup=sema, seed=demo podaci, all=oba, verify=provera",
    )
    return parser


def main() -> int:
    """Execute the selected action and return a shell-friendly exit code."""
    action = build_parser().parse_args().action
    try:
        if action in ("setup", "all"):
            info = setup_database()
            print(
                f"Konekcija je uspesna: baza={info['database']}, "
                f"korisnik={info['user']}"
            )
            print("PostGIS ekstenzija, sedam tabela i indeksi su spremni.")

        if action in ("seed", "all"):
            counts = seed_database()
            print("Demonstracioni podaci su sinhronizovani:")
            print(json.dumps(counts, indent=2, ensure_ascii=False))

        if action in ("verify", "all"):
            result = verify_database()
            errors = verification_errors(result)
            print("Rezultat provere baze:")
            print(json.dumps(result, indent=2, ensure_ascii=False))
            if errors:
                print("Provera nije uspela:", file=sys.stderr)
                for error in errors:
                    print(f"- {error}", file=sys.stderr)
                return 1
            print("Sve provere baze su uspesne.")
        return 0
    except (ConfigurationError, DatabaseError) as exc:
        print(f"Greska: {exc}", file=sys.stderr)
        return 1
    except Exception as exc:
        print(f"Neocekivana greska: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
