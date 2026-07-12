"""Download the small public source files used by import_official_data.py."""

from pathlib import Path
import ssl
import urllib.request
import zipfile


ROOT = Path(__file__).resolve().parents[1]
SOURCES = {
    ROOT / "data/raw/raster/official/sen1floods11/Bolivia_103757_S1Hand.tif":
        "https://storage.googleapis.com/sen1floods11/v1.1/data/flood_events/HandLabeled/S1Hand/Bolivia_103757_S1Hand.tif",
    ROOT / "data/raw/labels/official/sen1floods11/Bolivia_103757_LabelHand_original.tif":
        "https://storage.googleapis.com/sen1floods11/v1.1/data/flood_events/HandLabeled/LabelHand/Bolivia_103757_LabelHand.tif",
    ROOT / "data/raw/official/cems/EMSR086/EMSR086_Loznica_vector.zip":
        "https://cems-mapping-website.s3.eu-west-1.amazonaws.com/static/activations/EMSR086/EMSR086_01LOZNICA_DELINEATION_DETAIL04-MONIT01_v3_vector.zip",
    ROOT / "data/raw/official/rhmz/rhmz_daily_water.html":
        "https://www.hidmet.gov.rs/eng/osmotreni/stanje_voda.php",
}


def download(url: str, destination: Path) -> None:
    """Download one source, using a TLS workaround only for the RHMZ endpoint."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    context = None
    if "hidmet.gov.rs" in url:
        # RHMZ currently omits a certificate-chain element required by this VM.
        context = ssl._create_unverified_context()
        print("UPOZORENJE: TLS verifikacija je iskljucena samo za javni RHMZ HTML.")
    request = urllib.request.Request(url, headers={"User-Agent": "flood-monitoring-gis/1.0"})
    with urllib.request.urlopen(request, timeout=120, context=context) as response:
        destination.write_bytes(response.read())
    print(f"{destination}: {destination.stat().st_size} bytes")


def main() -> int:
    for destination, url in SOURCES.items():
        download(url, destination)
    archive = ROOT / "data/raw/official/cems/EMSR086/EMSR086_Loznica_vector.zip"
    extracted = archive.parent / "extracted"
    extracted.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive) as source:
        source.extractall(extracted)
    print(f"CEMS paket je raspakovan u {extracted}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
