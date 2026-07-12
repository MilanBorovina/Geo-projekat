"""Interactive GIS map, external source preparation, joins and PostGIS import."""

from __future__ import annotations

from pathlib import Path
import re
from typing import Any

import geopandas as gpd
import pandas as pd
import streamlit as st
from streamlit_folium import st_folium

from src.crud import read_geodataframe
from src.database import DatabaseError
from src.geodata import (
    DEFAULT_VECTOR_DIRECTORY,
    GeodataError,
    VectorSource,
    attributes_dataframe,
    discover_vector_sources,
    expected_file_help,
    inspect_vector_source,
    join_places_with_settlements,
    join_rivers_by_name,
    load_vector_source,
    spatial_join_buildings_flood_zones,
    spatial_join_nearest_settlement,
)
from src.map_utils import (
    LayerStyle,
    add_geodataframe_layer,
    add_layer_control,
    add_osm_basemap,
    create_base_map,
    fit_map_to_bounds,
)
from src.postgis_import import PostGISImportError, import_geodataframe
from src.raster_processing import (
    COLORMAPS,
    DEFAULT_RASTER_DIRECTORY,
    RasterProcessingError,
    add_raster_overlay,
    band_statistics,
    clip_raster_to_bounds,
    create_raster_preview,
    discover_rasters,
    raster_metadata,
    reproject_raster,
)


st.set_page_config(page_title="GIS mapa", page_icon=":material/map:", layout="wide")
st.title("GIS mapa")
st.caption("PostGIS slojevi, kontrolisani vektorski izvori i prostorna povezivanja")


DATABASE_LAYER_CONFIG = {
    "Reke": ("rivers", "#246BCE"),
    "Naselja": ("settlements", "#159D82"),
    "Monitoring stanice": ("monitoring_stations", "#7B5CB8"),
    "Infrastrukturni objekti": ("infrastructure_objects", "#D68C32"),
    "Poplavne zone": ("flood_zones", "#B5483A"),
}


@st.cache_data(ttl=30, show_spinner=False)
def load_database_layers() -> dict[str, gpd.GeoDataFrame]:
    """Load the five required PostGIS map layers as GeoDataFrames."""
    return {
        label: read_geodataframe(table_name)
        for label, (table_name, _) in DATABASE_LAYER_CONFIG.items()
    }


@st.cache_data(ttl=30, show_spinner=False)
def source_metadata(source: VectorSource) -> dict[str, Any]:
    """Cache lightweight Fiona metadata for an external source."""
    return inspect_vector_source(source)


def safe_key(value: str) -> str:
    """Create a stable Streamlit widget-key fragment."""
    return re.sub(r"[^a-zA-Z0-9_]+", "_", value)[:80]


def frame_columns(frame: gpd.GeoDataFrame) -> list[str]:
    """Return attribute columns suitable for style/tooltip widgets."""
    return [column for column in frame.columns if column != frame.geometry.name]


def render_style_controls(
    layer_name: str,
    frame: gpd.GeoDataFrame,
    default_color: str,
) -> LayerStyle:
    """Render all supported symbology controls for one selected layer."""
    key = safe_key(layer_name)
    columns = frame_columns(frame)
    geometry_types = frame.geometry.dropna().geom_type.astype(str)
    is_point = geometry_types.str.contains("Point").any()
    with st.expander(f"Simbologija: {layer_name}", expanded=False):
        control_columns = st.columns(4)
        color = control_columns[0].color_picker(
            "Osnovna boja", default_color, key=f"style_color_{key}"
        )
        weight = control_columns[1].slider(
            "Debljina linije", 1.0, 10.0, 3.0, 0.5, key=f"style_weight_{key}"
        )
        opacity = control_columns[2].slider(
            "Providnost linije", 0.1, 1.0, 0.8, 0.05, key=f"style_opacity_{key}"
        )
        fill_opacity = control_columns[3].slider(
            "Providnost ispune", 0.0, 1.0, 0.35, 0.05,
            key=f"style_fill_{key}",
        )
        color_column = st.selectbox(
            "Boja prema koloni",
            [None] + columns,
            format_func=lambda value: "Jedna boja" if value is None else value,
            key=f"style_column_{key}",
        )
        preferred_tooltips = [
            column for column in
            ("id", "zone_name", "risk_class", "confidence", "area_ha", "source", "detected_at")
            if column in columns
        ] if layer_name == "ML flood zones" else columns[: min(4, len(columns))]
        tooltip_fields = st.multiselect(
            "Tooltip atributi",
            columns,
            default=preferred_tooltips,
            key=f"style_tooltips_{key}",
        )
        numeric_bins = st.slider(
            "Broj numerickih intervala", 2, 9, 5, key=f"style_bins_{key}"
        )
        marker_radius = st.slider(
            "Velicina markera", 2.0, 15.0, 6.0, 0.5,
            key=f"style_radius_{key}", disabled=not is_point,
        )
        cluster = st.checkbox(
            "Klasteruj tacke", value=is_point and len(frame) > 100,
            key=f"style_cluster_{key}", disabled=not is_point,
        )
    return LayerStyle(
        color=color,
        weight=weight,
        opacity=opacity,
        fill_opacity=fill_opacity,
        marker_radius=marker_radius,
        color_column=color_column,
        tooltip_fields=tuple(tooltip_fields),
        numeric_bins=numeric_bins,
        cluster_points=cluster,
    )


try:
    database_layers = load_database_layers()
except (DatabaseError, Exception) as exc:
    database_layers = {}
    st.error("PostGIS slojevi nisu dostupni. Pokrenite `docker compose up -d db`.")
    with st.expander("Detalji greske"):
        st.text(str(exc))

if "external_layers" not in st.session_state:
    st.session_state["external_layers"] = {}
if "external_reports" not in st.session_state:
    st.session_state["external_reports"] = {}

map_tab, sources_tab, raster_tab, joins_tab = st.tabs(
    ["Interaktivna mapa", "Vektorski izvori", "Rasteri", "Spajanja i PostGIS import"]
)

with map_tab:
    available_layers: dict[str, tuple[gpd.GeoDataFrame, str]] = {
        label: (frame, DATABASE_LAYER_CONFIG[label][1])
        for label, frame in database_layers.items()
    }
    for label, frame in st.session_state["external_layers"].items():
        available_layers[f"Geofabrik | {label}"] = (frame, "#65717E")

    flood_frame = database_layers.get("Poplavne zone")
    if flood_frame is not None and not flood_frame.empty:
        ml_mask = (
            flood_frame.get("notes", pd.Series("", index=flood_frame.index)).fillna("").str.contains("ML", case=False)
            | flood_frame.get("zone_name", pd.Series("", index=flood_frame.index)).fillna("").str.startswith("ml_")
        )
        ml_frame = flood_frame.loc[ml_mask].copy()
        if not ml_frame.empty:
            with st.expander("Filteri ML poplavnih zona", expanded=False):
                filter_cols = st.columns(4)
                dates = pd.to_datetime(ml_frame["detected_at"], errors="coerce", utc=True)
                valid_dates = dates.dropna()
                start_default = valid_dates.min().date() if not valid_dates.empty else pd.Timestamp.now().date()
                end_default = valid_dates.max().date() if not valid_dates.empty else pd.Timestamp.now().date()
                date_range = filter_cols[0].date_input("Datum detekcije", (start_default, end_default), key="ml_map_dates")
                risks = filter_cols[1].multiselect("risk_class", sorted(ml_frame["risk_class"].dropna().unique()), default=sorted(ml_frame["risk_class"].dropna().unique()), key="ml_map_risks")
                min_area = filter_cols[2].number_input("Minimalna povrsina (ha)", 0.0, value=0.0, key="ml_map_area")
                min_confidence = filter_cols[3].slider("Minimalni confidence", 0.0, 1.0, 0.0, 0.01, key="ml_map_confidence")
                if isinstance(date_range, (tuple, list)) and len(date_range) == 2:
                    ml_frame = ml_frame[(dates.dt.date >= date_range[0]) & (dates.dt.date <= date_range[1])]
                ml_frame = ml_frame[ml_frame["risk_class"].isin(risks)]
                ml_frame = ml_frame[pd.to_numeric(ml_frame["area_ha"], errors="coerce").fillna(0) >= min_area]
                ml_frame = ml_frame[pd.to_numeric(ml_frame["confidence"], errors="coerce").fillna(0) >= min_confidence]
            available_layers["ML flood zones"] = (ml_frame, "#D22F27")
    current_ml = st.session_state.get("ml_current_geojson")
    if current_ml is not None and not current_ml.empty:
        available_layers["Trenutni ML GeoJSON"] = (current_ml, "#FF8C00")

    selected_layers = st.multiselect(
        "Slojevi na mapi",
        list(available_layers),
        default=list(database_layers),
        key="map_selected_layers",
    )
    active_preview = st.session_state.get("raster_preview")
    ml_prediction = st.session_state.get("ml_prediction")
    ml_previews = {}
    if ml_prediction is not None:
        try:
            ml_previews["ML classified raster"] = create_raster_preview(
                ml_prediction.classified_raster_path, bands=(1,), mode="single",
                colormap="classified", max_size=1024,
            )
            if ml_prediction.probability_raster_path:
                ml_previews["ML probability raster"] = create_raster_preview(
                    ml_prediction.probability_raster_path, bands=(1,), mode="single",
                    colormap="blues", max_size=1024,
                )
        except RasterProcessingError as exc:
            st.warning(f"ML raster overlay nije dostupan: {exc}")
    raster_enabled = False
    raster_opacity = 0.7
    raster_as_basemap = False
    if active_preview is not None:
        raster_controls = st.columns(3)
        raster_enabled = raster_controls[0].checkbox(
            "Prikazi raster", value=True, key="map_raster_enabled"
        )
        raster_opacity = raster_controls[1].slider(
            "Providnost rastera", 0.0, 1.0, 0.7, 0.05,
            key="map_raster_opacity",
        )
        raster_role = raster_controls[2].selectbox(
            "Uloga rastera", ("Overlay", "Podloga"), key="map_raster_role"
        )
        raster_as_basemap = raster_role == "Podloga"
    enabled_ml_rasters = []
    ml_raster_opacity = 0.65
    if ml_previews:
        ml_controls = st.columns(2)
        enabled_ml_rasters = ml_controls[0].multiselect(
            "ML raster slojevi", list(ml_previews), default=list(ml_previews),
            key="map_ml_rasters",
        )
        ml_raster_opacity = ml_controls[1].slider(
            "Providnost ML rastera", 0.0, 1.0, 0.65, 0.05,
            key="map_ml_raster_opacity",
        )
    map_limits = st.columns([1, 1, 2])
    max_map_features = map_limits[0].selectbox(
        "Maksimum po sloju", [500, 1_000, 5_000, 10_000], index=1
    )
    zoom_options = [None] + selected_layers
    if active_preview is not None and raster_enabled:
        zoom_options.append("Raster preview")
    auto_zoom_layer = map_limits[1].selectbox(
        "Automatski zum", zoom_options,
        format_func=lambda value: "Iskljucen" if value is None else value,
    )
    map_limits[2].caption(
        "Veliki slojevi se skracuju pre slanja pregledacu. Za precizniji prikaz "
        "koristite AOI filter u tabu Vektorski izvori."
    )

    styles: dict[str, LayerStyle] = {}
    for layer_name in selected_layers:
        frame, default_color = available_layers[layer_name]
        styles[layer_name] = render_style_controls(layer_name, frame, default_color)

    map_object = create_base_map()
    add_osm_basemap(map_object)
    zoom_bounds = None
    if active_preview is not None and raster_enabled:
        add_raster_overlay(
            map_object,
            active_preview,
            layer_name=st.session_state.get("raster_preview_name", "Raster preview"),
            opacity=raster_opacity,
            as_basemap=raster_as_basemap,
        )
        if auto_zoom_layer == "Raster preview":
            south_west, north_east = active_preview.bounds
            zoom_bounds = [south_west[1], south_west[0], north_east[1], north_east[0]]
    for layer_name in enabled_ml_rasters:
        add_raster_overlay(
            map_object, ml_previews[layer_name], layer_name=layer_name,
            opacity=ml_raster_opacity, as_basemap=False,
        )
    render_reports = []
    for layer_name in selected_layers:
        frame, _ = available_layers[layer_name]
        report = add_geodataframe_layer(
            map_object,
            frame,
            layer_name,
            style=styles[layer_name],
            max_features=max_map_features,
        )
        render_reports.append(report)
        if layer_name == auto_zoom_layer:
            zoom_bounds = report["bounds"]
    fit_map_to_bounds(map_object, zoom_bounds)
    add_layer_control(map_object)
    st_folium(
        map_object,
        height=650,
        use_container_width=True,
        key="main_gis_map",
        returned_objects=[],
    )
    truncated = [report["layer"] for report in render_reports if report["truncated"]]
    if truncated:
        st.warning("Ogranicen je broj objekata za slojeve: " + ", ".join(truncated))

with sources_tab:
    st.subheader("Fajlovi u data/raw/geofabrik")
    sources = discover_vector_sources(DEFAULT_VECTOR_DIRECTORY)
    if not sources:
        st.warning("Nijedan podrzani vektorski fajl nije pronadjen.")
        st.code(expected_file_help(), language="text")
        st.info(
            "Geofabrik preuzimanje pokrenite rucno tek nakon izbora odgovarajuceg "
            "regionalnog izvoda; aplikacija ne preuzima velike fajlove automatski."
        )
    else:
        selected_source = st.selectbox(
            "Izvor",
            sources,
            format_func=lambda source: source.label,
            key="vector_source",
        )
        try:
            metadata = source_metadata(selected_source)
        except GeodataError as exc:
            st.error(str(exc))
        else:
            metric_columns = st.columns(4)
            metric_columns[0].metric("Objekti u izvoru", metadata["feature_count"])
            metric_columns[1].metric("Velicina", f"{metadata['size_mb']} MB")
            metric_columns[2].metric("Geometrija", metadata["geometry_type"] or "Nepoznato")
            metric_columns[3].metric("CRS", "Definisan" if metadata["crs"] else "Nedostaje")
            st.write("**Kolone:** " + ", ".join(metadata["columns"]))

            selected_columns = st.multiselect(
                "Potrebne atributske kolone",
                metadata["columns"],
                default=metadata["columns"][: min(8, len(metadata["columns"]))],
            )
            settings = st.columns(3)
            max_features = settings[0].number_input(
                "Maksimalan broj objekata", min_value=1, max_value=100_000,
                value=min(10_000, max(1, metadata["feature_count"])), step=500,
            )
            simplify_m = settings[1].number_input(
                "Generalizacija (m)", min_value=0.0, value=0.0, step=5.0
            )
            assumed_crs = settings[2].text_input(
                "Pretpostavljeni CRS ako nedostaje", value="EPSG:4326"
            )
            use_aoi = st.checkbox("Ogranici na pravougaono podrucje interesa (EPSG:4326)")
            aoi_bounds = None
            if use_aoi:
                aoi_columns = st.columns(4)
                min_lon = aoi_columns[0].number_input("Min longitude", value=18.8)
                min_lat = aoi_columns[1].number_input("Min latitude", value=42.2)
                max_lon = aoi_columns[2].number_input("Max longitude", value=23.2)
                max_lat = aoi_columns[3].number_input("Max latitude", value=46.2)
                aoi_bounds = (min_lon, min_lat, max_lon, max_lat)
            large_file = metadata["size_mb"] > 500
            allow_large = st.checkbox(
                "Potvrdjujem ucitavanje fajla veceg od 500 MB",
                value=False,
                disabled=not large_file,
            )
            repair = st.checkbox("Popravi neispravne geometrije", value=True)

            if st.button("Ucitaj i pripremi sloj", type="primary"):
                try:
                    prepared, report = load_vector_source(
                        selected_source,
                        selected_columns=selected_columns,
                        aoi_bounds=aoi_bounds,
                        repair_invalid=repair,
                        assumed_crs=assumed_crs or None,
                        max_features=int(max_features),
                        allow_large_file=allow_large,
                        simplify_tolerance_m=simplify_m or None,
                    )
                except Exception as exc:
                    st.error(f"Sloj nije ucitan: {exc}")
                else:
                    st.session_state["external_layers"][selected_source.label] = prepared
                    st.session_state["external_reports"][selected_source.label] = report
                    st.success(f"Sloj je pripremljen: {len(prepared)} objekata u EPSG:4326.")

    if st.session_state["external_layers"]:
        st.divider()
        preview_name = st.selectbox(
            "Pregled ucitanog sloja",
            list(st.session_state["external_layers"]),
            key="source_preview",
        )
        preview = st.session_state["external_layers"][preview_name]
        report = st.session_state["external_reports"].get(preview_name, {})
        st.json(report)
        st.dataframe(attributes_dataframe(preview).head(100), use_container_width=True)
        if st.button("Ukloni sloj iz sesije", key="remove_external"):
            del st.session_state["external_layers"][preview_name]
            st.session_state["external_reports"].pop(preview_name, None)
            st.rerun()

with raster_tab:
    st.subheader("Lokalni GeoTIFF rasteri")
    upload = st.file_uploader(
        "Upload manjeg GeoTIFF fajla (najvise 100 MB)",
        type=["tif", "tiff"],
        key="raster_upload",
    )
    if upload is not None:
        if upload.size > 100 * 1024 * 1024:
            st.error("Upload je veci od dozvoljenih 100 MB.")
        elif st.button("Sacuvaj uploadovani raster", type="primary"):
            upload_directory = DEFAULT_RASTER_DIRECTORY / "uploads"
            upload_directory.mkdir(parents=True, exist_ok=True)
            safe_name = Path(upload.name).name
            if Path(safe_name).suffix.lower() not in (".tif", ".tiff"):
                st.error("Dozvoljeni su samo .tif i .tiff fajlovi.")
            else:
                destination = upload_directory / safe_name
                destination.write_bytes(upload.getvalue())
                st.success(f"Raster je sacuvan: {destination}")
                st.rerun()

    raster_paths = discover_rasters(DEFAULT_RASTER_DIRECTORY)
    if not raster_paths:
        st.warning("Nijedan lokalni GeoTIFF nije pronadjen.")
        st.code(
            "data/raw/raster/copernicus_dem.tif\n"
            "data/raw/raster/sentinel2_multiband.tif\n"
            "data/raw/raster/classified_flood.tif",
            language="text",
        )
    else:
        raster_path = st.selectbox(
            "Raster",
            raster_paths,
            format_func=lambda path: str(path.relative_to(DEFAULT_RASTER_DIRECTORY)),
            key="selected_raster",
        )
        try:
            metadata = raster_metadata(raster_path)
        except RasterProcessingError as exc:
            st.error(str(exc))
        else:
            metadata_columns = st.columns(4)
            metadata_columns[0].metric(
                "Dimenzije", f"{metadata['width']} x {metadata['height']}"
            )
            metadata_columns[1].metric("Kanali", metadata["band_count"])
            metadata_columns[2].metric(
                "Rezolucija", f"{metadata['resolution'][0]:.4g} x {metadata['resolution'][1]:.4g}"
            )
            metadata_columns[3].metric("Velicina", f"{metadata['size_mb']} MB")
            details = st.columns(2)
            details[0].write(f"**CRS:** `{metadata['crs'] or 'Nedostaje'}`")
            details[0].write(f"**NoData:** `{metadata['nodata']}`")
            details[1].write(f"**Granice:** `{metadata['bounds']}`")
            details[1].write(f"**Tipovi:** `{metadata['dtypes']}`")
            if not metadata["georeferenced"]:
                st.error(
                    "Raster nije georeferenciran: nedostaje CRS ili validan affine "
                    "transform. Prikaz, reprojekcija i isecanje nisu dostupni."
                )
            else:
                st.success("Raster je georeferenciran.")

            if st.button("Izracunaj statistike po kanalima"):
                try:
                    statistics = band_statistics(raster_path)
                except RasterProcessingError as exc:
                    st.error(str(exc))
                else:
                    st.dataframe(pd.DataFrame(statistics), use_container_width=True)

            st.subheader("Smanjeni prikaz za mapu")
            mode_options = ["single"] + (["rgb"] if metadata["band_count"] >= 3 else [])
            preview_mode = st.radio(
                "Nacin prikaza", mode_options, horizontal=True,
                format_func=lambda value: "Jedan kanal" if value == "single" else "RGB",
            )
            band_options = list(range(1, metadata["band_count"] + 1))
            if preview_mode == "single":
                selected_band = st.selectbox("Kanal", band_options)
                selected_bands = (selected_band,)
                selected_colormap = st.selectbox("Colormap", list(COLORMAPS))
            else:
                rgb_columns = st.columns(3)
                red = rgb_columns[0].selectbox(
                    "Crveni kanal", band_options, index=min(2, len(band_options) - 1)
                )
                green = rgb_columns[1].selectbox(
                    "Zeleni kanal", band_options, index=min(1, len(band_options) - 1)
                )
                blue = rgb_columns[2].selectbox("Plavi kanal", band_options, index=0)
                selected_bands = (red, green, blue)
                selected_colormap = "gray"
            max_preview_size = st.selectbox(
                "Maksimalna dimenzija preview-a", [512, 768, 1024, 1536], index=2
            )
            if st.button(
                "Napravi raster preview", disabled=not metadata["georeferenced"],
                type="primary",
            ):
                try:
                    preview = create_raster_preview(
                        raster_path,
                        bands=selected_bands,
                        mode=preview_mode,
                        colormap=selected_colormap,
                        max_size=max_preview_size,
                    )
                except RasterProcessingError as exc:
                    st.error(str(exc))
                else:
                    st.session_state["raster_preview"] = preview
                    st.session_state["raster_preview_name"] = raster_path.name
                    st.rerun()

            if st.session_state.get("raster_preview") is not None:
                preview = st.session_state["raster_preview"]
                st.image(
                    str(preview.png_path),
                    caption=f"EPSG:4326 preview {preview.width} x {preview.height}",
                    use_container_width=True,
                )
                st.caption("Preview je dostupan u tabu Interaktivna mapa.")

            with st.expander("Reprojekcija i isecanje", expanded=False):
                target_crs = st.text_input("Ciljni CRS", value="EPSG:4326")
                pixel_count = metadata["width"] * metadata["height"]
                large_operation = pixel_count > 50_000_000
                confirmed = st.checkbox(
                    "Potvrdjujem obradu rastera veceg od 50 miliona piksela",
                    disabled=not large_operation,
                )
                if st.button(
                    "Reprojektuj GeoTIFF",
                    disabled=not metadata["georeferenced"] or (large_operation and not confirmed),
                ):
                    output = Path("outputs/rasters") / f"{raster_path.stem}_reprojected.tif"
                    try:
                        result_path = reproject_raster(
                            raster_path, output, target_crs=target_crs
                        )
                    except RasterProcessingError as exc:
                        st.error(str(exc))
                    else:
                        st.success(f"Reprojektovani raster: {result_path}")

                st.write("**Isecanje pravougaonikom u EPSG:4326**")
                clip_columns = st.columns(4)
                clip_min_lon = clip_columns[0].number_input("Clip min lon", value=18.8)
                clip_min_lat = clip_columns[1].number_input("Clip min lat", value=42.2)
                clip_max_lon = clip_columns[2].number_input("Clip max lon", value=23.2)
                clip_max_lat = clip_columns[3].number_input("Clip max lat", value=46.2)
                if st.button("Iseci GeoTIFF", disabled=not metadata["georeferenced"]):
                    output = Path("outputs/rasters") / f"{raster_path.stem}_clipped.tif"
                    try:
                        result_path = clip_raster_to_bounds(
                            raster_path,
                            output,
                            (clip_min_lon, clip_min_lat, clip_max_lon, clip_max_lat),
                        )
                    except RasterProcessingError as exc:
                        st.error(str(exc))
                    else:
                        st.success(f"Iseceni raster: {result_path}")

with joins_tab:
    loaded_layers = st.session_state["external_layers"]
    if not loaded_layers:
        st.info("Prvo ucitajte sloj u tabu Vektorski izvori.")
    else:
        source_name = st.selectbox("Ulazni sloj", list(loaded_layers), key="join_source")
        source_frame = loaded_layers[source_name]
        operation = st.selectbox(
            "Operacija",
            (
                "Naselja po normalizovanom nazivu",
                "Reke po normalizovanom nazivu",
                "Najblize naselje",
                "Zgrade u poplavnim zonama",
            ),
        )
        join_kwargs: dict[str, Any] = {}
        if operation in (
            "Naselja po normalizovanom nazivu",
            "Reke po normalizovanom nazivu",
        ):
            join_kwargs["name_column"] = st.selectbox(
                "Kolona naziva", frame_columns(source_frame)
            )
        elif operation == "Najblize naselje":
            max_distance = st.number_input(
                "Maksimalno rastojanje (m, 0 = bez limita)",
                min_value=0.0, value=50_000.0, step=1_000.0,
            )
            join_kwargs["max_distance_m"] = max_distance or None

        if st.button("Izvrsi spajanje", type="primary"):
            try:
                if operation == "Naselja po normalizovanom nazivu":
                    result = join_places_with_settlements(
                        source_frame, database_layers["Naselja"], join_kwargs["name_column"]
                    )
                elif operation == "Reke po normalizovanom nazivu":
                    result = join_rivers_by_name(
                        source_frame, database_layers["Reke"], join_kwargs["name_column"]
                    )
                elif operation == "Najblize naselje":
                    result = spatial_join_nearest_settlement(
                        source_frame,
                        database_layers["Naselja"],
                        max_distance_m=join_kwargs["max_distance_m"],
                    )
                else:
                    result = spatial_join_buildings_flood_zones(
                        source_frame, database_layers["Poplavne zone"]
                    )
            except Exception as exc:
                st.error(f"Spajanje nije uspelo: {exc}")
            else:
                st.session_state["join_result"] = result.data
                st.session_state["join_statistics"] = {
                    "total": result.total,
                    "matched": result.matched,
                    "match_percent": result.match_percent,
                }

        if "join_result" in st.session_state:
            statistics = st.session_state["join_statistics"]
            metric_columns = st.columns(3)
            metric_columns[0].metric("Ukupno redova", statistics["total"])
            metric_columns[1].metric("Spojeno", statistics["matched"])
            metric_columns[2].metric("Uspesnost", f"{statistics['match_percent']}%")
            st.caption("Nespojeni redovi su zadrzani radi kontrole kvaliteta.")
            st.dataframe(
                attributes_dataframe(st.session_state["join_result"]).head(200),
                use_container_width=True,
            )

        st.divider()
        st.subheader("Import izabranog sloja u PostGIS")
        import_options = {f"Ucitan | {name}": frame for name, frame in loaded_layers.items()}
        if "join_result" in st.session_state:
            import_options["Rezultat poslednjeg spajanja"] = st.session_state["join_result"]
        import_name = st.selectbox("Sloj za import", list(import_options))
        import_frame = import_options[import_name]
        target_table = st.text_input("Ciljna tabela", value="gis_imported_layer")
        mode = st.selectbox("Nacin upisa", ("fail", "append", "replace"))
        replace_confirmed = st.checkbox(
            "Potvrdjujem zamenu postojece ciljne tabele",
            disabled=mode != "replace",
        )
        st.info(f"Za upis je pripremljeno {len(import_frame)} redova u EPSG:4326.")
        if st.button(
            "Upisi u PostGIS",
            disabled=mode == "replace" and not replace_confirmed,
            type="primary",
        ):
            try:
                result = import_geodataframe(import_frame, target_table, mode=mode)
            except (PostGISImportError, Exception) as exc:
                st.error(f"Import nije uspeo: {exc}")
            else:
                st.success(
                    f"Upisano {result['inserted_rows']} redova u {result['table']}; "
                    f"ukupno {result['total_rows']}."
                )
