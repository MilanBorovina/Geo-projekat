"""CLI for training, prediction, vectorization and synthetic ML demonstration."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.ml_prediction import MLPredictionError, predict_raster  # noqa: E402
from src.ml_training import (  # noqa: E402
    ChannelMapping,
    MLTrainingError,
    align_mask_to_raster,
    generate_synthetic_demo_data,
    train_random_forest,
    validate_raster_mask,
)
from src.vectorization import (  # noqa: E402
    VectorizationError,
    insert_flood_zones,
    vectorize_flood_raster,
)


def add_channel_arguments(parser: argparse.ArgumentParser) -> None:
    """Add optional one-based semantic band mapping arguments."""
    parser.add_argument("--blue", type=int)
    parser.add_argument("--green", type=int)
    parser.add_argument("--red", type=int)
    parser.add_argument("--nir", type=int)
    parser.add_argument("--swir1", type=int)


def add_training_arguments(parser: argparse.ArgumentParser) -> None:
    """Add configurable Random Forest training arguments."""
    add_channel_arguments(parser)
    parser.add_argument("--model-name", default="flood_random_forest")
    parser.add_argument("--n-estimators", type=int, default=200)
    parser.add_argument("--max-depth", type=int)
    parser.add_argument("--min-samples-leaf", type=int, default=2)
    parser.add_argument("--max-training-pixels", type=int, default=100_000)
    parser.add_argument("--test-size", type=float, default=0.2)
    parser.add_argument("--align-mask", action="store_true")


def channel_mapping(args: argparse.Namespace) -> ChannelMapping:
    """Build ChannelMapping from CLI arguments."""
    return ChannelMapping(args.blue, args.green, args.red, args.nir, args.swir1)


def build_parser() -> argparse.ArgumentParser:
    """Build CLI subcommands for each pipeline stage."""
    parser = argparse.ArgumentParser(description="Random Forest flood ML pipeline")
    subparsers = parser.add_subparsers(dest="command")

    demo = subparsers.add_parser("demo", help="Pokreni ceo sinteticki demo")
    demo.add_argument("--model-name", default="synthetic_demo_flood_rf")
    demo.add_argument("--n-estimators", type=int, default=200)
    demo.add_argument("--max-depth", type=int)
    demo.add_argument("--min-samples-leaf", type=int, default=2)
    demo.add_argument("--max-training-pixels", type=int, default=60_000)
    demo.add_argument("--minimum-area-m2", type=float, default=5_000)
    demo.add_argument("--save-postgis", action="store_true")

    train = subparsers.add_parser("train", help="Treniraj model")
    train.add_argument("raster", type=Path)
    train.add_argument("mask", type=Path)
    add_training_arguments(train)

    predict = subparsers.add_parser("predict", help="Predikcija kompletnog rastera")
    predict.add_argument("model", type=Path)
    predict.add_argument("raster", type=Path)
    predict.add_argument("--output-stem")
    predict.add_argument("--no-probability", action="store_true")

    full = subparsers.add_parser("full", help="Trening, predikcija i vektorizacija")
    full.add_argument("raster", type=Path)
    full.add_argument("mask", type=Path)
    add_training_arguments(full)
    full.add_argument("--minimum-area-m2", type=float, default=1_000)
    full.add_argument("--save-postgis", action="store_true")
    return parser


def maybe_align_mask(
    raster: Path,
    mask: Path,
    enabled: bool,
    model_name: str,
) -> Path:
    """Validate inputs or align a mismatched mask when explicitly requested."""
    try:
        validate_raster_mask(raster, mask)
        return mask
    except MLTrainingError:
        if not enabled:
            raise
    aligned = PROJECT_ROOT / "data" / "processed" / f"{model_name}_aligned_mask.tif"
    align_mask_to_raster(raster, mask, aligned)
    validate_raster_mask(raster, aligned)
    return aligned


def run_training(
    args: argparse.Namespace,
    raster: Path,
    mask: Path,
    mapping: ChannelMapping,
    *,
    synthetic_demo: bool = False,
):
    """Run configurable training and print concise scalar metrics."""
    result = train_random_forest(
        raster,
        mask,
        mapping,
        model_name=args.model_name,
        n_estimators=args.n_estimators,
        max_depth=args.max_depth,
        min_samples_leaf=args.min_samples_leaf,
        max_training_pixels=args.max_training_pixels,
        test_size=getattr(args, "test_size", 0.2),
        synthetic_demo=synthetic_demo,
    )
    scalars = {
        key: value for key, value in result.metrics.items()
        if isinstance(value, (int, float))
    }
    print("Metrike:")
    print(json.dumps(scalars, indent=2))
    print(f"Model: {result.model_path}")
    return result


def run_full_pipeline(
    args: argparse.Namespace,
    raster: Path,
    mask: Path,
    mapping: ChannelMapping,
    *,
    synthetic_demo: bool = False,
) -> dict[str, object]:
    """Train, predict, vectorize and optionally persist flood zones."""
    training = run_training(
        args, raster, mask, mapping, synthetic_demo=synthetic_demo
    )
    prediction = predict_raster(
        training.model_path,
        raster,
        output_stem=args.model_name,
    )
    vector_path = PROJECT_ROOT / "outputs" / "vectors" / f"{args.model_name}_zones.geojson"
    zones = vectorize_flood_raster(
        prediction.classified_raster_path,
        probability_raster_path=prediction.probability_raster_path,
        minimum_area_m2=args.minimum_area_m2,
        source_raster_name=raster.name,
        model_name=args.model_name,
        output_path=vector_path,
        synthetic_demo=synthetic_demo,
    )
    postgis_result = None
    if args.save_postgis:
        postgis_result = insert_flood_zones(zones)
    summary = {
        "synthetic_demo": synthetic_demo,
        "model": str(training.model_path),
        "classified_raster": str(prediction.classified_raster_path),
        "probability_raster": str(prediction.probability_raster_path),
        "valid_pixels": prediction.valid_pixels,
        "flooded_pixels": prediction.flooded_pixels,
        "vector_geojson": str(vector_path),
        "polygon_count": len(zones),
        "postgis": postgis_result,
        "metrics": {
            key: training.metrics[key]
            for key in ("accuracy", "precision", "recall", "f1", "iou_jaccard")
        },
    }
    print("Pipeline rezultat:")
    print(json.dumps(summary, indent=2))
    return summary


def main() -> int:
    """Execute the selected ML pipeline stage."""
    parser = build_parser()
    args = parser.parse_args()
    if args.command is None:
        args = parser.parse_args(["demo"])
    command = args.command
    try:
        if command == "demo":
            raster, labels, mapping = generate_synthetic_demo_data()
            print("SINTETICKI DEMO: podaci nisu zvanicni satelitski/hidroloski podaci.")
            run_full_pipeline(args, raster, labels, mapping, synthetic_demo=True)
        elif command == "train":
            labels = maybe_align_mask(
                args.raster, args.mask, args.align_mask, args.model_name
            )
            run_training(args, args.raster, labels, channel_mapping(args))
        elif command == "predict":
            result = predict_raster(
                args.model,
                args.raster,
                output_stem=args.output_stem,
                write_probability=not args.no_probability,
            )
            print(result)
        else:
            labels = maybe_align_mask(
                args.raster, args.mask, args.align_mask, args.model_name
            )
            run_full_pipeline(
                args, args.raster, labels, channel_mapping(args)
            )
    except (MLTrainingError, MLPredictionError, VectorizationError) as exc:
        print(f"Greska: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
