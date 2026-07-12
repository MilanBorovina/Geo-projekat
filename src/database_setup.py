"""PostGIS extension, relational schema, indexes and verification."""

from __future__ import annotations

from collections.abc import Iterable

from src.database import check_connection, cursor_context


TABLE_NAMES = (
    "rivers",
    "settlements",
    "monitoring_stations",
    "water_measurements",
    "infrastructure_objects",
    "flood_events",
    "flood_zones",
)

GEOMETRY_TABLES = (
    "rivers",
    "settlements",
    "monitoring_stations",
    "infrastructure_objects",
    "flood_zones",
)

SCHEMA_STATEMENTS = (
    "CREATE EXTENSION IF NOT EXISTS postgis;",
    """
    CREATE TABLE IF NOT EXISTS rivers (
        id SERIAL PRIMARY KEY,
        name VARCHAR(120) NOT NULL UNIQUE,
        river_type VARCHAR(50),
        length_km NUMERIC(10, 2) CHECK (length_km IS NULL OR length_km >= 0),
        average_flow_m3s NUMERIC(12, 2)
            CHECK (average_flow_m3s IS NULL OR average_flow_m3s >= 0),
        flood_risk VARCHAR(10) NOT NULL DEFAULT 'medium'
            CHECK (flood_risk IN ('low', 'medium', 'high')),
        description TEXT,
        geom geometry(LineString, 4326) NOT NULL
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS settlements (
        id SERIAL PRIMARY KEY,
        name VARCHAR(120) NOT NULL,
        municipality VARCHAR(120) NOT NULL,
        population INTEGER CHECK (population IS NULL OR population >= 0),
        elevation_m NUMERIC(8, 2),
        river_id INTEGER NOT NULL REFERENCES rivers(id)
            ON UPDATE CASCADE ON DELETE RESTRICT,
        risk_level VARCHAR(10) NOT NULL DEFAULT 'medium'
            CHECK (risk_level IN ('low', 'medium', 'high')),
        geom geometry(Point, 4326) NOT NULL,
        CONSTRAINT uq_settlements_name_municipality UNIQUE (name, municipality)
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS monitoring_stations (
        id SERIAL PRIMARY KEY,
        station_code VARCHAR(30) NOT NULL UNIQUE,
        name VARCHAR(120) NOT NULL,
        river_id INTEGER NOT NULL REFERENCES rivers(id)
            ON UPDATE CASCADE ON DELETE RESTRICT,
        installation_date DATE,
        station_status VARCHAR(15) NOT NULL DEFAULT 'active'
            CHECK (station_status IN ('active', 'inactive', 'maintenance')),
        description TEXT,
        geom geometry(Point, 4326) NOT NULL
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS water_measurements (
        id SERIAL PRIMARY KEY,
        station_id INTEGER NOT NULL REFERENCES monitoring_stations(id)
            ON UPDATE CASCADE ON DELETE CASCADE,
        measured_at TIMESTAMP NOT NULL,
        water_level_m NUMERIC(8, 2),
        flow_rate_m3s NUMERIC(12, 2) CHECK (flow_rate_m3s IS NULL OR flow_rate_m3s >= 0),
        temperature_c NUMERIC(5, 2),
        alert_status VARCHAR(10) NOT NULL DEFAULT 'normal'
            CHECK (alert_status IN ('normal', 'warning', 'critical')),
        source VARCHAR(120),
        CONSTRAINT uq_measurement_station_time UNIQUE (station_id, measured_at)
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS infrastructure_objects (
        id SERIAL PRIMARY KEY,
        name VARCHAR(160) NOT NULL,
        object_type VARCHAR(50) NOT NULL,
        settlement_id INTEGER NOT NULL REFERENCES settlements(id)
            ON UPDATE CASCADE ON DELETE RESTRICT,
        construction_year INTEGER
            CHECK (construction_year IS NULL OR construction_year BETWEEN 1800 AND 2100),
        capacity INTEGER CHECK (capacity IS NULL OR capacity >= 0),
        risk_level VARCHAR(10) NOT NULL DEFAULT 'medium'
            CHECK (risk_level IN ('low', 'medium', 'high')),
        geom geometry(Point, 4326) NOT NULL,
        CONSTRAINT uq_infrastructure_name_settlement UNIQUE (name, settlement_id)
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS flood_events (
        id SERIAL PRIMARY KEY,
        river_id INTEGER NOT NULL REFERENCES rivers(id)
            ON UPDATE CASCADE ON DELETE RESTRICT,
        event_date DATE NOT NULL,
        severity VARCHAR(10) NOT NULL
            CHECK (severity IN ('low', 'medium', 'high', 'extreme')),
        maximum_water_level_m NUMERIC(8, 2)
            CHECK (maximum_water_level_m IS NULL OR maximum_water_level_m >= 0),
        affected_area_ha NUMERIC(14, 2)
            CHECK (affected_area_ha IS NULL OR affected_area_ha >= 0),
        description TEXT,
        data_source VARCHAR(120),
        CONSTRAINT uq_flood_event_river_date UNIQUE (river_id, event_date)
    );
    """,
    """
    CREATE TABLE IF NOT EXISTS flood_zones (
        id SERIAL PRIMARY KEY,
        flood_event_id INTEGER REFERENCES flood_events(id)
            ON UPDATE CASCADE ON DELETE SET NULL,
        zone_name VARCHAR(160) NOT NULL UNIQUE,
        risk_class VARCHAR(10) NOT NULL
            CHECK (risk_class IN ('low', 'medium', 'high', 'extreme')),
        source VARCHAR(120),
        confidence NUMERIC(5, 4)
            CHECK (confidence IS NULL OR confidence BETWEEN 0 AND 1),
        area_ha NUMERIC(14, 2) CHECK (area_ha IS NULL OR area_ha >= 0),
        detected_at TIMESTAMP NOT NULL,
        notes TEXT,
        geom geometry(MultiPolygon, 4326) NOT NULL
    );
    """,
    """
    ALTER TABLE flood_zones
    ALTER COLUMN geom TYPE geometry(MultiPolygon, 4326)
    USING ST_Multi(geom);
    """,
    """
    ALTER TABLE water_measurements
    DROP CONSTRAINT IF EXISTS water_measurements_water_level_m_check;
    """,
)

INDEX_STATEMENTS = (
    "CREATE INDEX IF NOT EXISTS idx_rivers_geom ON rivers USING GIST (geom);",
    "CREATE INDEX IF NOT EXISTS idx_settlements_geom ON settlements USING GIST (geom);",
    "CREATE INDEX IF NOT EXISTS idx_stations_geom ON monitoring_stations USING GIST (geom);",
    "CREATE INDEX IF NOT EXISTS idx_infrastructure_geom ON infrastructure_objects USING GIST (geom);",
    "CREATE INDEX IF NOT EXISTS idx_flood_zones_geom ON flood_zones USING GIST (geom);",
    "CREATE INDEX IF NOT EXISTS idx_settlements_river_id ON settlements (river_id);",
    "CREATE INDEX IF NOT EXISTS idx_stations_river_id ON monitoring_stations (river_id);",
    "CREATE INDEX IF NOT EXISTS idx_measurements_station_id ON water_measurements (station_id);",
    "CREATE INDEX IF NOT EXISTS idx_measurements_measured_at ON water_measurements (measured_at);",
    "CREATE INDEX IF NOT EXISTS idx_infrastructure_settlement_id ON infrastructure_objects (settlement_id);",
    "CREATE INDEX IF NOT EXISTS idx_events_river_id ON flood_events (river_id);",
    "CREATE INDEX IF NOT EXISTS idx_events_event_date ON flood_events (event_date);",
    "CREATE INDEX IF NOT EXISTS idx_zones_event_id ON flood_zones (flood_event_id);",
    "CREATE INDEX IF NOT EXISTS idx_zones_detected_at ON flood_zones (detected_at);",
)

EXPECTED_INDEXES = (
    "idx_rivers_geom",
    "idx_settlements_geom",
    "idx_stations_geom",
    "idx_infrastructure_geom",
    "idx_flood_zones_geom",
    "idx_settlements_river_id",
    "idx_stations_river_id",
    "idx_measurements_station_id",
    "idx_measurements_measured_at",
    "idx_infrastructure_settlement_id",
    "idx_events_river_id",
    "idx_events_event_date",
    "idx_zones_event_id",
    "idx_zones_detected_at",
)


def _execute_statements(statements: Iterable[str]) -> None:
    """Execute trusted, static schema statements in one transaction."""
    with cursor_context() as cursor:
        for statement in statements:
            cursor.execute(statement)


def setup_database() -> dict[str, str]:
    """Check connectivity and create PostGIS tables and indexes idempotently."""
    connection_info = check_connection()
    _execute_statements(SCHEMA_STATEMENTS)
    _execute_statements(INDEX_STATEMENTS)
    return connection_info


def verify_database() -> dict[str, object]:
    """Verify PostGIS, tables, row counts, geometry metadata and foreign keys."""
    result: dict[str, object] = {}
    with cursor_context() as cursor:
        cursor.execute("SELECT PostGIS_Full_Version();")
        result["postgis_version"] = cursor.fetchone()[0]

        cursor.execute(
            """
            SELECT table_name
            FROM information_schema.tables
            WHERE table_schema = 'public' AND table_name = ANY(%s)
            ORDER BY table_name;
            """,
            (list(TABLE_NAMES),),
        )
        existing_tables = {row[0] for row in cursor.fetchall()}
        result["tables"] = sorted(existing_tables)
        result["missing_tables"] = sorted(set(TABLE_NAMES) - existing_tables)

        row_counts: dict[str, int] = {}
        for table_name in TABLE_NAMES:
            if table_name in existing_tables:
                # Names come only from the module-level allowlist.
                cursor.execute(f'SELECT COUNT(*) FROM "{table_name}";')
                row_counts[table_name] = cursor.fetchone()[0]
        result["row_counts"] = row_counts

        geometry_checks: dict[str, dict[str, int]] = {}
        for table_name in GEOMETRY_TABLES:
            if table_name in existing_tables:
                cursor.execute(
                    f"""
                    SELECT
                        COUNT(*) FILTER (WHERE geom IS NULL OR NOT ST_IsValid(geom)),
                        COUNT(*) FILTER (WHERE geom IS NOT NULL AND ST_SRID(geom) <> 4326)
                    FROM "{table_name}";
                    """
                )
                invalid, wrong_srid = cursor.fetchone()
                geometry_checks[table_name] = {
                    "invalid_or_null": invalid,
                    "wrong_srid": wrong_srid,
                }
        result["geometry_checks"] = geometry_checks

        cursor.execute(
            """
            SELECT tc.constraint_name, tc.table_name, kcu.column_name,
                   ccu.table_name AS referenced_table
            FROM information_schema.table_constraints AS tc
            JOIN information_schema.key_column_usage AS kcu
              ON tc.constraint_name = kcu.constraint_name
             AND tc.constraint_schema = kcu.constraint_schema
            JOIN information_schema.constraint_column_usage AS ccu
              ON ccu.constraint_name = tc.constraint_name
             AND ccu.constraint_schema = tc.constraint_schema
            WHERE tc.constraint_type = 'FOREIGN KEY'
              AND tc.table_schema = 'public'
              AND tc.table_name = ANY(%s)
            ORDER BY tc.table_name, tc.constraint_name;
            """,
            (list(TABLE_NAMES),),
        )
        result["foreign_keys"] = [
            {
                "name": name,
                "table": table,
                "column": column,
                "referenced_table": referenced,
            }
            for name, table, column, referenced in cursor.fetchall()
        ]

        cursor.execute(
            """
            SELECT tc.table_name, kcu.column_name, tc.constraint_name
            FROM information_schema.table_constraints tc
            JOIN information_schema.key_column_usage kcu
              ON tc.constraint_name = kcu.constraint_name
             AND tc.constraint_schema = kcu.constraint_schema
            WHERE tc.constraint_type = 'PRIMARY KEY'
              AND tc.table_schema = 'public'
              AND tc.table_name = ANY(%s)
            ORDER BY tc.table_name, kcu.ordinal_position;
            """,
            (list(TABLE_NAMES),),
        )
        result["primary_keys"] = [
            {"table": table, "column": column, "name": name}
            for table, column, name in cursor.fetchall()
        ]

        cursor.execute(
            """
            SELECT tab.relname AS table_name, idx.relname AS index_name,
                   am.amname AS access_method
            FROM pg_index pi
            JOIN pg_class idx ON idx.oid = pi.indexrelid
            JOIN pg_class tab ON tab.oid = pi.indrelid
            JOIN pg_namespace ns ON ns.oid = tab.relnamespace
            JOIN pg_am am ON am.oid = idx.relam
            WHERE ns.nspname = 'public'
              AND tab.relname = ANY(%s)
              AND am.amname = 'gist'
            ORDER BY tab.relname, idx.relname;
            """,
            (list(GEOMETRY_TABLES),),
        )
        result["spatial_indexes"] = [
            {"table": table, "name": name, "method": method}
            for table, name, method in cursor.fetchall()
        ]

        cursor.execute(
            """
            SELECT indexname
            FROM pg_indexes
            WHERE schemaname = 'public' AND indexname = ANY(%s)
            ORDER BY indexname;
            """,
            (list(EXPECTED_INDEXES),),
        )
        existing_indexes = {row[0] for row in cursor.fetchall()}
        result["indexes"] = sorted(existing_indexes)
        result["missing_indexes"] = sorted(
            set(EXPECTED_INDEXES) - existing_indexes
        )
    return result


def verification_errors(result: dict[str, object]) -> list[str]:
    """Convert verification results into human-readable invariant failures."""
    errors: list[str] = []
    if result["missing_tables"]:
        errors.append(f"Nedostaju tabele: {result['missing_tables']}")
    for table, count in result["row_counts"].items():
        if count < 5:
            errors.append(f"Tabela {table} ima samo {count} redova.")
    for table, checks in result["geometry_checks"].items():
        if checks["invalid_or_null"] or checks["wrong_srid"]:
            errors.append(f"Neispravna geometrija/SRID u tabeli {table}: {checks}")
    if len(result["foreign_keys"]) < 6:
        errors.append("Nisu pronadjeni svi ocekivani strani kljucevi.")
    primary_key_tables = {item["table"] for item in result["primary_keys"]}
    if primary_key_tables != set(TABLE_NAMES):
        errors.append(
            "Nedostaju primarni kljucevi: "
            f"{sorted(set(TABLE_NAMES) - primary_key_tables)}"
        )
    spatial_index_tables = {item["table"] for item in result["spatial_indexes"]}
    if spatial_index_tables != set(GEOMETRY_TABLES):
        errors.append(
            "Nedostaju GIST prostorni indeksi: "
            f"{sorted(set(GEOMETRY_TABLES) - spatial_index_tables)}"
        )
    if result["missing_indexes"]:
        errors.append(f"Nedostaju indeksi: {result['missing_indexes']}")
    return errors
