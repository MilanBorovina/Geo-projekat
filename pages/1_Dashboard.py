"""Operational dashboard for the flood-monitoring database."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from src.crud import read_all
from src.database import DatabaseError


st.set_page_config(page_title="Dashboard", page_icon=":material/dashboard:", layout="wide")
st.title("Dashboard")
st.caption("Trenutni pregled demonstracionih podataka u PostGIS bazi")


@st.cache_data(ttl=30, show_spinner=False)
def load_dashboard_data() -> dict[str, pd.DataFrame]:
    """Load the tables required by dashboard metrics and charts."""
    return {
        table: read_all(table)
        for table in (
            "rivers",
            "settlements",
            "monitoring_stations",
            "water_measurements",
            "infrastructure_objects",
            "flood_events",
            "flood_zones",
        )
    }


try:
    data = load_dashboard_data()
except (DatabaseError, Exception) as exc:
    st.error("Dashboard ne moze da ucita podatke jer PostGIS baza nije dostupna.")
    st.code("docker compose up -d db\npython scripts/setup_database.py all", language="bash")
    with st.expander("Detalji greske"):
        st.text(str(exc))
    st.stop()

measurements = data["water_measurements"]
last_measurement = pd.to_datetime(measurements["measured_at"], errors="coerce").max()
last_measurement_label = (
    last_measurement.strftime("%d.%m.%Y. %H:%M")
    if pd.notna(last_measurement)
    else "Nema podataka"
)
critical_count = int((measurements["alert_status"] == "critical").sum())

metric_values = (
    ("Reke", len(data["rivers"])),
    ("Naselja", len(data["settlements"])),
    ("Monitoring stanice", len(data["monitoring_stations"])),
    ("Merenja", len(measurements)),
    ("Poplavni dogadjaji", len(data["flood_events"])),
    ("Poplavne zone", len(data["flood_zones"])),
    ("Kriticna merenja", critical_count),
    ("Poslednje merenje", last_measurement_label),
)

for start in (0, 4):
    columns = st.columns(4)
    for column, (label, value) in zip(columns, metric_values[start:start + 4]):
        column.metric(label, value)

st.divider()
left, right = st.columns(2)

with left:
    st.subheader("Merenja po statusu")
    status_counts = (
        measurements["alert_status"]
        .fillna("nepoznato")
        .value_counts()
        .rename_axis("Status")
        .to_frame("Broj merenja")
    )
    st.bar_chart(status_counts, color="#137C8B")

with right:
    st.subheader("Nivo vode kroz vreme")
    timeline = measurements[["measured_at", "water_level_m"]].copy()
    timeline["measured_at"] = pd.to_datetime(timeline["measured_at"], errors="coerce")
    timeline["water_level_m"] = pd.to_numeric(timeline["water_level_m"], errors="coerce")
    timeline = timeline.dropna().sort_values("measured_at").set_index("measured_at")
    st.line_chart(timeline, color="#246BCE", y_label="Nivo vode (m)")

left, right = st.columns(2)
with left:
    st.subheader("Infrastruktura po nivou rizika")
    risk_counts = (
        data["infrastructure_objects"]["risk_level"]
        .fillna("nepoznato")
        .value_counts()
        .rename_axis("Rizik")
        .to_frame("Broj objekata")
    )
    st.bar_chart(risk_counts, color="#D68C32")

with right:
    st.subheader("Poplavni dogadjaji po ozbiljnosti")
    severity_counts = (
        data["flood_events"]["severity"]
        .fillna("nepoznato")
        .value_counts()
        .rename_axis("Ozbiljnost")
        .to_frame("Broj dogadjaja")
    )
    st.bar_chart(severity_counts, color="#B5483A")

st.caption("Svi prikazani podaci su sinteticni i namenjeni demonstraciji aplikacije.")
