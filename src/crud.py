"""Whitelisted CRUD operations and pandas/GeoPandas table readers."""

from __future__ import annotations

from dataclasses import dataclass
import json
from typing import Any, Mapping, Sequence
import warnings

import pandas as pd
import psycopg2
from psycopg2 import sql

from src.database import connection_context, cursor_context


@dataclass(frozen=True)
class TableSpec:
    """Allowed columns and geometry metadata for one managed table."""

    columns: tuple[str, ...]
    geometry_type: str | None = None

    @property
    def writable_columns(self) -> tuple[str, ...]:
        """Return columns accepted by create/update, excluding generated id/geom."""
        return tuple(column for column in self.columns if column not in ("id", "geom"))


TABLE_SPECS: dict[str, TableSpec] = {
    "rivers": TableSpec(
        ("id", "name", "river_type", "length_km", "average_flow_m3s",
         "flood_risk", "description", "geom"),
        "LineString",
    ),
    "settlements": TableSpec(
        ("id", "name", "municipality", "population", "elevation_m", "river_id",
         "risk_level", "geom"),
        "Point",
    ),
    "monitoring_stations": TableSpec(
        ("id", "station_code", "name", "river_id", "installation_date",
         "station_status", "description", "geom"),
        "Point",
    ),
    "water_measurements": TableSpec(
        ("id", "station_id", "measured_at", "water_level_m", "flow_rate_m3s",
         "temperature_c", "alert_status", "source"),
    ),
    "infrastructure_objects": TableSpec(
        ("id", "name", "object_type", "settlement_id", "construction_year",
         "capacity", "risk_level", "geom"),
        "Point",
    ),
    "flood_events": TableSpec(
        ("id", "river_id", "event_date", "severity", "maximum_water_level_m",
         "affected_area_ha", "description", "data_source"),
    ),
    "flood_zones": TableSpec(
        ("id", "flood_event_id", "zone_name", "risk_class", "source",
         "confidence", "area_ha", "detected_at", "notes", "geom"),
        "MultiPolygon",
    ),
}

DEPENDENCIES: dict[str, tuple[tuple[str, str], ...]] = {
    "rivers": (
        ("settlements", "river_id"),
        ("monitoring_stations", "river_id"),
        ("flood_events", "river_id"),
    ),
    "settlements": (("infrastructure_objects", "settlement_id"),),
    "monitoring_stations": (("water_measurements", "station_id"),),
    "flood_events": (("flood_zones", "flood_event_id"),),
}

FILTER_OPERATORS = {
    "eq": sql.SQL("= %s"),
    "ne": sql.SQL("<> %s"),
    "gt": sql.SQL("> %s"),
    "gte": sql.SQL(">= %s"),
    "lt": sql.SQL("< %s"),
    "lte": sql.SQL("<= %s"),
    "contains": sql.SQL("ILIKE %s"),
    "in": sql.SQL("= ANY(%s)"),
}


class CrudError(RuntimeError):
    """Raised for invalid or failed CRUD operations."""


class ValidationError(CrudError):
    """Raised when a table, column, filter or geometry input is not allowed."""


class DependencyError(CrudError):
    """Raised when dependent rows make deletion unsafe."""


def get_table_spec(table_name: str) -> TableSpec:
    """Validate a table name against the explicit whitelist."""
    try:
        return TABLE_SPECS[table_name]
    except KeyError as exc:
        raise ValidationError(f"Tabela '{table_name}' nije dozvoljena.") from exc


def _validate_columns(table_name: str, columns: Sequence[str]) -> None:
    spec = get_table_spec(table_name)
    invalid = sorted(set(columns) - set(spec.columns))
    if invalid:
        raise ValidationError(
            f"Nedozvoljene kolone za tabelu {table_name}: {', '.join(invalid)}."
        )


def _select_columns(table_name: str, geometry_format: str) -> sql.Composed:
    spec = get_table_spec(table_name)
    if geometry_format not in ("exclude", "wkt"):
        raise ValidationError("geometry_format mora biti 'exclude' ili 'wkt'.")
    parts: list[sql.Composable] = []
    for column in spec.columns:
        if column == "geom":
            if geometry_format == "wkt":
                parts.append(
                    sql.SQL("ST_AsText({}) AS geometry_wkt").format(
                        sql.Identifier("geom")
                    )
                )
        else:
            parts.append(sql.Identifier(column))
    return sql.SQL(", ").join(parts)


def _build_filters(
    table_name: str, filters: Mapping[str, Any] | None
) -> tuple[sql.Composable, list[Any]]:
    if not filters:
        return sql.SQL(""), []
    conditions: list[sql.Composable] = []
    params: list[Any] = []
    for raw_key, raw_value in filters.items():
        column, separator, operator = raw_key.partition("__")
        operator = operator if separator else "eq"
        _validate_columns(table_name, (column,))
        if column == "geom":
            raise ValidationError("Geometrija se ne filtrira generickim filterom.")
        if operator not in FILTER_OPERATORS:
            raise ValidationError(f"Operator '{operator}' nije dozvoljen.")
        if operator == "in":
            if not isinstance(raw_value, (list, tuple)) or not raw_value:
                raise ValidationError("Operator __in zahteva nepraznu listu ili tuple.")
            value = list(raw_value)
        elif operator == "contains":
            value = f"%{raw_value}%"
        else:
            value = raw_value
        conditions.append(
            sql.SQL("{} ").format(sql.Identifier(column)) + FILTER_OPERATORS[operator]
        )
        params.append(value)
    return sql.SQL(" WHERE ") + sql.SQL(" AND ").join(conditions), params


def _read_dataframe(query: sql.Composable, params: Sequence[Any]) -> pd.DataFrame:
    """Execute a composed SELECT and return a pandas DataFrame."""
    with connection_context() as connection:
        with warnings.catch_warnings():
            warnings.filterwarnings(
                "ignore", message="pandas only supports SQLAlchemy connectable.*"
            )
            return pd.read_sql_query(
                query.as_string(connection), connection, params=params
            )


def read_all(
    table_name: str,
    *,
    geometry_format: str = "exclude",
    filters: Mapping[str, Any] | None = None,
    sort_by: str = "id",
    ascending: bool = True,
    limit: int | None = None,
    offset: int = 0,
) -> pd.DataFrame:
    """Read, filter, sort and paginate any whitelisted table."""
    get_table_spec(table_name)
    _validate_columns(table_name, (sort_by,))
    if limit is not None and limit <= 0:
        raise ValidationError("limit mora biti veci od nule.")
    if offset < 0:
        raise ValidationError("offset ne moze biti negativan.")

    where_sql, params = _build_filters(table_name, filters)
    query = (
        sql.SQL("SELECT {} FROM {}").format(
            _select_columns(table_name, geometry_format),
            sql.Identifier(table_name),
        )
        + where_sql
        + sql.SQL(" ORDER BY {} {}").format(
            sql.Identifier(sort_by),
            sql.SQL("ASC" if ascending else "DESC"),
        )
    )
    if limit is not None:
        query += sql.SQL(" LIMIT %s OFFSET %s")
        params.extend((limit, offset))
    elif offset:
        query += sql.SQL(" OFFSET %s")
        params.append(offset)
    return _read_dataframe(query, params)


def read_by_id(
    table_name: str, row_id: int, *, geometry_format: str = "wkt"
) -> dict[str, Any] | None:
    """Read one row by primary key, returning None when it does not exist."""
    if row_id <= 0:
        raise ValidationError("row_id mora biti pozitivan ceo broj.")
    frame = read_all(
        table_name,
        geometry_format=geometry_format,
        filters={"id": row_id},
        limit=1,
    )
    return None if frame.empty else frame.iloc[0].to_dict()


def read_geodataframe(
    table_name: str,
    *,
    filters: Mapping[str, Any] | None = None,
    sort_by: str = "id",
    ascending: bool = True,
    limit: int | None = None,
    offset: int = 0,
):
    """Read a spatial table as a GeoDataFrame in EPSG:4326."""
    import geopandas as gpd

    spec = get_table_spec(table_name)
    if spec.geometry_type is None:
        raise ValidationError(f"Tabela {table_name} nema geometry kolonu.")
    _validate_columns(table_name, (sort_by,))
    if limit is not None and limit <= 0:
        raise ValidationError("limit mora biti veci od nule.")
    if offset < 0:
        raise ValidationError("offset ne moze biti negativan.")
    where_sql, params = _build_filters(table_name, filters)
    query = (
        sql.SQL("SELECT {} FROM {}").format(
            sql.SQL(", ").join(sql.Identifier(column) for column in spec.columns),
            sql.Identifier(table_name),
        )
        + where_sql
        + sql.SQL(" ORDER BY {} {}").format(
            sql.Identifier(sort_by), sql.SQL("ASC" if ascending else "DESC")
        )
    )
    if limit is not None:
        query += sql.SQL(" LIMIT %s OFFSET %s")
        params.extend((limit, offset))
    elif offset:
        query += sql.SQL(" OFFSET %s")
        params.append(offset)
    with connection_context() as connection:
        with warnings.catch_warnings():
            warnings.filterwarnings(
                "ignore", message="pandas only supports SQLAlchemy connectable.*"
            )
            return gpd.read_postgis(
                query.as_string(connection),
                connection,
                geom_col="geom",
                crs="EPSG:4326",
                params=params,
            )


def _geometry_expression(
    spec: TableSpec,
    *,
    longitude: float | None,
    latitude: float | None,
    geometry: str | Mapping[str, Any] | None,
    geometry_format: str,
) -> tuple[sql.Composable | None, list[Any]]:
    if spec.geometry_type is None:
        if any(value is not None for value in (longitude, latitude, geometry)):
            raise ValidationError("Tabela nema geometry kolonu.")
        return None, []
    if longitude is not None or latitude is not None:
        if spec.geometry_type != "Point":
            raise ValidationError("longitude/latitude su dozvoljeni samo za Point.")
        if longitude is None or latitude is None:
            raise ValidationError("Potrebni su i longitude i latitude.")
        if not (-180 <= longitude <= 180 and -90 <= latitude <= 90):
            raise ValidationError("Longitude/latitude su van dozvoljenog opsega.")
        return sql.SQL("ST_SetSRID(ST_MakePoint(%s, %s), 4326)"), [longitude, latitude]
    if geometry is None:
        return None, []
    if geometry_format == "wkt":
        if not isinstance(geometry, str):
            raise ValidationError("WKT geometrija mora biti string.")
        expression = sql.SQL("ST_SetSRID(ST_GeomFromText(%s), 4326)")
        if spec.geometry_type == "MultiPolygon":
            expression = sql.SQL("ST_Multi(") + expression + sql.SQL(")")
        return expression, [geometry]
    if geometry_format == "geojson":
        serialized = json.dumps(geometry) if isinstance(geometry, Mapping) else geometry
        expression = sql.SQL("ST_SetSRID(ST_GeomFromGeoJSON(%s), 4326)")
        if spec.geometry_type == "MultiPolygon":
            expression = sql.SQL("ST_Multi(") + expression + sql.SQL(")")
        return expression, [serialized]
    raise ValidationError("geometry_format mora biti 'wkt' ili 'geojson'.")


def create(
    table_name: str,
    data: Mapping[str, Any],
    *,
    longitude: float | None = None,
    latitude: float | None = None,
    geometry: str | Mapping[str, Any] | None = None,
    geometry_format: str = "wkt",
) -> int:
    """Create a row using only whitelisted columns and parameterized values."""
    spec = get_table_spec(table_name)
    _validate_columns(table_name, tuple(data))
    invalid = sorted(set(data) - set(spec.writable_columns))
    if invalid:
        raise ValidationError(f"Kolone nisu upisive: {', '.join(invalid)}.")
    geometry_sql, geometry_params = _geometry_expression(
        spec,
        longitude=longitude,
        latitude=latitude,
        geometry=geometry,
        geometry_format=geometry_format,
    )
    columns = list(data)
    expressions: list[sql.Composable] = [sql.Placeholder()] * len(columns)
    params = list(data.values())
    if geometry_sql is not None:
        columns.append("geom")
        expressions.append(geometry_sql)
        params.extend(geometry_params)
    if not columns:
        raise ValidationError("Nema podataka za unos.")
    query = sql.SQL("INSERT INTO {} ({}) VALUES ({}) RETURNING id").format(
        sql.Identifier(table_name),
        sql.SQL(", ").join(sql.Identifier(column) for column in columns),
        sql.SQL(", ").join(expressions),
    )
    try:
        with cursor_context() as cursor:
            cursor.execute(query, params)
            return cursor.fetchone()[0]
    except psycopg2.IntegrityError as exc:
        raise CrudError(f"Unos u tabelu {table_name} nije uspeo: {exc.diag.message_primary}") from exc


def update(
    table_name: str,
    row_id: int,
    data: Mapping[str, Any],
    *,
    longitude: float | None = None,
    latitude: float | None = None,
    geometry: str | Mapping[str, Any] | None = None,
    geometry_format: str = "wkt",
) -> bool:
    """Update a row and optionally replace its geometry."""
    spec = get_table_spec(table_name)
    _validate_columns(table_name, tuple(data))
    invalid = sorted(set(data) - set(spec.writable_columns))
    if invalid:
        raise ValidationError(f"Kolone nisu upisive: {', '.join(invalid)}.")
    geometry_sql, geometry_params = _geometry_expression(
        spec,
        longitude=longitude,
        latitude=latitude,
        geometry=geometry,
        geometry_format=geometry_format,
    )
    assignments = [
        sql.SQL("{} = %s").format(sql.Identifier(column)) for column in data
    ]
    params = list(data.values())
    if geometry_sql is not None:
        assignments.append(sql.SQL("geom = ") + geometry_sql)
        params.extend(geometry_params)
    if not assignments:
        raise ValidationError("Nema podataka za izmenu.")
    params.append(row_id)
    query = sql.SQL("UPDATE {} SET {} WHERE id = %s").format(
        sql.Identifier(table_name), sql.SQL(", ").join(assignments)
    )
    try:
        with cursor_context() as cursor:
            cursor.execute(query, params)
            return cursor.rowcount == 1
    except psycopg2.IntegrityError as exc:
        raise CrudError(f"Izmena u tabeli {table_name} nije uspela: {exc.diag.message_primary}") from exc


def dependent_rows(table_name: str, row_id: int) -> dict[str, int]:
    """Return non-zero dependent row counts for a potential deletion."""
    get_table_spec(table_name)
    counts: dict[str, int] = {}
    with cursor_context() as cursor:
        for child_table, foreign_key in DEPENDENCIES.get(table_name, ()):
            query = sql.SQL("SELECT COUNT(*) FROM {} WHERE {} = %s").format(
                sql.Identifier(child_table), sql.Identifier(foreign_key)
            )
            cursor.execute(query, (row_id,))
            count = cursor.fetchone()[0]
            if count:
                counts[child_table] = count
    return counts


def delete(table_name: str, row_id: int) -> bool:
    """Delete a row only when no dependent foreign-key rows exist."""
    dependencies = dependent_rows(table_name, row_id)
    if dependencies:
        details = ", ".join(f"{table}: {count}" for table, count in dependencies.items())
        raise DependencyError(
            f"Red {row_id} iz tabele {table_name} ne moze biti obrisan; "
            f"postoje zavisni redovi ({details})."
        )
    query = sql.SQL("DELETE FROM {} WHERE id = %s").format(sql.Identifier(table_name))
    try:
        with cursor_context() as cursor:
            cursor.execute(query, (row_id,))
            return cursor.rowcount == 1
    except psycopg2.IntegrityError as exc:
        raise DependencyError(
            f"Brisanje je odbijeno zbog veze sa drugim podacima: {exc.diag.message_primary}"
        ) from exc


def read_rivers(**kwargs: Any) -> pd.DataFrame:
    """Read the rivers table into a DataFrame."""
    return read_all("rivers", **kwargs)


def read_settlements(**kwargs: Any) -> pd.DataFrame:
    """Read the settlements table into a DataFrame."""
    return read_all("settlements", **kwargs)


def read_monitoring_stations(**kwargs: Any) -> pd.DataFrame:
    """Read monitoring stations into a DataFrame."""
    return read_all("monitoring_stations", **kwargs)


def read_water_measurements(**kwargs: Any) -> pd.DataFrame:
    """Read water measurements into a DataFrame."""
    return read_all("water_measurements", **kwargs)


def read_infrastructure_objects(**kwargs: Any) -> pd.DataFrame:
    """Read infrastructure objects into a DataFrame."""
    return read_all("infrastructure_objects", **kwargs)


def read_flood_events(**kwargs: Any) -> pd.DataFrame:
    """Read flood events into a DataFrame."""
    return read_all("flood_events", **kwargs)


def read_flood_zones(**kwargs: Any) -> pd.DataFrame:
    """Read flood zones into a DataFrame."""
    return read_all("flood_zones", **kwargs)
