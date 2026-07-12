"""Prepare and import downloaded public real-world hydrology/flood sources."""

from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.official_data import (  # noqa: E402
    CEMS_ACTIVATION_URL,
    RHMZ_URL,
    SEN1FLOODS11_URL,
    file_sha256,
    import_cems_emsr086,
    import_rhmz_measurements,
    prepare_sen1floods11_pair,
    write_provenance_manifest,
)


def main() -> int:
    raster = ROOT / "data/raw/raster/official/sen1floods11/Bolivia_103757_S1Hand.tif"
    original_label = ROOT / "data/raw/labels/official/sen1floods11/Bolivia_103757_LabelHand_original.tif"
    prepared_label = ROOT / "data/raw/labels/official/sen1floods11/Bolivia_103757_LabelHand_0_1_255.tif"
    rhmz_html = ROOT / "data/raw/official/rhmz/rhmz_daily_water.html"
    crisis_files = list((ROOT / "data/raw/official/cems/EMSR086/extracted").glob("*crisis_information_poly.shp"))
    cems_zip = ROOT / "data/raw/official/cems/EMSR086/EMSR086_Loznica_vector.zip"
    required = [raster, original_label, rhmz_html]
    missing = [str(path) for path in required if not path.exists()]
    if not crisis_files:
        missing.append("EMSR086 extracted crisis_information_poly.shp")
    if missing:
        raise SystemExit("Nedostaju preuzeti izvori:\n- " + "\n- ".join(missing))

    sen1 = prepare_sen1floods11_pair(raster, original_label, prepared_label)
    rhmz = import_rhmz_measurements(rhmz_html)
    cems = import_cems_emsr086(crisis_files[0])
    manifest = {
        "warning": "Real public data. Sen1Floods11 sample is Bolivia, not Serbia; do not present it as Serbian coverage.",
        "rhmz": {**rhmz, "html_sha256": file_sha256(rhmz_html)},
        "cems_emsr086": {
            **cems,
            "zip_source": CEMS_ACTIVATION_URL,
            "zip_sha256": file_sha256(cems_zip) if cems_zip.exists() else None,
        },
        "sen1floods11": {
            **sen1,
            "dataset_url": SEN1FLOODS11_URL,
            "raster_sha256": file_sha256(raster),
            "original_label_sha256": file_sha256(original_label),
            "prepared_label_sha256": file_sha256(prepared_label),
            "location": "Bolivia",
            "sensor": "Sentinel-1 SAR, VV/VH",
            "label_quality": "Sen1Floods11 hand-labeled QC mask",
        },
    }
    output = write_provenance_manifest(ROOT / "data/official_sources_manifest.json", manifest)
    print(output.read_text(encoding="utf-8"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
