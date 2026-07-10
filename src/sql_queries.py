"""Named relational/spatial reports that return pandas DataFrames."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable
import warnings

import pandas as pd

from src.database import connection_context


QueryFunction = Callable[..., pd.DataFrame]


@dataclass(frozen=True)
class QueryDefinition:
    """Metadata and callable for a named application query."""

    name: str
    description: str
    function: QueryFunction


def _query(sql_text: str, params: tuple[Any, ...] = ()) -> pd.DataFrame:
    """Execute fixed SQL with parameter values and return a DataFrame."""
    with connection_context() as connection:
        with warnings.catch_warnings():
            warnings.filterwarnings(
                "ignore", message="pandas only supports SQLAlchemy connectable.*"
            )
            return pd.read_sql_query(sql_text, connection, params=params)


def rivers_with_settlements(river_id: int | None = None) -> pd.DataFrame:
    """Return rivers and their settlements, optionally for one river."""
    return _query(
        """
        SELECT r.id AS river_id, r.name AS river_name, r.flood_risk,
               s.id AS settlement_id, s.name AS settlement_name,
               s.municipality, s.population, s.risk_level
        FROM rivers r
        LEFT JOIN settlements s ON s.river_id = r.id
        WHERE (%s IS NULL OR r.id = %s)
        ORDER BY r.name, s.name;
        """,
        (river_id, river_id),
    )


def rivers_with_stations(river_id: int | None = None) -> pd.DataFrame:
    """Return rivers and monitoring stations assigned to them."""
    return _query(
        """
        SELECT r.id AS river_id, r.name AS river_name, ms.id AS station_id,
               ms.station_code, ms.name AS station_name, ms.station_status,
               ms.installation_date
        FROM rivers r
        LEFT JOIN monitoring_stations ms ON ms.river_id = r.id
        WHERE (%s IS NULL OR r.id = %s)
        ORDER BY r.name, ms.station_code;
        """,
        (river_id, river_id),
    )


def stations_with_measurements(station_id: int | None = None) -> pd.DataFrame:
    """Return stations and every available measurement."""
    return _query(
        """
        SELECT ms.id AS station_id, ms.station_code, ms.name AS station_name,
               wm.id AS measurement_id, wm.measured_at, wm.water_level_m,
               wm.flow_rate_m3s, wm.temperature_c, wm.alert_status, wm.source
        FROM monitoring_stations ms
        LEFT JOIN water_measurements wm ON wm.station_id = ms.id
        WHERE (%s IS NULL OR ms.id = %s)
        ORDER BY ms.station_code, wm.measured_at DESC;
        """,
        (station_id, station_id),
    )


def stations_with_latest_measurement(
    station_status: str | None = None,
) -> pd.DataFrame:
    """Return each station with its latest measurement using LATERAL."""
    return _query(
        """
        SELECT ms.id AS station_id, ms.station_code, ms.name AS station_name,
               ms.station_status, latest.measured_at, latest.water_level_m,
               latest.flow_rate_m3s, latest.temperature_c, latest.alert_status
        FROM monitoring_stations ms
        LEFT JOIN LATERAL (
            SELECT wm.* FROM water_measurements wm
            WHERE wm.station_id = ms.id
            ORDER BY wm.measured_at DESC LIMIT 1
        ) latest ON TRUE
        WHERE (%s IS NULL OR ms.station_status = %s)
        ORDER BY ms.station_code;
        """,
        (station_status, station_status),
    )


def infrastructure_with_settlement_and_river(
    object_type: str | None = None,
) -> pd.DataFrame:
    """Return infrastructure with its settlement and associated river."""
    return _query(
        """
        SELECT io.id, io.name AS object_name, io.object_type, io.risk_level,
               io.construction_year, io.capacity,
               s.name AS settlement_name, s.municipality,
               r.id AS river_id, r.name AS river_name
        FROM infrastructure_objects io
        JOIN settlements s ON s.id = io.settlement_id
        JOIN rivers r ON r.id = s.river_id
        WHERE (%s IS NULL OR io.object_type = %s)
        ORDER BY r.name, s.name, io.name;
        """,
        (object_type, object_type),
    )


def flood_events_with_river(
    severity: str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
) -> pd.DataFrame:
    """Return flood events and rivers, filtered by severity/date range."""
    return _query(
        """
        SELECT fe.id AS event_id, fe.event_date, fe.severity,
               fe.maximum_water_level_m, fe.affected_area_ha,
               fe.description, fe.data_source, r.id AS river_id,
               r.name AS river_name
        FROM flood_events fe
        JOIN rivers r ON r.id = fe.river_id
        WHERE (%s IS NULL OR fe.severity = %s)
          AND (%s IS NULL OR fe.event_date >= %s::date)
          AND (%s IS NULL OR fe.event_date <= %s::date)
        ORDER BY fe.event_date DESC, r.name;
        """,
        (severity, severity, date_from, date_from, date_to, date_to),
    )


def flood_zones_with_event_and_river(
    risk_class: str | None = None,
) -> pd.DataFrame:
    """Return zones with optional event and river information."""
    return _query(
        """
        SELECT fz.id AS zone_id, fz.zone_name, fz.risk_class, fz.confidence,
               fz.area_ha, fz.detected_at, fe.id AS event_id, fe.event_date,
               fe.severity, r.id AS river_id, r.name AS river_name
        FROM flood_zones fz
        LEFT JOIN flood_events fe ON fe.id = fz.flood_event_id
        LEFT JOIN rivers r ON r.id = fe.river_id
        WHERE (%s IS NULL OR fz.risk_class = %s)
        ORDER BY fz.detected_at DESC, fz.zone_name;
        """,
        (risk_class, risk_class),
    )


def high_risk_settlements(min_population: int = 0) -> pd.DataFrame:
    """Return high-risk settlements above a population threshold."""
    return _query(
        """
        SELECT s.id, s.name, s.municipality, s.population, s.elevation_m,
               s.risk_level, r.id AS river_id, r.name AS river_name
        FROM settlements s
        JOIN rivers r ON r.id = s.river_id
        WHERE s.risk_level = 'high' AND s.population >= %s
        ORDER BY s.population DESC;
        """,
        (min_population,),
    )


def alert_measurements(min_water_level_m: float = 0.0) -> pd.DataFrame:
    """Return warning/critical measurements above a water-level threshold."""
    return _query(
        """
        SELECT wm.id AS measurement_id, wm.measured_at, wm.water_level_m,
               wm.flow_rate_m3s, wm.alert_status, ms.id AS station_id,
               ms.station_code, ms.name AS station_name, r.name AS river_name
        FROM water_measurements wm
        JOIN monitoring_stations ms ON ms.id = wm.station_id
        JOIN rivers r ON r.id = ms.river_id
        WHERE wm.alert_status IN ('warning', 'critical')
          AND wm.water_level_m > %s
        ORDER BY wm.water_level_m DESC, wm.measured_at DESC;
        """,
        (min_water_level_m,),
    )


def river_water_level_statistics(date_from: str, date_to: str) -> pd.DataFrame:
    """Return average/max water levels per river for an inclusive period."""
    return _query(
        """
        SELECT r.id AS river_id, r.name AS river_name,
               COUNT(wm.id) AS measurement_count,
               ROUND(AVG(wm.water_level_m), 2) AS average_water_level_m,
               MAX(wm.water_level_m) AS maximum_water_level_m
        FROM rivers r
        JOIN monitoring_stations ms ON ms.river_id = r.id
        JOIN water_measurements wm ON wm.station_id = ms.id
        WHERE wm.measured_at >= %s::timestamp
          AND wm.measured_at < (%s::date + INTERVAL '1 day')
        GROUP BY r.id, r.name
        ORDER BY r.name;
        """,
        (date_from, date_to),
    )


def infrastructure_intersecting_flood_zones(
    zone_id: int | None = None,
) -> pd.DataFrame:
    """Return infrastructure points intersecting flood-zone polygons."""
    return _query(
        """
        SELECT io.id AS object_id, io.name AS object_name, io.object_type,
               fz.id AS zone_id, fz.zone_name, fz.risk_class,
               ST_AsText(io.geom) AS object_wkt
        FROM infrastructure_objects io
        JOIN flood_zones fz ON ST_Intersects(io.geom, fz.geom)
        WHERE (%s IS NULL OR fz.id = %s)
        ORDER BY fz.zone_name, io.name;
        """,
        (zone_id, zone_id),
    )


def settlements_within_distance_of_river(
    distance_m: float,
    river_id: int | None = None,
) -> pd.DataFrame:
    """Return settlements within a metric distance of a river."""
    if distance_m < 0:
        raise ValueError("distance_m ne moze biti negativan.")
    return _query(
        """
        SELECT s.id AS settlement_id, s.name AS settlement_name,
               r.id AS river_id, r.name AS river_name,
               ROUND(ST_Distance(s.geom::geography, r.geom::geography)) AS distance_m
        FROM settlements s
        JOIN rivers r ON (%s IS NULL OR r.id = %s)
        WHERE ST_DWithin(s.geom::geography, r.geom::geography, %s)
        ORDER BY distance_m, s.name, r.name;
        """,
        (river_id, river_id, distance_m),
    )


def nearest_station_per_settlement() -> pd.DataFrame:
    """Return the nearest monitoring station to every settlement."""
    return _query(
        """
        SELECT s.id AS settlement_id, s.name AS settlement_name,
               nearest.station_id, nearest.station_code, nearest.station_name,
               ROUND(nearest.distance_m) AS distance_m
        FROM settlements s
        CROSS JOIN LATERAL (
            SELECT ms.id AS station_id, ms.station_code,
                   ms.name AS station_name,
                   ST_Distance(s.geom::geography, ms.geom::geography) AS distance_m
            FROM monitoring_stations ms
            ORDER BY s.geom <-> ms.geom
            LIMIT 1
        ) nearest
        ORDER BY s.name;
        """
    )


QUERY_REGISTRY: dict[str, QueryDefinition] = {
    "rivers_with_settlements": QueryDefinition("Reke i naselja", "Naselja povezana sa svakom rekom.", rivers_with_settlements),
    "rivers_with_stations": QueryDefinition("Reke i stanice", "Monitoring stanice svake reke.", rivers_with_stations),
    "stations_with_measurements": QueryDefinition("Stanice i merenja", "Sva merenja po stanici.", stations_with_measurements),
    "stations_with_latest_measurement": QueryDefinition("Poslednje merenje", "Najnovije merenje svake stanice.", stations_with_latest_measurement),
    "infrastructure_with_settlement_and_river": QueryDefinition("Infrastruktura, naselje i reka", "Povezani infrastrukturni kontekst.", infrastructure_with_settlement_and_river),
    "flood_events_with_river": QueryDefinition("Dogadjaji i reke", "Poplavni dogadjaji po reci.", flood_events_with_river),
    "flood_zones_with_event_and_river": QueryDefinition("Zone, dogadjaji i reke", "Poreklo detektovanih zona.", flood_zones_with_event_and_river),
    "high_risk_settlements": QueryDefinition("Naselja visokog rizika", "Visok rizik uz prag stanovnistva.", high_risk_settlements),
    "alert_measurements": QueryDefinition("Upozoravajuca merenja", "Warning/critical iznad praga.", alert_measurements),
    "river_water_level_statistics": QueryDefinition("Statistika nivoa po reci", "Prosek i maksimum u periodu.", river_water_level_statistics),
    "infrastructure_intersecting_flood_zones": QueryDefinition("Infrastruktura u zonama", "Objekti koji seku poplavne zone.", infrastructure_intersecting_flood_zones),
    "settlements_within_distance_of_river": QueryDefinition("Naselja blizu reka", "Naselja unutar zadatog rastojanja.", settlements_within_distance_of_river),
    "nearest_station_per_settlement": QueryDefinition("Najblize stanice", "Najbliza stanica svakom naselju.", nearest_station_per_settlement),
}


def execute_named_query(query_key: str, **filters: Any) -> pd.DataFrame:
    """Execute a registered query by validated key."""
    try:
        definition = QUERY_REGISTRY[query_key]
    except KeyError as exc:
        raise ValueError(f"Nepoznat upit: {query_key}") from exc
    return definition.function(**filters)


def dataframe_to_csv(frame: pd.DataFrame) -> bytes:
    """Serialize a query result as UTF-8 CSV with a BOM for spreadsheet tools."""
    return frame.to_csv(index=False).encode("utf-8-sig")


def export_dataframe_to_csv(frame: pd.DataFrame, destination: str | Path) -> Path:
    """Write a query result to CSV and return the resolved output path."""
    path = Path(destination)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(dataframe_to_csv(frame))
    return path.resolve()
