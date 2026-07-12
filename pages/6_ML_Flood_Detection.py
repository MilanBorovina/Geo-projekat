"""Step-by-step Streamlit workflow for flood classification and review."""

from __future__ import annotations

from pathlib import Path
import re

import folium
import pandas as pd
import streamlit as st
from streamlit_folium import st_folium

from src.crud import delete, read_all, read_geodataframe, update
from src.map_utils import LayerStyle, add_geodataframe_layer, add_layer_control, add_osm_basemap, create_base_map, fit_map_to_bounds
from src.ml_prediction import predict_raster
from src.ml_training import ChannelMapping, MLTrainingError, align_mask_to_raster, train_random_forest, validate_raster_mask
from src.raster_processing import create_raster_preview, discover_rasters, raster_metadata
from src.vectorization import insert_flood_zones, vectorize_flood_raster


st.set_page_config(page_title="ML detekcija poplava", page_icon=":material/model_training:", layout="wide")
st.title("ML detekcija poplava")
st.caption("Raster i maska -> trening -> predikcija -> vektorizacija -> PostGIS")

ROOT = Path(__file__).resolve().parents[1]
RASTERS = ROOT / "data/raw/raster"
LABELS = ROOT / "data/raw/labels"
UPLOADS = ROOT / "data/processed/ml_uploads"
MODELS = ROOT / "models"
OUTPUT_RASTERS = ROOT / "outputs/rasters"
OUTPUT_VECTORS = ROOT / "outputs/vectors"


def safe_name(name: str) -> str:
    value = re.sub(r"[^A-Za-z0-9_.-]+", "_", Path(name).name)
    return value[:120]


def persist_upload(upload, prefix: str) -> Path | None:
    if upload is None:
        return None
    UPLOADS.mkdir(parents=True, exist_ok=True)
    target = UPLOADS / f"{prefix}_{safe_name(upload.name)}"
    payload = upload.getvalue()
    if not target.exists() or target.read_bytes() != payload:
        target.write_bytes(payload)
    return target


def show_metadata(path: Path, label: str) -> None:
    metadata = raster_metadata(path)
    st.markdown(f"**{label}**")
    st.dataframe(pd.DataFrame({"Svojstvo": metadata.keys(), "Vrednost": [str(v) for v in metadata.values()]}), hide_index=True, use_container_width=True)
    preview = create_raster_preview(path, bands=(1,), mode="single", colormap="gray", max_size=480)
    st.image(str(preview.png_path), caption=label, use_container_width=True)


def result_map(zones):
    map_object = create_base_map()
    add_osm_basemap(map_object)
    if zones is not None and not zones.empty:
        report = add_geodataframe_layer(
            map_object, zones, "Detektovane zone",
            style=LayerStyle(color="#C43D32", fill_opacity=0.45, tooltip_fields=tuple(c for c in ("detection_id", "risk_class", "confidence", "area_ha") if c in zones.columns)),
        )
        fit_map_to_bounds(map_object, report["bounds"])
    add_layer_control(map_object)
    return map_object


steps = st.tabs(["1 Podaci", "2 Kanali", "3 Trening", "4 Predikcija", "5 Vektorizacija", "6 PostGIS", "7 Atributi"])

with steps[0]:
    local_rasters = [p for p in discover_rasters(RASTERS) if "label" not in p.name.lower()]
    local_labels = discover_rasters(LABELS) + [p for p in discover_rasters(RASTERS / "demo") if "label" in p.name.lower()]
    left, right = st.columns(2)
    raster_choice = left.selectbox("Postojeci raster", [None] + local_rasters, format_func=lambda p: "Izaberite ili uploadujte" if p is None else str(p.relative_to(RASTERS)))
    raster_upload = left.file_uploader("Upload GeoTIFF rastera", type=["tif", "tiff"], key="ml_raster_upload")
    label_choice = right.selectbox("Postojeca label maska", [None] + local_labels, format_func=lambda p: "Izaberite ili uploadujte" if p is None else p.name)
    label_upload = right.file_uploader("Upload label maske", type=["tif", "tiff"], key="ml_label_upload")
    uploaded_raster = persist_upload(raster_upload, "raster")
    uploaded_label = persist_upload(label_upload, "label")
    if uploaded_label or (label_choice and label_choice != st.session_state.get("ml_original_label")):
        st.session_state.pop("ml_aligned_label", None)
    active_raster = uploaded_raster or raster_choice or st.session_state.get("ml_raster_path")
    active_label = uploaded_label or st.session_state.get("ml_aligned_label") or label_choice or st.session_state.get("ml_label_path")
    if label_choice:
        st.session_state["ml_original_label"] = label_choice
    st.session_state["ml_raster_path"] = active_raster
    st.session_state["ml_label_path"] = active_label
    if active_raster:
        with left: show_metadata(active_raster, "Raster pregled")
    if active_label:
        with right: show_metadata(active_label, "Maska pregled (0/1/255)")
    if active_raster and active_label:
        try:
            info = validate_raster_mask(active_raster, active_label)
            st.success(f"Raster i maska su poravnati. Validnih label piksela: {info['valid_label_pixels']:,}.")
        except MLTrainingError as exc:
            st.warning(str(exc))
            if st.button("Poravnaj masku na raster", type="primary"):
                target = ROOT / "data/processed/aligned_ml_mask.tif"
                aligned = align_mask_to_raster(active_raster, active_label, target)
                st.session_state["ml_aligned_label"] = aligned
                st.session_state["ml_label_path"] = aligned
                st.success(f"Poravnata maska: `{target}`")

with steps[1]:
    raster_path = st.session_state.get("ml_raster_path")
    if not raster_path:
        st.info("Prvo izaberite raster u koraku 1.")
    else:
        count = raster_metadata(raster_path)["band_count"]
        options = [None] + list(range(1, count + 1))
        is_sentinel1 = "s1hand" in Path(raster_path).name.lower()
        defaults = (None, None, None, None, None) if is_sentinel1 else (1, 2, 3, 4, 5)
        if is_sentinel1:
            st.info(
                "Prepoznat je Sen1Floods11 Sentinel-1 SAR raster: band 1 je VV, "
                "band 2 je VH. Opticke Blue/Green/Red/NIR/SWIR1 uloge i "
                "NDWI/MNDWI/NDVI nisu primenljive; ostavite mapiranje prazno."
            )
        cols = st.columns(5)
        mapping = {}
        for col, semantic, default in zip(cols, ("blue", "green", "red", "nir", "swir1"), defaults):
            mapping[semantic] = col.selectbox(semantic.upper(), options, index=options.index(default) if default in options else 0, format_func=lambda x: "Nije mapiran" if x is None else f"Band {x}", key=f"ml_{semantic}")
        selected_bands = st.multiselect("Kanali koje model koristi", range(1, count + 1), default=list(range(1, count + 1)))
        indices = st.columns(3)
        use_ndwi = indices[0].checkbox("Koristi NDWI", True)
        use_mndwi = indices[1].checkbox("Koristi MNDWI", True)
        use_ndvi = indices[2].checkbox("Koristi NDVI", True)
        st.session_state["ml_feature_config"] = {"mapping": mapping, "selected_bands": selected_bands, "use_ndwi": use_ndwi, "use_mndwi": use_mndwi, "use_ndvi": use_ndvi}

with steps[2]:
    model_name = st.text_input("Naziv modela", "flood_random_forest")
    params = st.columns(6)
    estimators = params[0].number_input("n_estimators", 10, 2000, 200, 10)
    depth = params[1].number_input("max_depth (0=None)", 0, 200, 0)
    leaf = params[2].number_input("min_samples_leaf", 1, 100, 2)
    test_size = params[3].number_input("test_size", 0.05, 0.5, 0.2, 0.05)
    max_pixels = params[4].number_input("Maks. piksela", 1000, 2000000, 100000, 1000)
    balance = params[5].checkbox("Balansiraj klase", True)
    if st.button("Treniraj model", type="primary"):
        progress = st.progress(5, "Validacija ulaza")
        try:
            raster_path = st.session_state.get("ml_raster_path")
            mask_path = st.session_state.get("ml_label_path")
            config = st.session_state.get("ml_feature_config")
            if not raster_path or not mask_path or not config:
                raise MLTrainingError("Izaberite podatke i konfigurisite kanale u prethodnim koracima.")
            validate_raster_mask(raster_path, mask_path)
            progress.progress(20, "Uzorkovanje i treniranje modela")
            training = train_random_forest(raster_path, mask_path, ChannelMapping.from_mapping(config["mapping"]), model_name=safe_name(model_name).rsplit(".", 1)[0], n_estimators=int(estimators), max_depth=int(depth) or None, min_samples_leaf=int(leaf), test_size=float(test_size), max_training_pixels=int(max_pixels), selected_bands=config["selected_bands"], use_ndwi=config["use_ndwi"], use_mndwi=config["use_mndwi"], use_ndvi=config["use_ndvi"], balance_classes=balance)
            progress.progress(100, "Model i izvestaji su sacuvani")
            st.session_state["ml_training"] = training
        except Exception as exc:
            progress.empty(); st.error(f"Trening nije uspeo: {exc}")
        else:
            st.success(f"Model je sacuvan: `{training.model_path.name}`")
    training = st.session_state.get("ml_training")
    if training:
        metrics = training.metrics
        metric_cols = st.columns(5)
        for col, key in zip(metric_cols, ("accuracy", "precision", "recall", "f1", "iou_jaccard")): col.metric(key.upper(), f"{metrics[key]:.4f}")
        images = st.columns(2)
        images[0].image(str(training.confusion_matrix_path), caption="Confusion matrix")
        images[1].image(str(training.feature_importance_png_path), caption="Feature importance")
        st.dataframe(pd.read_csv(training.feature_importance_csv_path), use_container_width=True)

with steps[3]:
    models = sorted(MODELS.glob("*.joblib"))
    selected_model = st.selectbox("Sacuvani model", models, format_func=lambda p: p.name)
    prediction_raster = st.session_state.get("ml_raster_path")
    st.caption(f"Raster: `{prediction_raster}`" if prediction_raster else "Izaberite raster u koraku 1.")
    if st.button("Pokreni detekciju poplavljenih povrsina", type="primary"):
        try:
            prediction = predict_raster(selected_model, prediction_raster, output_stem=f"{selected_model.stem}_detection")
            st.session_state["ml_prediction"] = prediction
        except Exception as exc: st.error(f"Predikcija nije uspela: {exc}")
        else: st.success("Classified i probability GeoTIFF su napravljeni.")
    prediction = st.session_state.get("ml_prediction")
    if prediction:
        preview = create_raster_preview(prediction.classified_raster_path, bands=(1,), mode="single", colormap="classified", max_size=700)
        st.image(str(preview.png_path), caption="Klasifikacija 0/1/255", use_container_width=True)
        for label, path in (("Preuzmi classified GeoTIFF", prediction.classified_raster_path), ("Preuzmi probability GeoTIFF", prediction.probability_raster_path)):
            if path: st.download_button(label, path.read_bytes(), file_name=path.name, mime="image/tiff")

with steps[4]:
    settings = st.columns(3)
    minimum_area = settings[0].number_input("Minimalna povrsina (m2)", 0.0, value=1000.0)
    minimum_confidence = settings[1].slider("Minimalni confidence", 0.0, 1.0, 0.5, 0.01)
    merge_mode = settings[2].selectbox("Spajanje susednih poligona", ["Spoji", "Zadrzi odvojeno"])
    if st.button("Vektorizuj rezultat", type="primary"):
        prediction = st.session_state.get("ml_prediction")
        try:
            if not prediction: raise ValueError("Prvo pokrenite predikciju.")
            model = selected_model.stem if selected_model else "flood_model"
            output = OUTPUT_VECTORS / f"{model}_zones.geojson"
            zones = vectorize_flood_raster(prediction.classified_raster_path, probability_raster_path=prediction.probability_raster_path, minimum_area_m2=minimum_area, minimum_confidence=minimum_confidence, dissolve_adjacent=merge_mode == "Spoji", source_raster_name=Path(st.session_state["ml_raster_path"]).name, model_name=model, output_path=output)
            st.session_state["ml_zones"] = zones; st.session_state["ml_vector_path"] = output
        except Exception as exc: st.error(f"Vektorizacija nije uspela: {exc}")
    zones = st.session_state.get("ml_zones")
    if zones is not None:
        metrics = st.columns(3)
        metrics[0].metric("Broj zona", len(zones)); metrics[1].metric("Ukupna povrsina", f"{zones.get('area_ha', pd.Series(dtype=float)).sum():.2f} ha"); metrics[2].metric("Prosecan confidence", f"{zones.get('confidence', pd.Series(dtype=float)).mean():.3f}" if len(zones) else "-")
        st.dataframe(zones.drop(columns="geometry"), use_container_width=True)
        st_folium(result_map(zones), height=520, use_container_width=True, returned_objects=[])
        st.download_button("Preuzmi GeoJSON", zones.to_json(drop_id=True), "ml_flood_zones.geojson", "application/geo+json")
        st.session_state["ml_current_geojson"] = zones

with steps[5]:
    zones = st.session_state.get("ml_zones")
    if zones is None or zones.empty:
        st.info("Vektorizujte rezultat pre PostGIS upisa.")
    else:
        st.dataframe(zones.drop(columns="geometry"), use_container_width=True)
        fields = st.columns(2)
        detection_name = fields[0].text_input("Naziv detekcije", "ml_detection")
        source = fields[1].text_input("Izvor", Path(st.session_state.get("ml_raster_path", "raster")).name)
        notes = st.text_area("Napomena", "ML detekcija; proveriti pre operativne upotrebe.")
        try: events = read_all("flood_events", sort_by="event_date", ascending=False)
        except Exception: events = pd.DataFrame()
        event_options = [None] + events.get("id", pd.Series(dtype=int)).astype(int).tolist()
        event_id = st.selectbox("Poplavni dogadjaj (opciono)", event_options, format_func=lambda x: "Nije povezan" if x is None else f"#{x} - {events.loc[events.id == x, 'event_date'].iloc[0]}")
        st.caption("Isti naziv detekcije koristi UPSERT i ne pravi duplikate pri ponovljenom kliku.")
        if st.button("Sacuvaj zone u PostGIS", type="primary"):
            try: result = insert_flood_zones(zones, notes=notes, detection_name=safe_name(detection_name), source=source, flood_event_id=event_id)
            except Exception as exc: st.error(f"PostGIS upis nije uspeo: {exc}")
            else: st.success(f"Upisano ili osvezeno {result['inserted_or_updated']} zona."); st.cache_data.clear()

with steps[6]:
    if st.session_state.pop("ml_attribute_flash", None):
        st.success("Podaci ML zone su osvezeni.")
    try:
        all_zones = read_all("flood_zones", geometry_format="wkt", sort_by="detected_at", ascending=False)
        ml_zones = all_zones[all_zones["notes"].fillna("").str.contains("ML", case=False) | all_zones["zone_name"].fillna("").str.startswith("ml_")]
    except Exception as exc:
        ml_zones = pd.DataFrame(); st.error(f"Zone nisu dostupne: {exc}")
    if ml_zones.empty:
        st.info("Nema ML detektovanih zona u bazi.")
    else:
        zone_id = st.selectbox("Detektovana zona", ml_zones.id.astype(int), format_func=lambda x: f"#{x} - {ml_zones.loc[ml_zones.id == x, 'zone_name'].iloc[0]}")
        row = ml_zones.loc[ml_zones.id == zone_id].iloc[0]
        form_cols = st.columns(2)
        zone_name = form_cols[0].text_input("zone_name", str(row.zone_name))
        risk = form_cols[1].selectbox("risk_class", ["low", "medium", "high"], index=["low", "medium", "high"].index(row.risk_class) if row.risk_class in ("low", "medium", "high") else 0)
        confidence = form_cols[0].number_input("confidence", 0.0, 1.0, float(row.confidence or 0), 0.01)
        notes_value = st.text_area("notes", str(row.notes or ""), key="edit_ml_notes")
        event_options = [None] + read_all("flood_events").id.astype(int).tolist()
        current_event = None if pd.isna(row.flood_event_id) else int(row.flood_event_id)
        event_value = form_cols[1].selectbox("flood_event_id", event_options, index=event_options.index(current_event))
        if st.button("Sacuvaj izmene", type="primary"):
            try: update("flood_zones", int(zone_id), {"zone_name": zone_name, "risk_class": risk, "confidence": confidence, "notes": notes_value, "flood_event_id": event_value})
            except Exception as exc: st.error(f"Izmena nije uspela: {exc}")
            else:
                st.cache_data.clear(); st.session_state["ml_attribute_flash"] = True; st.rerun()
        confirm = st.checkbox("Potvrdjujem brisanje izabrane zone")
        if st.button("Obrisi detektovanu zonu", disabled=not confirm):
            try: delete("flood_zones", int(zone_id))
            except Exception as exc: st.error(f"Brisanje nije uspelo: {exc}")
            else:
                st.cache_data.clear(); st.session_state["ml_attribute_flash"] = True; st.rerun()
