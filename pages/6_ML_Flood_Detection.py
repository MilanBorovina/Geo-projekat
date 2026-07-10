"""Streamlit Random Forest training, prediction and flood-vectorization UI."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import streamlit as st

from src.ml_prediction import predict_raster
from src.ml_training import (
    ChannelMapping,
    MLTrainingError,
    align_mask_to_raster,
    generate_synthetic_demo_data,
    train_random_forest,
    validate_raster_mask,
)
from src.raster_processing import create_raster_preview, discover_rasters, raster_metadata
from src.vectorization import insert_flood_zones, vectorize_flood_raster


st.set_page_config(
    page_title="ML detekcija poplava",
    page_icon=":material/model_training:",
    layout="wide",
)
st.title("ML detekcija poplava")
st.caption("RandomForestClassifier: trening, evaluacija, predikcija i vektorizacija")


PROJECT_ROOT = Path(__file__).resolve().parents[1]
RASTER_DIRECTORY = PROJECT_ROOT / "data" / "raw" / "raster"
LABEL_DIRECTORY = PROJECT_ROOT / "data" / "raw" / "labels"


def run_pipeline(
    raster_path: Path,
    mask_path: Path,
    mapping: ChannelMapping,
    *,
    model_name: str,
    n_estimators: int,
    max_depth: int | None,
    min_samples_leaf: int,
    max_training_pixels: int,
    test_size: float,
    minimum_area_m2: float,
    synthetic_demo: bool,
) -> dict[str, object]:
    """Execute every ML stage and return artifacts for Streamlit display."""
    training = train_random_forest(
        raster_path,
        mask_path,
        mapping,
        model_name=model_name,
        n_estimators=n_estimators,
        max_depth=max_depth,
        min_samples_leaf=min_samples_leaf,
        max_training_pixels=max_training_pixels,
        test_size=test_size,
        synthetic_demo=synthetic_demo,
    )
    prediction = predict_raster(
        training.model_path, raster_path, output_stem=model_name
    )
    vector_path = PROJECT_ROOT / "outputs" / "vectors" / f"{model_name}_zones.geojson"
    zones = vectorize_flood_raster(
        prediction.classified_raster_path,
        probability_raster_path=prediction.probability_raster_path,
        minimum_area_m2=minimum_area_m2,
        source_raster_name=raster_path.name,
        model_name=model_name,
        output_path=vector_path,
        synthetic_demo=synthetic_demo,
    )
    preview = create_raster_preview(
        prediction.classified_raster_path,
        bands=(1,),
        mode="single",
        colormap="classified",
        max_size=768,
    )
    return {
        "training": training,
        "prediction": prediction,
        "zones": zones,
        "vector_path": vector_path,
        "preview": preview,
        "synthetic_demo": synthetic_demo,
    }


demo_tab, custom_tab, results_tab = st.tabs(
    ["Sinteticki demo", "Sopstveni podaci", "Rezultati"]
)

with demo_tab:
    st.warning(
        "Sinteticki demo nije satelitski snimak niti zvanicna poplavna maska. "
        "Namenjen je iskljucivo proveri kompletnog ML pipeline-a."
    )
    demo_columns = st.columns(4)
    demo_estimators = demo_columns[0].number_input(
        "Broj stabala", min_value=10, max_value=1000, value=200, step=10,
        key="demo_estimators",
    )
    demo_depth = demo_columns[1].number_input(
        "Max depth (0 = None)", min_value=0, max_value=100, value=0,
        key="demo_depth",
    )
    demo_leaf = demo_columns[2].number_input(
        "Min samples leaf", min_value=1, max_value=100, value=2,
        key="demo_leaf",
    )
    demo_pixels = demo_columns[3].number_input(
        "Maks. trening piksela", min_value=1000, max_value=500000,
        value=60000, step=1000, key="demo_pixels",
    )
    demo_min_area = st.number_input(
        "Minimalna povrsina poligona (m2)", min_value=0.0,
        value=5000.0, step=1000.0, key="demo_area",
    )
    if st.button("Pokreni kompletan sinteticki demo", type="primary"):
        with st.spinner("Generisanje podataka, trening, predikcija i vektorizacija..."):
            try:
                raster_path, mask_path, mapping = generate_synthetic_demo_data()
                result = run_pipeline(
                    raster_path,
                    mask_path,
                    mapping,
                    model_name="synthetic_demo_flood_rf",
                    n_estimators=int(demo_estimators),
                    max_depth=int(demo_depth) or None,
                    min_samples_leaf=int(demo_leaf),
                    max_training_pixels=int(demo_pixels),
                    test_size=0.2,
                    minimum_area_m2=demo_min_area,
                    synthetic_demo=True,
                )
            except Exception as exc:
                st.error(f"Sinteticki pipeline nije uspeo: {exc}")
            else:
                st.session_state["ml_result"] = result
                st.success("Sinteticki ML pipeline je zavrsen.")

with custom_tab:
    raster_paths = discover_rasters(RASTER_DIRECTORY)
    label_paths = discover_rasters(LABEL_DIRECTORY)
    label_paths.extend(
        path for path in discover_rasters(RASTER_DIRECTORY / "demo")
        if "label" in path.name.lower()
    )
    raster_paths = [
        path for path in raster_paths
        if "label" not in path.name.lower()
        and "prediction" not in path.name.lower()
        and "probability" not in path.name.lower()
    ]
    if not raster_paths or not label_paths:
        st.info(
            "Postavite visekanalni GeoTIFF u `data/raw/raster/` i jednokanalnu "
            "0/1/255 masku u `data/raw/labels/`, ili pokrenite sinteticki demo."
        )
    else:
        input_columns = st.columns(2)
        raster_path = input_columns[0].selectbox(
            "Satelitski raster", raster_paths,
            format_func=lambda path: str(path.relative_to(RASTER_DIRECTORY)),
        )
        mask_path = input_columns[1].selectbox(
            "Label maska", label_paths,
            format_func=lambda path: path.name,
        )
        metadata = raster_metadata(raster_path)
        band_options = [None] + list(range(1, metadata["band_count"] + 1))
        st.write(f"Raster ima **{metadata['band_count']}** kanala i CRS `{metadata['crs']}`.")
        mapping_columns = st.columns(5)
        defaults = {"blue": 1, "green": 2, "red": 3, "nir": 4, "swir1": 5}
        selected_mapping = {}
        for column_widget, semantic in zip(
            mapping_columns, ("blue", "green", "red", "nir", "swir1")
        ):
            default = defaults[semantic]
            index = band_options.index(default) if default in band_options else 0
            selected_mapping[semantic] = column_widget.selectbox(
                semantic.upper(), band_options, index=index,
                format_func=lambda value: "Nije mapiran" if value is None else f"Band {value}",
                key=f"mapping_{semantic}",
            )
        align_mask = st.checkbox("Automatski poravnaj masku na grid rastera")
        model_name = st.text_input("Naziv modela", value="custom_flood_rf")
        hyper = st.columns(5)
        n_estimators = hyper[0].number_input("Stabla", 10, 1000, 200, 10)
        max_depth_value = hyper[1].number_input("Max depth", 0, 100, 0)
        min_leaf = hyper[2].number_input("Min leaf", 1, 100, 2)
        max_pixels = hyper[3].number_input("Maks. pikseli", 1000, 1000000, 100000, 1000)
        test_size = hyper[4].number_input("Test deo", 0.05, 0.5, 0.2, 0.05)
        minimum_area = st.number_input("Min. poligon (m2)", 0.0, value=1000.0)
        if st.button("Pokreni trening i predikciju", type="primary"):
            with st.spinner("ML pipeline je u toku..."):
                try:
                    active_mask = mask_path
                    try:
                        validate_raster_mask(raster_path, active_mask)
                    except MLTrainingError:
                        if not align_mask:
                            raise
                        active_mask = (
                            PROJECT_ROOT / "data" / "processed" /
                            f"{model_name}_aligned_mask.tif"
                        )
                        align_mask_to_raster(raster_path, mask_path, active_mask)
                    result = run_pipeline(
                        raster_path,
                        active_mask,
                        ChannelMapping.from_mapping(selected_mapping),
                        model_name=model_name,
                        n_estimators=int(n_estimators),
                        max_depth=int(max_depth_value) or None,
                        min_samples_leaf=int(min_leaf),
                        max_training_pixels=int(max_pixels),
                        test_size=float(test_size),
                        minimum_area_m2=float(minimum_area),
                        synthetic_demo=False,
                    )
                except Exception as exc:
                    st.error(f"ML pipeline nije uspeo: {exc}")
                else:
                    st.session_state["ml_result"] = result
                    st.success("Trening, predikcija i vektorizacija su zavrseni.")

with results_tab:
    if "ml_result" not in st.session_state:
        st.info("Pokrenite sinteticki demo ili pipeline nad sopstvenim podacima.")
    else:
        result = st.session_state["ml_result"]
        training = result["training"]
        prediction = result["prediction"]
        zones = result["zones"]
        if result["synthetic_demo"]:
            st.warning("Prikazani rezultati su sinteticki demonstracioni rezultati.")
        metrics = training.metrics
        metric_columns = st.columns(5)
        for column, key, label in zip(
            metric_columns,
            ("accuracy", "precision", "recall", "f1", "iou_jaccard"),
            ("Accuracy", "Precision", "Recall", "F1", "IoU"),
        ):
            column.metric(label, f"{metrics[key]:.4f}")
        st.write("**Confusion matrix**")
        st.dataframe(
            pd.DataFrame(
                metrics["confusion_matrix"],
                index=["Stvarno 0", "Stvarno 1"],
                columns=["Predikcija 0", "Predikcija 1"],
            )
        )
        figures = st.columns(2)
        figures[0].image(str(training.confusion_matrix_path), caption="Confusion matrix")
        figures[1].image(str(training.feature_importance_png_path), caption="Feature importance")
        st.image(
            str(result["preview"].png_path),
            caption="Klasifikovani raster: 0/1/255",
            use_container_width=True,
        )
        output_columns = st.columns(3)
        output_columns[0].metric("Validni pikseli", prediction.valid_pixels)
        output_columns[1].metric("Poplavljeni pikseli", prediction.flooded_pixels)
        output_columns[2].metric("Poligoni", len(zones))
        if not zones.empty:
            st.dataframe(zones.drop(columns=[zones.geometry.name]), use_container_width=True)
            st.download_button(
                "Preuzmi ML zone kao GeoJSON",
                data=zones.to_json(drop_id=True),
                file_name=result["vector_path"].name,
                mime="application/geo+json",
            )
            if st.button("Upisi detektovane zone u flood_zones"):
                try:
                    saved = insert_flood_zones(zones)
                except Exception as exc:
                    st.error(f"PostGIS upis nije uspeo: {exc}")
                else:
                    st.success(f"Upisano/azurirano {saved['inserted_or_updated']} zona.")
        st.write(f"Model: `{training.model_path}`")
        st.write(f"Klasifikacija: `{prediction.classified_raster_path}`")
        st.write(f"Probability: `{prediction.probability_raster_path}`")
