"""Streamlit interface for the fixed registry of safe SQL reports."""

from __future__ import annotations

from datetime import date
from typing import Any

import streamlit as st

from src.crud import read_all
from src.database import DatabaseError
from src.sql_queries import QUERY_REGISTRY, dataframe_to_csv, execute_named_query


st.set_page_config(page_title="SQL izvestaji", page_icon=":material/query_stats:", layout="wide")
st.title("SQL izvestaji")
st.caption("Imenovani JOIN i prostorni upiti sa parametrizovanim filterima")


QUERY_TABLES = {
    "rivers_with_settlements": ("rivers", "settlements"),
    "rivers_with_stations": ("rivers", "monitoring_stations"),
    "stations_with_measurements": ("monitoring_stations", "water_measurements"),
    "stations_with_latest_measurement": ("monitoring_stations", "water_measurements"),
    "infrastructure_with_settlement_and_river": ("infrastructure_objects", "settlements", "rivers"),
    "flood_events_with_river": ("flood_events", "rivers"),
    "flood_zones_with_event_and_river": ("flood_zones", "flood_events", "rivers"),
    "high_risk_settlements": ("settlements", "rivers"),
    "alert_measurements": ("water_measurements", "monitoring_stations", "rivers"),
    "river_water_level_statistics": ("water_measurements", "monitoring_stations", "rivers"),
    "infrastructure_intersecting_flood_zones": ("infrastructure_objects", "flood_zones"),
    "settlements_within_distance_of_river": ("settlements", "rivers"),
    "nearest_station_per_settlement": ("settlements", "monitoring_stations"),
}

TABLE_LABELS = {
    "rivers": "rivers",
    "settlements": "settlements",
    "monitoring_stations": "monitoring_stations",
    "water_measurements": "water_measurements",
    "infrastructure_objects": "infrastructure_objects",
    "flood_events": "flood_events",
    "flood_zones": "flood_zones",
}


@st.cache_data(ttl=20, show_spinner=False)
def choice_data(table_name: str):
    """Load a small whitelisted reference table for filter selectboxes."""
    return read_all(table_name)


def optional_id_select(
    label: str,
    table_name: str,
    label_column: str,
    key: str,
) -> int | None:
    """Render an optional readable record selector and return its ID."""
    frame = choice_data(table_name)
    options = [None] + frame["id"].astype(int).tolist()
    labels: dict[int | None, str] = {None: "Sve"}
    for _, row in frame.iterrows():
        row_id = int(row["id"])
        if table_name == "monitoring_stations":
            labels[row_id] = f"{row['station_code']} - {row['name']}"
        elif table_name == "flood_events":
            labels[row_id] = f"#{row_id} - {row['event_date']} ({row['severity']})"
        elif table_name == "flood_zones":
            labels[row_id] = f"{row['zone_name']} ({row['risk_class']})"
        else:
            labels[row_id] = str(row[label_column])
    return st.selectbox(label, options, format_func=labels.get, key=key)


def render_filters(query_key: str) -> dict[str, Any]:
    """Render only the validated parameters supported by a named query."""
    filters: dict[str, Any] = {}
    if query_key in ("rivers_with_settlements", "rivers_with_stations"):
        filters["river_id"] = optional_id_select(
            "Reka", "rivers", "name", f"{query_key}_river"
        )
    elif query_key == "stations_with_measurements":
        filters["station_id"] = optional_id_select(
            "Monitoring stanica", "monitoring_stations", "station_code",
            f"{query_key}_station",
        )
    elif query_key == "stations_with_latest_measurement":
        filters["station_status"] = st.selectbox(
            "Status stanice", [None, "active", "inactive", "maintenance"],
            format_func=lambda value: "Svi statusi" if value is None else value,
        )
    elif query_key == "infrastructure_with_settlement_and_river":
        object_types = sorted(choice_data("infrastructure_objects")["object_type"].dropna().unique())
        filters["object_type"] = st.selectbox(
            "Tip objekta", [None] + object_types,
            format_func=lambda value: "Svi tipovi" if value is None else value,
        )
    elif query_key == "flood_events_with_river":
        filters["severity"] = st.selectbox(
            "Ozbiljnost", [None, "low", "medium", "high", "extreme"],
            format_func=lambda value: "Sve klase" if value is None else value,
        )
        use_period = st.checkbox("Ogranici period", value=False, key="events_period")
        if use_period:
            left, right = st.columns(2)
            filters["date_from"] = left.date_input("Od", value=date(2024, 1, 1)).isoformat()
            filters["date_to"] = right.date_input("Do", value=date.today()).isoformat()
        else:
            filters.update({"date_from": None, "date_to": None})
    elif query_key == "flood_zones_with_event_and_river":
        filters["risk_class"] = st.selectbox(
            "Klasa rizika", [None, "low", "medium", "high", "extreme"],
            format_func=lambda value: "Sve klase" if value is None else value,
        )
    elif query_key == "high_risk_settlements":
        filters["min_population"] = st.number_input(
            "Minimalan broj stanovnika", min_value=0, value=50000, step=1000
        )
    elif query_key == "alert_measurements":
        filters["min_water_level_m"] = st.number_input(
            "Minimalni nivo vode (m)", min_value=0.0, value=4.0, step=0.1
        )
    elif query_key == "river_water_level_statistics":
        left, right = st.columns(2)
        filters["date_from"] = left.date_input(
            "Pocetak perioda", value=date(2026, 1, 1)
        ).isoformat()
        filters["date_to"] = right.date_input(
            "Kraj perioda", value=date(2026, 12, 31)
        ).isoformat()
    elif query_key == "infrastructure_intersecting_flood_zones":
        filters["zone_id"] = optional_id_select(
            "Poplavna zona", "flood_zones", "zone_name", f"{query_key}_zone"
        )
    elif query_key == "settlements_within_distance_of_river":
        filters["distance_m"] = st.number_input(
            "Maksimalno rastojanje (m)", min_value=0.0, value=50000.0, step=1000.0
        )
        filters["river_id"] = optional_id_select(
            "Reka", "rivers", "name", f"{query_key}_river"
        )
    return filters


query_keys = list(QUERY_REGISTRY)
selected_key = st.selectbox(
    "Izaberite upit",
    query_keys,
    format_func=lambda key: QUERY_REGISTRY[key].name,
)
definition = QUERY_REGISTRY[selected_key]
st.info(definition.description)
st.write("**Koriscene tabele:** " + ", ".join(QUERY_TABLES[selected_key]))

try:
    filters = render_filters(selected_key)
except (DatabaseError, Exception) as exc:
    st.error("Filteri ne mogu da se ucitaju jer PostGIS baza nije dostupna.")
    with st.expander("Detalji greske"):
        st.text(str(exc))
    st.stop()

if st.button("Pokreni upit", type="primary", icon=":material/play_arrow:"):
    try:
        result = execute_named_query(selected_key, **filters)
    except Exception as exc:
        st.error(f"Upit nije izvrsen: {exc}")
    else:
        st.session_state["sql_result"] = result
        st.session_state["sql_result_key"] = selected_key

if st.session_state.get("sql_result_key") == selected_key:
    result = st.session_state["sql_result"]
    st.metric("Pronadjeno redova", len(result))
    st.dataframe(result, use_container_width=True, hide_index=True)
    st.download_button(
        "Preuzmi rezultat kao CSV",
        data=dataframe_to_csv(result),
        file_name=f"{selected_key}.csv",
        mime="text/csv",
        icon=":material/download:",
    )
else:
    st.caption("Pokrenite izabrani upit da biste videli rezultat.")

st.divider()
st.caption(
    "Stranica izvrsava samo unapred definisane SELECT upite iz whitelist registra. "
    "Ne postoji unos proizvoljnog SQL-a."
)
