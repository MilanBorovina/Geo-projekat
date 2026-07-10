"""Streamlit interface for metric overlay operations and spatial queries."""

from __future__ import annotations

from typing import Any

import geopandas as gpd
import pandas as pd
from shapely.geometry import box
import streamlit as st
from streamlit_folium import st_folium

from src.crud import read_geodataframe
from src.database import DatabaseError
from src.geodata import attributes_dataframe
from src.map_utils import (
    LayerStyle,
    add_geodataframe_layer,
    add_layer_control,
    add_osm_basemap,
    create_base_map,
    fit_map_to_bounds,
)
from src.postgis_import import PostGISImportError, import_geodataframe
from src.spatial_analysis import (
    DEFAULT_METRIC_CRS,
    SPATIAL_PREDICATES,
    AnalysisResult,
    SpatialAnalysisError,
    buffer_layer,
    clip_layer,
    difference_safe_area,
    distance_within_query,
    exportable_geodataframe,
    filter_layer,
    intersection_area_query,
    intersection_layers,
    nearest_query,
    spatial_relation_query,
    symmetric_difference_layers,
    union_flood_zones,
)


st.set_page_config(
    page_title="Prostorne analize",
    page_icon=":material/shape_line:",
    layout="wide",
)
st.title("Prostorne analize")
st.caption("Overlay operacije i prostorni upiti u izabranom metrickom CRS-u")


DATABASE_LAYERS = {
    "Reke": "rivers",
    "Naselja": "settlements",
    "Monitoring stanice": "monitoring_stations",
    "Infrastrukturni objekti": "infrastructure_objects",
    "Poplavne zone": "flood_zones",
}

OPERATIONS = {
    "Clip": "Isecanje prvog sloja poligonskim podrucjem interesa.",
    "Buffer": "Metricka zona oko reka, stanica ili drugih geometrija.",
    "Intersection": "Geometrijski presek poplavnih zona sa objektima/naseljima.",
    "Union": "Spajanje geometrija dva sloja u objedinjenu celinu.",
    "Difference": "Bezbedno podrucje: prvi sloj minus geometrije drugog sloja.",
    "Symmetric difference": "Delovi koji pripadaju samo jednom od dva sloja.",
    "Spatial relation": "Within, contains, intersects, overlaps, touches ili crosses.",
    "Nearest": "Najblizi objekat drugog sloja svakom objektu prvog sloja.",
    "Distance within": "Svi parovi na rastojanju manjem od zadatog broja metara.",
    "Intersection area": "Presek i povrsina zgrada/naselja sa poplavnom zonom.",
}


@st.cache_data(ttl=30, show_spinner=False)
def load_database_layers() -> dict[str, gpd.GeoDataFrame]:
    """Load required application layers from PostGIS."""
    return {
        label: read_geodataframe(table_name)
        for label, table_name in DATABASE_LAYERS.items()
    }


def demo_aoi() -> gpd.GeoDataFrame:
    """Return a clearly labeled demonstration AOI covering central Serbia."""
    return gpd.GeoDataFrame(
        {"name": ["Demonstracioni AOI Srbije"]},
        geometry=[box(18.8, 42.2, 23.2, 46.2)],
        crs="EPSG:4326",
    )


def attribute_columns(frame: gpd.GeoDataFrame) -> list[str]:
    return [column for column in frame.columns if column != frame.geometry.name]


def render_layer_filter(
    label: str,
    frame: gpd.GeoDataFrame,
    key_prefix: str,
) -> gpd.GeoDataFrame:
    """Render an optional equality/contains filter for one selected layer."""
    columns = attribute_columns(frame)
    use_filter = st.checkbox(f"Filtriraj sloj: {label}", key=f"{key_prefix}_enabled")
    if not use_filter or not columns:
        return frame
    controls = st.columns(3)
    column = controls[0].selectbox("Kolona", columns, key=f"{key_prefix}_column")
    operator = controls[1].selectbox(
        "Operator", ("eq", "contains"), key=f"{key_prefix}_operator"
    )
    if operator == "eq":
        values = frame[column].dropna().unique().tolist()[:500]
        value = controls[2].selectbox(
            "Vrednost", values, key=f"{key_prefix}_value"
        ) if values else None
    else:
        value = controls[2].text_input("Sadrzi", key=f"{key_prefix}_value")
    if value in (None, ""):
        return frame
    return filter_layer(frame, {f"{column}__{operator}": value})


try:
    layers = load_database_layers()
except (DatabaseError, Exception) as exc:
    st.error("PostGIS slojevi nisu dostupni. Pokrenite `docker compose up -d db`.")
    with st.expander("Detalji greske"):
        st.text(str(exc))
    st.stop()

layers["Demonstracioni AOI"] = demo_aoi()
for name, frame in st.session_state.get("external_layers", {}).items():
    layers[f"Geofabrik | {name}"] = frame

operation = st.selectbox("Operacija", list(OPERATIONS), key="analysis_operation")
st.info(OPERATIONS[operation])

selection_columns = st.columns(3)
first_name = selection_columns[0].selectbox("Prvi sloj", list(layers))
needs_second = operation != "Buffer"
second_name = selection_columns[1].selectbox(
    "Drugi sloj",
    list(layers),
    index=min(1, len(layers) - 1),
    disabled=not needs_second,
)
metric_crs = selection_columns[2].text_input(
    "CRS za obradu", value=DEFAULT_METRIC_CRS
)

first = render_layer_filter(first_name, layers[first_name], "first_filter")
second = (
    render_layer_filter(second_name, layers[second_name], "second_filter")
    if needs_second
    else None
)

distance_m = None
predicate = None
if operation in ("Buffer", "Distance within"):
    distance_m = st.number_input(
        "Rastojanje (m)", min_value=1.0, value=5_000.0, step=100.0
    )
if operation == "Nearest":
    use_max_distance = st.checkbox("Ogranici maksimalno rastojanje")
    if use_max_distance:
        distance_m = st.number_input(
            "Maksimalno rastojanje (m)", min_value=1.0,
            value=50_000.0, step=1_000.0,
        )
if operation == "Spatial relation":
    predicate = st.selectbox("Relacija", SPATIAL_PREDICATES)

input_metrics = st.columns(3)
input_metrics[0].metric("Prvi sloj", len(first))
input_metrics[1].metric("Drugi sloj", len(second) if second is not None else 0)
input_metrics[2].metric("CRS obrade", metric_crs)


def execute_operation() -> AnalysisResult:
    """Dispatch only to the fixed analysis function selected by the user."""
    if operation == "Clip":
        return clip_layer(first, second, metric_crs=metric_crs)
    if operation == "Buffer":
        return buffer_layer(first, distance_m, metric_crs=metric_crs)
    if operation == "Intersection":
        return intersection_layers(first, second, metric_crs=metric_crs)
    if operation == "Union":
        return union_flood_zones(first, second, metric_crs=metric_crs)
    if operation == "Difference":
        return difference_safe_area(first, second, metric_crs=metric_crs)
    if operation == "Symmetric difference":
        return symmetric_difference_layers(first, second, metric_crs=metric_crs)
    if operation == "Spatial relation":
        return spatial_relation_query(
            first, second, predicate, metric_crs=metric_crs
        )
    if operation == "Nearest":
        return nearest_query(
            first, second, max_distance_m=distance_m, metric_crs=metric_crs
        )
    if operation == "Distance within":
        return distance_within_query(
            first, second, distance_m, metric_crs=metric_crs
        )
    return intersection_area_query(first, second, metric_crs=metric_crs)


if st.button("Pokreni analizu", type="primary", icon=":material/play_arrow:"):
    try:
        analysis_result = execute_operation()
    except Exception as exc:
        st.error(f"Analiza nije uspela: {exc}")
    else:
        st.session_state["spatial_result"] = analysis_result
        st.session_state["spatial_result_operation"] = operation

if st.session_state.get("spatial_result_operation") == operation:
    result: AnalysisResult = st.session_state["spatial_result"]
    st.divider()
    st.subheader("Rezultat")
    result_metrics = st.columns(5)
    result_metrics[0].metric("Objekti", result.result_count)
    result_metrics[1].metric("Povrsina (m2)", f"{result.total_area_m2:,.2f}")
    result_metrics[2].metric("Povrsina (ha)", f"{result.total_area_ha:,.4f}")
    result_metrics[3].metric("Povrsina (km2)", f"{result.total_area_km2:,.6f}")
    result_metrics[4].metric("Prikazni CRS", "EPSG:4326")
    st.write(result.description)

    result_columns = attribute_columns(result.data)
    display_columns = st.multiselect(
        "Kolone za tabelarni prikaz",
        result_columns,
        default=result_columns[: min(10, len(result_columns))],
    )
    table = attributes_dataframe(result.data)
    st.dataframe(
        table[display_columns] if display_columns else table,
        use_container_width=True,
        hide_index=True,
    )

    if not result.data.empty:
        map_object = create_base_map()
        add_osm_basemap(map_object)
        report = add_geodataframe_layer(
            map_object,
            result.data,
            f"Rezultat | {operation}",
            style=LayerStyle(
                color="#B5483A",
                weight=4,
                opacity=0.9,
                fill_opacity=0.45,
                tooltip_fields=tuple(display_columns[:5]),
                cluster_points=True,
            ),
            max_features=10_000,
        )
        fit_map_to_bounds(map_object, report["bounds"])
        add_layer_control(map_object)
        st_folium(
            map_object,
            height=520,
            use_container_width=True,
            key=f"analysis_map_{operation}",
            returned_objects=[],
        )

    download_frame = exportable_geodataframe(result.data)
    download_controls = st.columns(2)
    download_controls[0].download_button(
        "Preuzmi GeoJSON",
        data=download_frame.to_json(drop_id=True),
        file_name=f"{result.operation}_result.geojson",
        mime="application/geo+json",
        icon=":material/download:",
        use_container_width=True,
    )
    download_controls[1].download_button(
        "Preuzmi CSV",
        data=attributes_dataframe(result.data).to_csv(index=False).encode("utf-8-sig"),
        file_name=f"{result.operation}_result.csv",
        mime="text/csv",
        icon=":material/download:",
        use_container_width=True,
    )

    st.subheader("Cuvanje u PostGIS")
    import_columns = st.columns(3)
    target_table = import_columns[0].text_input(
        "Ciljna tabela", value=f"gis_analysis_{result.operation}"
    )
    import_mode = import_columns[1].selectbox(
        "Nacin upisa", ("fail", "append", "replace")
    )
    replace_confirmed = import_columns[2].checkbox(
        "Potvrdjujem replace", disabled=import_mode != "replace"
    )
    if st.button(
        "Sacuvaj rezultat u PostGIS",
        disabled=result.data.empty or (import_mode == "replace" and not replace_confirmed),
    ):
        try:
            saved = import_geodataframe(result.data, target_table, mode=import_mode)
        except (PostGISImportError, Exception) as exc:
            st.error(f"Cuvanje nije uspelo: {exc}")
        else:
            st.success(
                f"Upisano {saved['inserted_rows']} redova u {saved['table']}."
            )
else:
    st.caption("Izaberite slojeve i pokrenite analizu.")
