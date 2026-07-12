"""Validated psycopg2 import of prepared GeoDataFrames into PostGIS."""

from __future__ import annotations

from datetime import date, datetime
import math
import re
import unicodedata
from typing import Any

import geopandas as gpd
import pandas as pd
import psycopg2
from psycopg2 import sql
from psycopg2.extras import execute_batch

from src.database import cursor_context


TARGET_TABLE_PATTERN = re.compile(r"^gis_[a-z][a-z0-9_]{0,57}$")


class PostGISImportError(RuntimeError):
    """Raised when a layer cannot be safely imported into PostGIS."""


def validate_target_table(table_name: str) -> str:
    """Allow only isolated `gis_` tables with conservative SQL identifiers."""
    if not TARGET_TABLE_PATTERN.fullmatch(table_name):
        raise PostGISImportError(
            "Naziv ciljne tabele mora poceti sa 'gis_' i sadrzati samo mala "
            "slova, brojeve i donju crtu (najvise 62 znaka)."
        )
    return table_name


def sanitize_column_name(name: Any) -> str:
    """Convert an external attribute name to a safe PostgreSQL identifier."""
    text = unicodedata.normalize("NFKD", str(name))
    text = "".join(character for character in text if not unicodedata.combining(character))
    text = re.sub(r"[^a-zA-Z0-9_]+", "_", text).strip("_").lower()
    if not text:
        text = "attribute"
    if text[0].isdigit():
        text = f"field_{text}"
    if text in {"id", "geometry", "geom"}:
        text = f"source_{text}"
    return text[:58]


def prepare_import_frame(
    frame: gpd.GeoDataFrame,
) -> tuple[gpd.GeoDataFrame, dict[str, str]]:
    """Validate CRS/geometries and return a copy with safe unique columns."""
    if not isinstance(frame, gpd.GeoDataFrame) or frame.geometry.name not in frame:
        raise PostGISImportError("Za import je potreban GeoDataFrame sa geometrijom.")
    if frame.crs is None:
        raise PostGISImportError("Sloj nema CRS.")
    epsg = frame.crs.to_epsg()
    if epsg != 4326:
        raise PostGISImportError("Sloj mora biti pripremljen u EPSG:4326 pre importa.")
    if frame.empty:
        raise PostGISImportError("Prazan sloj ne moze biti importovan.")
    invalid = frame.geometry.isna() | frame.geometry.is_empty | ~frame.geometry.is_valid
    if invalid.any():
        raise PostGISImportError(
            f"Sloj sadrzi {int(invalid.sum())} praznih ili neispravnih geometrija."
        )

    geometry_name = frame.geometry.name
    mapping: dict[str, str] = {}
    used: set[str] = set()
    for original in frame.columns:
        if original == geometry_name:
            continue
        base = sanitize_column_name(original)
        candidate = base
        counter = 2
        while candidate in used:
            suffix = f"_{counter}"
            candidate = f"{base[:58 - len(suffix)]}{suffix}"
            counter += 1
        used.add(candidate)
        mapping[str(original)] = candidate
    prepared = frame.rename(columns=mapping).copy()
    if prepared.geometry.name != "geom":
        prepared = prepared.rename_geometry("geom")
    return prepared, mapping


def _postgres_type(series: pd.Series) -> sql.SQL:
    """Map a pandas dtype to a conservative PostgreSQL attribute type."""
    if pd.api.types.is_bool_dtype(series.dtype):
        return sql.SQL("BOOLEAN")
    if pd.api.types.is_integer_dtype(series.dtype):
        return sql.SQL("BIGINT")
    if pd.api.types.is_float_dtype(series.dtype):
        return sql.SQL("DOUBLE PRECISION")
    if pd.api.types.is_datetime64_any_dtype(series.dtype):
        return sql.SQL("TIMESTAMP")
    return sql.SQL("TEXT")


def _python_value(value: Any) -> Any:
    """Convert numpy/pandas scalars to values accepted by psycopg2."""
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return None
    if value is pd.NA:
        return None
    try:
        missing = pd.isna(value)
        if not hasattr(missing, "__len__") and bool(missing):
            return None
    except (TypeError, ValueError):
        return str(value)
    if hasattr(value, "item"):
        value = value.item()
    if isinstance(value, pd.Timestamp):
        return value.to_pydatetime()
    if isinstance(value, (datetime, date, bool, int, float, str)):
        return value
    return str(value)


def import_geodataframe(
    frame: gpd.GeoDataFrame,
    table_name: str,
    *,
    mode: str = "fail",
    batch_size: int = 500,
) -> dict[str, Any]:
    """Create/append a GIS table and insert features in one transaction."""
    table_name = validate_target_table(table_name)
    if mode not in ("fail", "append", "replace"):
        raise PostGISImportError("mode mora biti 'fail', 'append' ili 'replace'.")
    if batch_size <= 0:
        raise PostGISImportError("batch_size mora biti veci od nule.")
    prepared, column_mapping = prepare_import_frame(frame)
    attribute_columns = [column for column in prepared.columns if column != "geom"]

    with cursor_context() as cursor:
        cursor.execute("SELECT to_regclass(%s);", (f"public.{table_name}",))
        exists = cursor.fetchone()[0] is not None
        if exists and mode == "fail":
            raise PostGISImportError(
                f"Tabela {table_name} vec postoji. Izaberite append ili replace."
            )
        if exists and mode == "replace":
            cursor.execute(
                sql.SQL("DROP TABLE {}").format(sql.Identifier(table_name))
            )
            exists = False

        if not exists:
            definitions = [sql.SQL("id BIGSERIAL PRIMARY KEY")]
            definitions.extend(
                sql.SQL("{} {}").format(
                    sql.Identifier(column), _postgres_type(prepared[column])
                )
                for column in attribute_columns
            )
            definitions.append(sql.SQL("geom geometry(Geometry, 4326) NOT NULL"))
            cursor.execute(
                sql.SQL("CREATE TABLE {} ({})").format(
                    sql.Identifier(table_name), sql.SQL(", ").join(definitions)
                )
            )

        insert_columns = attribute_columns + ["geom"]
        placeholders = [sql.Placeholder()] * len(attribute_columns)
        placeholders.append(sql.SQL("ST_GeomFromWKB(%s, 4326)"))
        insert_query = sql.SQL("INSERT INTO {} ({}) VALUES ({})").format(
            sql.Identifier(table_name),
            sql.SQL(", ").join(sql.Identifier(column) for column in insert_columns),
            sql.SQL(", ").join(placeholders),
        )
        rows = []
        for _, row in prepared.iterrows():
            values = [_python_value(row[column]) for column in attribute_columns]
            values.append(psycopg2.Binary(row["geom"].wkb))
            rows.append(tuple(values))
        execute_batch(cursor, insert_query, rows, page_size=batch_size)
        cursor.execute(
            sql.SQL("CREATE INDEX IF NOT EXISTS {} ON {} USING GIST (geom)").format(
                sql.Identifier(f"idx_{table_name}_geom"), sql.Identifier(table_name)
            )
        )
        cursor.execute(
            sql.SQL("SELECT COUNT(*) FROM {}").format(sql.Identifier(table_name))
        )
        total_rows = cursor.fetchone()[0]
    return {
        "table": table_name,
        "inserted_rows": len(prepared),
        "total_rows": total_rows,
        "column_mapping": column_mapping,
        "srid": 4326,
    }


def list_imported_tables() -> list[str]:
    """Return GIS import tables without exposing arbitrary schema objects."""
    with cursor_context() as cursor:
        cursor.execute(
            """
            SELECT table_name FROM information_schema.tables
            WHERE table_schema = 'public' AND table_name LIKE 'gis\\_%' ESCAPE '\\'
            ORDER BY table_name;
            """
        )
        return [row[0] for row in cursor.fetchall()]
