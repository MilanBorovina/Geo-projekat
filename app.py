"""Main Streamlit entry point for the flood monitoring application."""

import streamlit as st

from src.database import DatabaseError, check_connection


st.set_page_config(
    page_title="Monitoring recnih tokova i poplavnih zona",
    page_icon=":material/water:",
    layout="wide",
)

st.title("Monitoring recnih tokova i poplavnih zona")
st.caption("PostGIS evidencija, monitoring i analiza rizika od poplava")

try:
    connection = check_connection()
except (DatabaseError, Exception) as exc:
    st.error("PostgreSQL/PostGIS baza trenutno nije dostupna.")
    st.code(
        "cd /home/student/Desktop/semestar_6/geo_projekat/flood_monitoring_gis\n"
        "docker compose up -d db\n"
        "source .venv/bin/activate\n"
        "python scripts/setup_database.py all",
        language="bash",
    )
    with st.expander("Detalji greske"):
        st.text(str(exc))
else:
    st.success(
        f"Baza **{connection['database']}** je dostupna kao "
        f"**{connection['user']}**."
    )

st.subheader("Radne celine")
column_1, column_2, column_3 = st.columns(3)
with column_1:
    st.page_link(
        "pages/1_Dashboard.py",
        label="Dashboard",
        icon=":material/dashboard:",
        use_container_width=True,
    )
with column_2:
    st.page_link(
        "pages/2_Database_CRUD.py",
        label="Baza i CRUD",
        icon=":material/database:",
        use_container_width=True,
    )
with column_3:
    st.page_link(
        "pages/3_SQL_Queries.py",
        label="SQL izvestaji",
        icon=":material/query_stats:",
        use_container_width=True,
    )

column_1, column_2, column_3 = st.columns(3)
with column_1:
    st.page_link(
        "pages/4_GIS_Map.py",
        label="GIS mapa",
        icon=":material/map:",
        use_container_width=True,
    )
with column_2:
    st.page_link(
        "pages/5_Spatial_Analysis.py",
        label="Prostorne analize",
        icon=":material/shape_line:",
        use_container_width=True,
    )
with column_3:
    st.page_link(
        "pages/6_ML_Flood_Detection.py",
        label="ML detekcija poplava",
        icon=":material/model_training:",
        use_container_width=True,
    )

st.divider()
st.write(
    "Pocetni seed i ML demo podaci su sinteticki. Dodatni RHMZ dnevni zapisi "
    "i Copernicus EMSR086 zone imaju zvanicno poreklo, dok je Sen1Floods11 "
    "stvarni benchmark uzorak iz Bolivije. Aplikacija nije operativni sistem "
    "za upozoravanje na poplave."
)
