"""Streamlit CRUD interface for every managed PostGIS table."""

from __future__ import annotations

from datetime import date, datetime, time
import json
from typing import Any, Mapping

import folium
from folium.plugins import Draw
import pandas as pd
from shapely import wkt
import streamlit as st
from streamlit_folium import st_folium

from src.crud import (
    TABLE_SPECS,
    CrudError,
    DependencyError,
    create,
    delete,
    read_all,
    read_by_id,
    update,
)
from src.database import DatabaseError
from src.sql_queries import dataframe_to_csv


st.set_page_config(page_title="Baza i CRUD", page_icon=":material/database:", layout="wide")
st.title("Baza i CRUD")
st.caption("Bezbedno upravljanje atributskim i prostornim podacima")


TABLE_LABELS = {
    "rivers": "Reke",
    "settlements": "Naselja",
    "monitoring_stations": "Monitoring stanice",
    "water_measurements": "Merenja vode",
    "infrastructure_objects": "Infrastrukturni objekti",
    "flood_events": "Poplavni dogadjaji",
    "flood_zones": "Poplavne zone",
}

COLUMN_LABELS = {
    "name": "Naziv",
    "river_type": "Tip reke",
    "length_km": "Duzina (km)",
    "average_flow_m3s": "Prosecan protok (m3/s)",
    "flood_risk": "Rizik od poplave",
    "description": "Opis",
    "municipality": "Opstina",
    "population": "Broj stanovnika",
    "elevation_m": "Nadmorska visina (m)",
    "river_id": "Reka",
    "risk_level": "Nivo rizika",
    "station_code": "Sifra stanice",
    "installation_date": "Datum instalacije",
    "station_status": "Status stanice",
    "station_id": "Monitoring stanica",
    "measured_at": "Vreme merenja",
    "water_level_m": "Nivo vode (m)",
    "flow_rate_m3s": "Protok (m3/s)",
    "temperature_c": "Temperatura (C)",
    "alert_status": "Status upozorenja",
    "source": "Izvor",
    "object_type": "Tip objekta",
    "settlement_id": "Naselje",
    "construction_year": "Godina izgradnje",
    "capacity": "Kapacitet",
    "event_date": "Datum dogadjaja",
    "severity": "Ozbiljnost",
    "maximum_water_level_m": "Maksimalni nivo vode (m)",
    "affected_area_ha": "Pogodjena povrsina (ha)",
    "data_source": "Izvor podataka",
    "flood_event_id": "Poplavni dogadjaj",
    "zone_name": "Naziv zone",
    "risk_class": "Klasa rizika",
    "confidence": "Pouzdanost",
    "area_ha": "Povrsina (ha)",
    "detected_at": "Vreme detekcije",
    "notes": "Napomene",
}

ENUM_VALUES = {
    "flood_risk": ("low", "medium", "high"),
    "risk_level": ("low", "medium", "high"),
    "station_status": ("active", "inactive", "maintenance"),
    "alert_status": ("normal", "warning", "critical"),
    "severity": ("low", "medium", "high", "extreme"),
    "risk_class": ("low", "medium", "high", "extreme"),
}

FK_CONFIG = {
    "river_id": ("rivers", "name"),
    "station_id": ("monitoring_stations", "station_code"),
    "settlement_id": ("settlements", "name"),
    "flood_event_id": ("flood_events", "event_date"),
}

INTEGER_FIELDS = {"population", "construction_year", "capacity"}
NUMBER_FIELDS = {
    "length_km", "average_flow_m3s", "elevation_m", "water_level_m",
    "flow_rate_m3s", "temperature_c", "maximum_water_level_m",
    "affected_area_ha", "confidence", "area_ha",
}
DATE_FIELDS = {"installation_date", "event_date"}
TIMESTAMP_FIELDS = {"measured_at", "detected_at"}
LONG_TEXT_FIELDS = {"description", "notes"}


def is_missing(value: Any) -> bool:
    """Return True for None/NaN values without treating collections as scalar."""
    if value is None:
        return True
    try:
        missing = pd.isna(value)
        return bool(missing) if not hasattr(missing, "__len__") else False
    except (TypeError, ValueError):
        return False


@st.cache_data(ttl=20, show_spinner=False)
def load_table(table_name: str, geometry_format: str = "wkt") -> pd.DataFrame:
    """Load one table for UI display and choice labels."""
    return read_all(table_name, geometry_format=geometry_format)


def clear_data_cache() -> None:
    """Invalidate cached table data after a mutation."""
    load_table.clear()


def fk_options(column: str) -> tuple[list[int | None], dict[int | None, str]]:
    """Return IDs and readable labels for a foreign-key selectbox."""
    reference_table, label_column = FK_CONFIG[column]
    frame = load_table(reference_table, "exclude")
    nullable = column == "flood_event_id"
    options: list[int | None] = [None] if nullable else []
    labels: dict[int | None, str] = {None: "Bez povezanog dogadjaja"}
    for _, row in frame.iterrows():
        row_id = int(row["id"])
        if reference_table == "flood_events":
            label = f"#{row_id} - {row[label_column]} ({row['severity']})"
        elif reference_table == "monitoring_stations":
            label = f"{row[label_column]} - {row['name']}"
        else:
            label = str(row[label_column])
        options.append(row_id)
        labels[row_id] = label
    return options, labels


def row_label(table_name: str, row: Mapping[str, Any]) -> str:
    """Build a compact human-readable row label for edit/delete selectors."""
    identifier = int(row["id"])
    for column in ("name", "zone_name", "station_code", "measured_at", "event_date"):
        if column in row and not is_missing(row[column]):
            return f"#{identifier} - {row[column]}"
    return f"#{identifier}"


def render_attribute_fields(
    table_name: str,
    current: Mapping[str, Any] | None,
    key_prefix: str,
) -> dict[str, Any]:
    """Render form widgets for every writable non-geometry column."""
    values: dict[str, Any] = {}
    spec = TABLE_SPECS[table_name]
    current = current or {}
    for column in spec.writable_columns:
        label = COLUMN_LABELS.get(column, column.replace("_", " ").title())
        existing = current.get(column)
        key = f"{key_prefix}_{column}"
        if column in FK_CONFIG:
            options, labels = fk_options(column)
            default = None if is_missing(existing) else int(existing)
            index = options.index(default) if default in options else 0
            values[column] = st.selectbox(
                label, options, index=index, format_func=labels.get, key=key
            )
        elif column in ENUM_VALUES:
            options = list(ENUM_VALUES[column])
            default = str(existing) if not is_missing(existing) else options[0]
            values[column] = st.selectbox(
                label,
                options,
                index=options.index(default) if default in options else 0,
                key=key,
            )
        elif column in INTEGER_FIELDS:
            default = None if is_missing(existing) else int(existing)
            values[column] = st.number_input(label, value=default, step=1, key=key)
        elif column in NUMBER_FIELDS:
            default = None if is_missing(existing) else float(existing)
            values[column] = st.number_input(label, value=default, key=key)
        elif column in DATE_FIELDS:
            default = date.today() if is_missing(existing) else pd.to_datetime(existing).date()
            values[column] = st.date_input(label, value=default, key=key)
        elif column in TIMESTAMP_FIELDS:
            default = datetime.now().replace(microsecond=0) if is_missing(existing) else pd.to_datetime(existing).to_pydatetime()
            date_column, time_column = st.columns(2)
            selected_date = date_column.date_input(
                f"{label} - datum", value=default.date(), key=f"{key}_date"
            )
            selected_time = time_column.time_input(
                f"{label} - vreme", value=default.time(), key=f"{key}_time"
            )
            values[column] = datetime.combine(selected_date, selected_time)
        elif column in LONG_TEXT_FIELDS:
            values[column] = st.text_area(
                label, value="" if is_missing(existing) else str(existing), key=key
            ) or None
        else:
            values[column] = st.text_input(
                label, value="" if is_missing(existing) else str(existing), key=key
            ) or None
    return values


def parse_point_wkt(geometry_wkt: str | None) -> tuple[float, float]:
    """Return lon/lat defaults from an existing Point WKT."""
    if not geometry_wkt:
        return 20.45, 44.80
    try:
        point = wkt.loads(geometry_wkt)
        return float(point.x), float(point.y)
    except Exception:
        return 20.45, 44.80


def render_map_picker(
    table_name: str,
    key_prefix: str,
    current_wkt: str | None = None,
) -> dict[str, Any] | None:
    """Optionally render a Folium click/Draw map and return captured geometry."""
    geometry_type = TABLE_SPECS[table_name].geometry_type
    if geometry_type is None:
        return None
    enabled = st.checkbox(
        "Koristi interaktivnu mapu za geometriju",
        value=False,
        key=f"{key_prefix}_map_enabled",
    )
    if not enabled:
        return None
    map_object = folium.Map(location=[44.8, 20.45], zoom_start=7, control_scale=True)
    if geometry_type == "Point":
        map_object.add_child(folium.LatLngPopup())
        st.caption("Kliknite lokaciju na mapi; koordinate ce popuniti formu ispod.")
    else:
        Draw(
            export=False,
            draw_options={
                "polyline": geometry_type == "LineString",
                "polygon": geometry_type == "Polygon",
                "rectangle": False,
                "circle": False,
                "marker": False,
                "circlemarker": False,
            },
            edit_options={"edit": True, "remove": True},
        ).add_to(map_object)
        st.caption("Nacrtajte jednu liniju ili poligon, u skladu sa tipom tabele.")
    result = st_folium(
        map_object,
        height=360,
        use_container_width=True,
        key=f"{key_prefix}_folium",
        returned_objects=["last_clicked", "last_active_drawing"],
    )
    if geometry_type == "Point" and result.get("last_clicked"):
        clicked = result["last_clicked"]
        return {"longitude": clicked["lng"], "latitude": clicked["lat"]}
    drawing = result.get("last_active_drawing")
    if drawing and drawing.get("geometry"):
        return {"geometry": drawing["geometry"], "geometry_format": "geojson"}
    return None


def render_geometry_fields(
    table_name: str,
    current: Mapping[str, Any] | None,
    map_geometry: dict[str, Any] | None,
    key_prefix: str,
) -> dict[str, Any]:
    """Render coordinate/WKT/GeoJSON fields and return CRUD geometry kwargs."""
    geometry_type = TABLE_SPECS[table_name].geometry_type
    if geometry_type is None:
        return {}
    current_wkt = None if not current else current.get("geometry_wkt")
    if geometry_type == "Point":
        default_lon, default_lat = parse_point_wkt(current_wkt)
        if map_geometry:
            default_lon = map_geometry.get("longitude", default_lon)
            default_lat = map_geometry.get("latitude", default_lat)
        left, right = st.columns(2)
        longitude = left.number_input(
            "Longitude", min_value=-180.0, max_value=180.0,
            value=float(default_lon), format="%.6f", key=f"{key_prefix}_longitude"
        )
        latitude = right.number_input(
            "Latitude", min_value=-90.0, max_value=90.0,
            value=float(default_lat), format="%.6f", key=f"{key_prefix}_latitude"
        )
        return {"longitude": longitude, "latitude": latitude}

    source_options = ["WKT", "GeoJSON"]
    if map_geometry:
        source_options.insert(0, "Crtez sa mape")
    source = st.selectbox(
        "Izvor geometrije", source_options, key=f"{key_prefix}_geometry_source"
    )
    if source == "Crtez sa mape":
        return map_geometry or {}
    if source == "WKT":
        default = current_wkt or (
            "LINESTRING(20.0 44.8, 20.2 44.9)"
            if geometry_type == "LineString"
            else "POLYGON((20.0 44.8,20.1 44.8,20.1 44.9,20.0 44.9,20.0 44.8))"
        )
        value = st.text_area("WKT geometrija", value=default, key=f"{key_prefix}_wkt")
        return {"geometry": value, "geometry_format": "wkt"}
    uploaded = st.file_uploader(
        "GeoJSON fajl", type=["geojson", "json"], key=f"{key_prefix}_geojson_file"
    )
    default_geojson = ""
    if uploaded is not None:
        default_geojson = uploaded.getvalue().decode("utf-8")
    raw_value = st.text_area(
        "GeoJSON geometrija",
        value=default_geojson,
        placeholder='{"type":"Polygon","coordinates":[...]}',
        key=f"{key_prefix}_geojson",
    )
    try:
        geometry = json.loads(raw_value) if raw_value else None
    except json.JSONDecodeError:
        st.warning("GeoJSON trenutno nije validan JSON.")
        geometry = raw_value
    return {"geometry": geometry, "geometry_format": "geojson"}


try:
    selected_table = st.selectbox(
        "Tabela",
        list(TABLE_SPECS),
        format_func=TABLE_LABELS.get,
        key="crud_table",
    )
    initial_frame = load_table(selected_table)
except (DatabaseError, Exception) as exc:
    st.error("PostGIS baza nije dostupna. Pokrenite `docker compose up -d db`.")
    with st.expander("Detalji greske"):
        st.text(str(exc))
    st.stop()

view_tab, add_tab, edit_tab, delete_tab = st.tabs(
    ["Prikaz", "Dodavanje", "Izmena", "Brisanje"]
)

with view_tab:
    controls = st.columns([2, 2, 2, 1, 1])
    search = controls[0].text_input("Pretraga", placeholder="Pretrazi prikazane vrednosti")
    filter_columns = [column for column in initial_frame.columns if column != "geometry_wkt"]
    filter_column = controls[1].selectbox("Kolona filtera", [None] + filter_columns,
                                          format_func=lambda value: "Bez filtera" if value is None else COLUMN_LABELS.get(value, value))
    filter_value = None
    if filter_column:
        unique_values = [value for value in initial_frame[filter_column].dropna().unique().tolist()]
        filter_value = controls[2].selectbox("Vrednost", [None] + unique_values,
                                             format_func=lambda value: "Sve" if value is None else str(value))
    else:
        controls[2].write("")
    sort_by = controls[3].selectbox("Sortiranje", filter_columns,
                                    format_func=lambda value: COLUMN_LABELS.get(value, value))
    ascending = controls[4].selectbox("Smer", [True, False],
                                      format_func=lambda value: "Rastuce" if value else "Opadajuce")

    filtered = initial_frame.copy()
    if filter_column and filter_value is not None:
        filtered = filtered[filtered[filter_column] == filter_value]
    if search:
        mask = filtered.astype(str).apply(
            lambda column: column.str.contains(search, case=False, na=False)
        ).any(axis=1)
        filtered = filtered[mask]
    filtered = filtered.sort_values(sort_by, ascending=ascending, na_position="last")

    page_controls = st.columns([1, 1, 4])
    page_size = page_controls[0].selectbox("Redova", [5, 10, 25, 50], index=1)
    page_count = max(1, (len(filtered) + page_size - 1) // page_size)
    page = page_controls[1].number_input("Strana", min_value=1, max_value=page_count, value=1)
    start = (int(page) - 1) * page_size
    page_frame = filtered.iloc[start:start + page_size]
    page_controls[2].caption(f"Pronadjeno {len(filtered)} redova | strana {int(page)} od {page_count}")
    st.dataframe(page_frame, use_container_width=True, hide_index=True)
    st.download_button(
        "Preuzmi CSV",
        data=dataframe_to_csv(filtered),
        file_name=f"{selected_table}.csv",
        mime="text/csv",
        icon=":material/download:",
    )

with add_tab:
    st.subheader(f"Dodavanje: {TABLE_LABELS[selected_table]}")
    map_geometry = render_map_picker(selected_table, f"add_{selected_table}")
    with st.form(f"add_form_{selected_table}", clear_on_submit=False):
        data = render_attribute_fields(selected_table, None, f"add_{selected_table}")
        geometry_kwargs = render_geometry_fields(
            selected_table, None, map_geometry, f"add_{selected_table}"
        )
        submitted = st.form_submit_button("Dodaj zapis", type="primary")
    if submitted:
        try:
            row_id = create(selected_table, data, **geometry_kwargs)
        except Exception as exc:
            st.error(f"Zapis nije dodat: {exc}")
        else:
            clear_data_cache()
            st.success(f"Zapis #{row_id} je dodat.")
            st.rerun()

with edit_tab:
    st.subheader(f"Izmena: {TABLE_LABELS[selected_table]}")
    edit_records = initial_frame.to_dict("records")
    if not edit_records:
        st.info("Tabela nema redova za izmenu.")
    else:
        selected_edit = st.selectbox(
            "Izaberite zapis",
            edit_records,
            format_func=lambda row: row_label(selected_table, row),
            key=f"edit_row_{selected_table}",
        )
        edit_id = int(selected_edit["id"])
        current = read_by_id(selected_table, edit_id) or selected_edit
        map_geometry = render_map_picker(
            selected_table,
            f"edit_{selected_table}_{edit_id}",
            current.get("geometry_wkt"),
        )
        with st.form(f"edit_form_{selected_table}_{edit_id}"):
            data = render_attribute_fields(
                selected_table, current, f"edit_{selected_table}_{edit_id}"
            )
            geometry_kwargs = render_geometry_fields(
                selected_table,
                current,
                map_geometry,
                f"edit_{selected_table}_{edit_id}",
            )
            submitted = st.form_submit_button("Sacuvaj izmene", type="primary")
        if submitted:
            try:
                changed = update(selected_table, edit_id, data, **geometry_kwargs)
            except Exception as exc:
                st.error(f"Izmena nije sacuvana: {exc}")
            else:
                clear_data_cache()
                st.success("Izmene su sacuvane." if changed else "Zapis vise ne postoji.")
                st.rerun()

with delete_tab:
    st.subheader(f"Brisanje: {TABLE_LABELS[selected_table]}")
    delete_records = initial_frame.to_dict("records")
    if not delete_records:
        st.info("Tabela nema redova za brisanje.")
    else:
        selected_delete = st.selectbox(
            "Izaberite zapis",
            delete_records,
            format_func=lambda row: row_label(selected_table, row),
            key=f"delete_row_{selected_table}",
        )
        delete_id = int(selected_delete["id"])
        st.dataframe(pd.DataFrame([selected_delete]), use_container_width=True, hide_index=True)
        confirmed = st.checkbox(
            "Potvrdjujem da zelim trajno da obrisem ovaj zapis.",
            key=f"confirm_delete_{selected_table}_{delete_id}",
        )
        if st.button(
            "Obrisi zapis",
            disabled=not confirmed,
            type="primary",
            icon=":material/delete:",
        ):
            try:
                removed = delete(selected_table, delete_id)
            except DependencyError as exc:
                st.error(str(exc))
                st.info("Prvo uklonite ili prevezite navedene zavisne redove.")
            except (CrudError, Exception) as exc:
                st.error(f"Brisanje nije uspelo: {exc}")
            else:
                clear_data_cache()
                st.success("Zapis je obrisan." if removed else "Zapis vise ne postoji.")
                st.rerun()
