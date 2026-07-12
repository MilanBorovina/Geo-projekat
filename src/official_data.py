"""Import helpers for public RHMZ, Copernicus EMS and Sen1Floods11 data."""

from __future__ import annotations

from datetime import datetime
from hashlib import sha256
from html import unescape
import json
from pathlib import Path
import re
from typing import Any
import unicodedata

import geopandas as gpd
import numpy as np
import rasterio
from shapely.geometry import MultiPolygon

from src.database import cursor_context
from src.ml_training import LABEL_NODATA, validate_raster_mask
from src.postgis_import import import_geodataframe


PROJECT_ROOT = Path(__file__).resolve().parents[1]
RHMZ_URL = "https://www.hidmet.gov.rs/eng/osmotreni/stanje_voda.php"
CEMS_ACTIVATION_URL = "https://mapping.emergency.copernicus.eu/activations/EMSR086/"
SEN1FLOODS11_URL = "https://github.com/cloudtostreet/Sen1Floods11"

STATION_CODES = {
    "NOVI SAD": "RS-NS-001",
    "BEOGRAD": "RS-BG-001",
    "SREMSKA MITROVICA": "RS-SM-001",
    "TITEL": "RS-TI-001",
}


def file_sha256(path: Path | str) -> str:
    """Return a reproducible SHA-256 checksum for one source artifact."""
    digest = sha256()
    with Path(path).open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def normalize_name(value: str) -> str:
    """Normalize station names while retaining an auditable original value."""
    decomposed = unicodedata.normalize("NFKD", value)
    ascii_value = decomposed.encode("ascii", "ignore").decode("ascii")
    return " ".join(ascii_value.upper().split())


def _cell_text(cell: str) -> str:
    without_comments = re.sub(r"<!--.*?-->", "", cell, flags=re.S)
    without_tags = re.sub(r"<[^>]+>", " ", without_comments)
    return " ".join(unescape(without_tags).replace("\xa0", " ").split())


def _number(value: str) -> float | None:
    cleaned = value.strip().replace(",", ".")
    if cleaned in ("", "-", "*"):
        return None
    try:
        return float(cleaned)
    except ValueError:
        return None


def parse_rhmz_daily_html(html: str) -> tuple[datetime, list[dict[str, Any]]]:
    """Parse the official daily RHMZ table without depending on its CSS layout."""
    date_match = re.search(r"(\d{2}\.\d{2}\.\d{4})", html)
    if not date_match:
        raise ValueError("RHMZ datum osmatranja nije pronadjen.")
    observed = datetime.strptime(date_match.group(1), "%d.%m.%Y").replace(hour=6)
    table_match = re.search(
        r'<table[^>]+summary="Water status"[^>]*>(.*?)</table>', html, flags=re.S | re.I
    )
    if not table_match:
        raise ValueError("RHMZ tabela stanja voda nije pronadjena.")
    rows = []
    table_html = re.sub(r"<!--.*?-->", "", table_match.group(1), flags=re.S)
    for row_html in re.findall(r"<tr[^>]*>(.*?)</tr>", table_html, flags=re.S | re.I):
        cells = re.findall(r"<td[^>]*>(.*?)</td>", row_html, flags=re.S | re.I)
        if len(cells) < 10:
            continue
        values = [_cell_text(cell) for cell in cells]
        river, station = values[0], values[2]
        if not river or not station or station.lower().startswith("hydrological"):
            continue
        rows.append({
            "river": river,
            "station": station,
            "station_normalized": normalize_name(station),
            "measured_at": observed,
            "water_level_m": None if _number(values[5]) is None else _number(values[5]) / 100,
            "change_cm": _number(values[6]),
            "flow_rate_m3s": _number(values[7]),
            "temperature_c": _number(values[8]),
            "source_url": RHMZ_URL,
        })
    if not rows:
        raise ValueError("RHMZ tabela nema parsirana merenja.")
    return observed, rows


def import_rhmz_measurements(html_path: Path | str) -> dict[str, Any]:
    """Upsert official RHMZ observations for stations represented in the demo DB."""
    html = Path(html_path).read_text(encoding="utf-8", errors="replace")
    observed, rows = parse_rhmz_daily_html(html)
    matched = [row for row in rows if row["station_normalized"] in STATION_CODES]
    inserted = 0
    with cursor_context() as cursor:
        for row in matched:
            station_code = STATION_CODES[row["station_normalized"]]
            cursor.execute(
                "SELECT id FROM monitoring_stations WHERE station_code = %s;",
                (station_code,),
            )
            station = cursor.fetchone()
            if station is None:
                continue
            cursor.execute(
                """
                INSERT INTO water_measurements
                    (station_id, measured_at, water_level_m, flow_rate_m3s,
                     temperature_c, alert_status, source)
                VALUES (%s, %s, %s, %s, %s, 'normal', %s)
                ON CONFLICT (station_id, measured_at) DO UPDATE SET
                    water_level_m = EXCLUDED.water_level_m,
                    flow_rate_m3s = EXCLUDED.flow_rate_m3s,
                    temperature_c = EXCLUDED.temperature_c,
                    source = EXCLUDED.source;
                """,
                (
                    station[0], row["measured_at"], row["water_level_m"],
                    row["flow_rate_m3s"], row["temperature_c"],
                    "Official RHMZ daily observation (06:00 UTC)",
                ),
            )
            inserted += 1
    return {
        "observed_at": observed.isoformat(),
        "source_rows": len(rows),
        "matched_and_upserted": inserted,
        "source_url": RHMZ_URL,
    }


def prepare_sen1floods11_pair(
    raster_path: Path | str,
    original_label_path: Path | str,
    output_label_path: Path | str,
) -> dict[str, Any]:
    """Convert Sen1Floods11 -1/0/1 labels to this project's 255/0/1 contract."""
    output = Path(output_label_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(original_label_path) as source:
        labels = source.read(1)
        unexpected = set(np.unique(labels).tolist()) - {-1, 0, 1}
        if unexpected:
            raise ValueError(f"Neocekivane Sen1Floods11 label vrednosti: {unexpected}")
        converted = np.where(labels == -1, LABEL_NODATA, labels).astype("uint8")
        profile = source.profile.copy()
        profile.update(dtype="uint8", nodata=LABEL_NODATA, compress="deflate")
        with rasterio.open(output, "w", **profile) as target:
            target.write(converted, 1)
            target.update_tags(
                SOURCE="Sen1Floods11 v1.1 hand-labeled quality-control mask",
                ORIGINAL_VALUES="-1=NoData,0=non-water,1=water/flood",
                CONVERTED_VALUES="255=NoData,0=non-flooded,1=flooded",
            )
    validation = validate_raster_mask(raster_path, output)
    return {"label_path": str(output.resolve()), "validation": validation}


def import_cems_emsr086(crisis_shapefile: Path | str) -> dict[str, Any]:
    """Import official CEMS geometry to an audit table and application zones."""
    frame = gpd.read_file(crisis_shapefile)
    if frame.empty or frame.crs is None:
        raise ValueError("CEMS crisis sloj je prazan ili nema CRS.")
    frame = frame[frame.geometry.notna() & ~frame.geometry.is_empty].copy()
    frame = frame.to_crs(4326)
    frame["geometry"] = frame.geometry.map(
        lambda geometry: MultiPolygon([geometry]) if geometry.geom_type == "Polygon" else geometry
    )
    metric = frame.to_crs(32634)
    areas_ha = metric.geometry.area / 10_000
    audit_result = import_geodataframe(
        frame[["interpret", "subtype", "txt", "geometry"]],
        "gis_cems_emsr086_loznica",
        mode="replace",
    )
    with cursor_context() as cursor:
        for index, (geometry, area_ha) in enumerate(zip(frame.geometry, areas_ha), start=1):
            cursor.execute(
                """
                INSERT INTO flood_zones
                    (flood_event_id, zone_name, risk_class, source, confidence,
                     area_ha, detected_at, notes, geom)
                VALUES (NULL, %s, 'high', %s, NULL, %s, %s, %s,
                        ST_Multi(ST_GeomFromText(%s, 4326)))
                ON CONFLICT (zone_name) DO UPDATE SET
                    source = EXCLUDED.source,
                    area_ha = EXCLUDED.area_ha,
                    detected_at = EXCLUDED.detected_at,
                    notes = EXCLUDED.notes,
                    geom = EXCLUDED.geom;
                """,
                (
                    f"CEMS_EMSR086_LOZNICA_{index:03d}",
                    "Copernicus EMSR086 official delineation",
                    float(area_ha),
                    datetime(2014, 5, 21),
                    "Official Copernicus EMS Rapid Mapping flood extent; not an ML prediction. "
                    + CEMS_ACTIVATION_URL,
                    geometry.wkt,
                ),
            )
    return {
        "source_features": len(frame),
        "flood_zones_upserted": len(frame),
        "audit_table": audit_result,
        "source_url": CEMS_ACTIVATION_URL,
    }


def write_provenance_manifest(path: Path | str, payload: dict[str, Any]) -> Path:
    """Write source URLs, checksums and import outcomes without inventing provenance."""
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")
    return destination.resolve()
