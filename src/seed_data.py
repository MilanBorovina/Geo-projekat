"""Idempotent, explicitly parameterized synthetic demonstration data."""

from __future__ import annotations

from src.database import cursor_context


RIVERS = (
    ("Dunav", "international", 588.0, 5600.0, "high", "Sinteticki demo zapis za tok Dunava kroz Srbiju.", "LINESTRING(19.05 45.90, 19.85 45.25, 20.45 44.82, 21.35 44.65, 22.60 44.65)"),
    ("Sava", "international", 206.0, 1720.0, "high", "Sinteticki demo zapis za tok Save kroz Srbiju.", "LINESTRING(19.10 44.98, 19.62 44.95, 20.10 44.85, 20.45 44.80)"),
    ("Tisa", "international", 164.0, 790.0, "medium", "Sinteticki demo zapis za tok Tise kroz Srbiju.", "LINESTRING(20.15 46.15, 20.10 45.75, 20.20 45.30, 20.30 45.00)"),
    ("Drina", "international", 220.0, 395.0, "high", "Sinteticki demo zapis za tok Drine uz zapadnu granicu Srbije.", "LINESTRING(19.10 43.55, 19.20 44.00, 19.12 44.42, 19.35 44.88)"),
    ("Velika Morava", "national", 185.0, 255.0, "medium", "Sinteticki demo zapis za tok Velike Morave.", "LINESTRING(21.30 43.70, 21.20 44.05, 21.05 44.35, 21.03 44.72)"),
)

SETTLEMENTS = (
    ("Novi Sad", "Novi Sad", 367121, 80.0, "Dunav", "high", "POINT(19.8335 45.2671)"),
    ("Beograd", "Beograd", 1685000, 117.0, "Sava", "high", "POINT(20.4489 44.7866)"),
    ("Sremska Mitrovica", "Sremska Mitrovica", 72580, 82.0, "Sava", "high", "POINT(19.6100 44.9764)"),
    ("Sabac", "Sabac", 105432, 80.0, "Sava", "high", "POINT(19.6900 44.7550)"),
    ("Smederevo", "Smederevo", 97528, 70.0, "Dunav", "medium", "POINT(20.9273 44.6659)"),
)

STATIONS = (
    ("RS-NS-001", "Novi Sad - Dunav", "Dunav", "2015-04-12", "active", "Sinteticka demonstraciona stanica.", "POINT(19.8500 45.2550)"),
    ("RS-BG-001", "Beograd - Sava", "Sava", "2014-06-20", "active", "Sinteticka demonstraciona stanica.", "POINT(20.4350 44.8050)"),
    ("RS-SM-001", "Sremska Mitrovica - Sava", "Sava", "2016-03-15", "active", "Sinteticka demonstraciona stanica.", "POINT(19.6150 44.9800)"),
    ("RS-TI-001", "Titel - Tisa", "Tisa", "2017-09-08", "maintenance", "Sinteticka demonstraciona stanica.", "POINT(20.3000 45.2050)"),
    ("RS-DR-001", "Ljubovija - Drina", "Drina", "2018-05-22", "active", "Sinteticka demonstraciona stanica.", "POINT(19.3750 44.1900)"),
)

MEASUREMENTS = (
    ("RS-NS-001", "2026-04-15 08:00:00", 4.20, 5750.0, 12.4, "warning", "Sinteticki demo senzor"),
    ("RS-BG-001", "2026-04-15 08:00:00", 5.10, 1810.0, 13.1, "critical", "Sinteticki demo senzor"),
    ("RS-SM-001", "2026-04-15 08:00:00", 4.65, 1765.0, 12.8, "warning", "Sinteticki demo senzor"),
    ("RS-TI-001", "2026-04-15 08:00:00", 3.10, 810.0, 11.9, "normal", "Sinteticki demo senzor"),
    ("RS-DR-001", "2026-04-15 08:00:00", 2.85, 430.0, 10.7, "normal", "Sinteticki demo senzor"),
)

INFRASTRUCTURE = (
    ("Kej Novi Sad", "embankment", "Novi Sad", "Novi Sad", 1965, 50000, "medium", "POINT(19.8520 45.2520)"),
    ("Savski nasip Beograd", "embankment", "Beograd", "Beograd", 1970, 120000, "high", "POINT(20.4050 44.7900)"),
    ("Most Sremska Mitrovica", "bridge", "Sremska Mitrovica", "Sremska Mitrovica", 1993, 20000, "medium", "POINT(19.6120 44.9750)"),
    ("Crpna stanica Sabac", "pump_station", "Sabac", "Sabac", 1984, 15000, "high", "POINT(19.6950 44.7500)"),
    ("Luka Smederevo", "port", "Smederevo", "Smederevo", 1960, 30000, "medium", "POINT(20.9400 44.6750)"),
)

EVENTS = (
    ("Dunav", "2026-04-16", "high", 6.45, 820.0, "Sinteticki scenario povisenog vodostaja kod Novog Sada.", "Demonstracioni scenario"),
    ("Sava", "2026-04-17", "extreme", 7.10, 1450.0, "Sinteticki scenario poplave u slivu Save.", "Demonstracioni scenario"),
    ("Tisa", "2025-05-02", "medium", 4.80, 390.0, "Sinteticki scenario izlivanja Tise.", "Demonstracioni scenario"),
    ("Drina", "2025-03-21", "high", 5.35, 610.0, "Sinteticki scenario bujicnog talasa Drine.", "Demonstracioni scenario"),
    ("Velika Morava", "2024-06-10", "medium", 4.25, 470.0, "Sinteticki scenario izlivanja Velike Morave.", "Demonstracioni scenario"),
)

ZONES = (
    ("Demo zona Novi Sad", "Dunav", "2026-04-16", "high", "Sinteticka klasifikacija", 0.91, 125.0, "2026-04-16 12:00:00", "Nije zvanicna procena.", "POLYGON((19.78 45.23,19.90 45.23,19.90 45.29,19.78 45.29,19.78 45.23))"),
    ("Demo zona Srem", "Sava", "2026-04-17", "extreme", "Sinteticka klasifikacija", 0.94, 210.0, "2026-04-17 13:00:00", "Nije zvanicna procena.", "POLYGON((19.54 44.93,19.68 44.93,19.68 45.01,19.54 45.01,19.54 44.93))"),
    ("Demo zona Titel", "Tisa", "2025-05-02", "medium", "Sinteticka klasifikacija", 0.82, 86.0, "2025-05-02 10:30:00", "Nije zvanicna procena.", "POLYGON((20.24 45.17,20.35 45.17,20.35 45.24,20.24 45.24,20.24 45.17))"),
    ("Demo zona Ljubovija", "Drina", "2025-03-21", "high", "Sinteticka klasifikacija", 0.88, 74.0, "2025-03-21 11:15:00", "Nije zvanicna procena.", "POLYGON((19.32 44.15,19.42 44.15,19.42 44.23,19.32 44.23,19.32 44.15))"),
    ("Demo zona Pomoravlje", "Velika Morava", "2024-06-10", "medium", "Sinteticka klasifikacija", 0.79, 98.0, "2024-06-10 09:45:00", "Nije zvanicna procena.", "POLYGON((21.12 44.00,21.25 44.00,21.25 44.08,21.12 44.08,21.12 44.00))"),
)


def seed_database() -> dict[str, int]:
    """Insert or update all demonstration rows in one atomic transaction."""
    with cursor_context() as cursor:
        for row in RIVERS:
            cursor.execute(
                """
                INSERT INTO rivers
                    (name, river_type, length_km, average_flow_m3s, flood_risk,
                     description, geom)
                VALUES (%s, %s, %s, %s, %s, %s, ST_GeomFromText(%s, 4326))
                ON CONFLICT (name) DO UPDATE SET
                    river_type = EXCLUDED.river_type,
                    length_km = EXCLUDED.length_km,
                    average_flow_m3s = EXCLUDED.average_flow_m3s,
                    flood_risk = EXCLUDED.flood_risk,
                    description = EXCLUDED.description,
                    geom = EXCLUDED.geom;
                """,
                row,
            )

        for row in SETTLEMENTS:
            cursor.execute(
                """
                INSERT INTO settlements
                    (name, municipality, population, elevation_m, river_id,
                     risk_level, geom)
                SELECT %s, %s, %s, %s, r.id, %s, ST_GeomFromText(%s, 4326)
                FROM rivers r WHERE r.name = %s
                ON CONFLICT (name, municipality) DO UPDATE SET
                    population = EXCLUDED.population,
                    elevation_m = EXCLUDED.elevation_m,
                    river_id = EXCLUDED.river_id,
                    risk_level = EXCLUDED.risk_level,
                    geom = EXCLUDED.geom;
                """,
                (row[0], row[1], row[2], row[3], row[5], row[6], row[4]),
            )

        for row in STATIONS:
            cursor.execute(
                """
                INSERT INTO monitoring_stations
                    (station_code, name, river_id, installation_date,
                     station_status, description, geom)
                SELECT %s, %s, r.id, %s, %s, %s, ST_GeomFromText(%s, 4326)
                FROM rivers r WHERE r.name = %s
                ON CONFLICT (station_code) DO UPDATE SET
                    name = EXCLUDED.name,
                    river_id = EXCLUDED.river_id,
                    installation_date = EXCLUDED.installation_date,
                    station_status = EXCLUDED.station_status,
                    description = EXCLUDED.description,
                    geom = EXCLUDED.geom;
                """,
                (row[0], row[1], row[3], row[4], row[5], row[6], row[2]),
            )

        for row in MEASUREMENTS:
            cursor.execute(
                """
                INSERT INTO water_measurements
                    (station_id, measured_at, water_level_m, flow_rate_m3s,
                     temperature_c, alert_status, source)
                SELECT s.id, %s, %s, %s, %s, %s, %s
                FROM monitoring_stations s WHERE s.station_code = %s
                ON CONFLICT (station_id, measured_at) DO UPDATE SET
                    water_level_m = EXCLUDED.water_level_m,
                    flow_rate_m3s = EXCLUDED.flow_rate_m3s,
                    temperature_c = EXCLUDED.temperature_c,
                    alert_status = EXCLUDED.alert_status,
                    source = EXCLUDED.source;
                """,
                (row[1], row[2], row[3], row[4], row[5], row[6], row[0]),
            )

        for row in INFRASTRUCTURE:
            cursor.execute(
                """
                INSERT INTO infrastructure_objects
                    (name, object_type, settlement_id, construction_year,
                     capacity, risk_level, geom)
                SELECT %s, %s, s.id, %s, %s, %s, ST_GeomFromText(%s, 4326)
                FROM settlements s WHERE s.name = %s AND s.municipality = %s
                ON CONFLICT (name, settlement_id) DO UPDATE SET
                    object_type = EXCLUDED.object_type,
                    construction_year = EXCLUDED.construction_year,
                    capacity = EXCLUDED.capacity,
                    risk_level = EXCLUDED.risk_level,
                    geom = EXCLUDED.geom;
                """,
                (row[0], row[1], row[4], row[5], row[6], row[7], row[2], row[3]),
            )

        for row in EVENTS:
            cursor.execute(
                """
                INSERT INTO flood_events
                    (river_id, event_date, severity, maximum_water_level_m,
                     affected_area_ha, description, data_source)
                SELECT r.id, %s, %s, %s, %s, %s, %s
                FROM rivers r WHERE r.name = %s
                ON CONFLICT (river_id, event_date) DO UPDATE SET
                    severity = EXCLUDED.severity,
                    maximum_water_level_m = EXCLUDED.maximum_water_level_m,
                    affected_area_ha = EXCLUDED.affected_area_ha,
                    description = EXCLUDED.description,
                    data_source = EXCLUDED.data_source;
                """,
                (row[1], row[2], row[3], row[4], row[5], row[6], row[0]),
            )

        for row in ZONES:
            cursor.execute(
                """
                INSERT INTO flood_zones
                    (flood_event_id, zone_name, risk_class, source, confidence,
                     area_ha, detected_at, notes, geom)
                SELECT e.id, %s, %s, %s, %s, %s, %s, %s,
                       ST_Multi(ST_GeomFromText(%s, 4326))
                FROM flood_events e
                JOIN rivers r ON r.id = e.river_id
                WHERE r.name = %s AND e.event_date = %s
                ON CONFLICT (zone_name) DO UPDATE SET
                    flood_event_id = EXCLUDED.flood_event_id,
                    risk_class = EXCLUDED.risk_class,
                    source = EXCLUDED.source,
                    confidence = EXCLUDED.confidence,
                    area_ha = EXCLUDED.area_ha,
                    detected_at = EXCLUDED.detected_at,
                    notes = EXCLUDED.notes,
                    geom = EXCLUDED.geom;
                """,
                (row[0], row[3], row[4], row[5], row[6], row[7], row[8], row[9], row[1], row[2]),
            )

        counts: dict[str, int] = {}
        for table_name in (
            "rivers", "settlements", "monitoring_stations",
            "water_measurements", "infrastructure_objects",
            "flood_events", "flood_zones",
        ):
            cursor.execute(f'SELECT COUNT(*) FROM "{table_name}";')
            counts[table_name] = cursor.fetchone()[0]
    return counts
