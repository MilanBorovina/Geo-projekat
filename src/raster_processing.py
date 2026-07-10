"""Bounded GeoTIFF inspection, processing and Folium preview generation."""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
from pathlib import Path
from typing import Any, Iterable, Sequence

import folium
import numpy as np
from PIL import Image
import rasterio
from rasterio.enums import Resampling
from rasterio.mask import mask
from rasterio.transform import Affine
from rasterio.vrt import WarpedVRT
from rasterio.warp import (
    calculate_default_transform,
    reproject,
    transform_bounds,
    transform_geom,
)
from shapely.geometry import box, mapping


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_RASTER_DIRECTORY = PROJECT_ROOT / "data" / "raw" / "raster"
DEFAULT_PREVIEW_DIRECTORY = PROJECT_ROOT / "outputs" / "rasters" / "previews"
SUPPORTED_RASTER_EXTENSIONS = {".tif", ".tiff"}

COLORMAPS = {
    "gray": ((0, (0, 0, 0)), (1, (255, 255, 255))),
    "viridis": (
        (0, (68, 1, 84)), (0.25, (59, 82, 139)),
        (0.5, (33, 145, 140)), (0.75, (94, 201, 98)), (1, (253, 231, 37)),
    ),
    "terrain": (
        (0, (37, 99, 42)), (0.35, (116, 160, 75)),
        (0.6, (194, 178, 128)), (0.82, (137, 110, 82)), (1, (255, 255, 255)),
    ),
    "blues": ((0, (239, 248, 255)), (0.5, (107, 174, 214)), (1, (8, 48, 107))),
    "reds": ((0, (255, 245, 240)), (0.5, (251, 106, 74)), (1, (103, 0, 13))),
    "classified": (
        (0, (49, 130, 189)), (0.2, (116, 196, 118)), (0.4, (254, 224, 139)),
        (0.6, (244, 109, 67)), (0.8, (173, 52, 62)), (1, (94, 79, 162)),
    ),
}


class RasterProcessingError(RuntimeError):
    """Raised when a raster is missing metadata or cannot be safely processed."""


@dataclass(frozen=True)
class RasterPreview:
    """A downsampled EPSG:4326 PNG and its geographic overlay metadata."""

    png_path: Path
    bounds: tuple[tuple[float, float], tuple[float, float]]
    width: int
    height: int
    bands: tuple[int, ...]
    mode: str


def discover_rasters(
    directory: Path | str = DEFAULT_RASTER_DIRECTORY,
) -> list[Path]:
    """Return local GeoTIFF files recursively, excluding generated outputs."""
    root = Path(directory)
    if not root.exists():
        return []
    return sorted(
        path for path in root.rglob("*")
        if path.is_file() and path.suffix.lower() in SUPPORTED_RASTER_EXTENSIONS
    )


def is_georeferenced(dataset: rasterio.io.DatasetReader) -> bool:
    """Return True when a dataset has a CRS and a non-identity affine transform."""
    return dataset.crs is not None and dataset.transform != Affine.identity()


def raster_metadata(path: Path | str) -> dict[str, Any]:
    """Read raster metadata without loading pixel arrays."""
    raster_path = Path(path)
    if not raster_path.exists():
        raise RasterProcessingError(f"Raster ne postoji: {raster_path}")
    try:
        with rasterio.open(raster_path) as dataset:
            bounds = dataset.bounds
            return {
                "path": str(raster_path),
                "driver": dataset.driver,
                "crs": str(dataset.crs) if dataset.crs else None,
                "epsg": dataset.crs.to_epsg() if dataset.crs else None,
                "resolution": tuple(abs(value) for value in dataset.res),
                "width": dataset.width,
                "height": dataset.height,
                "band_count": dataset.count,
                "dtypes": list(dataset.dtypes),
                "nodata": list(dataset.nodatavals),
                "bounds": (bounds.left, bounds.bottom, bounds.right, bounds.top),
                "transform": tuple(dataset.transform),
                "georeferenced": is_georeferenced(dataset),
                "size_mb": round(raster_path.stat().st_size / 1024 / 1024, 2),
            }
    except rasterio.errors.RasterioError as exc:
        raise RasterProcessingError(f"GeoTIFF ne moze da se otvori: {raster_path}") from exc


def _bounded_shape(width: int, height: int, max_size: int) -> tuple[int, int]:
    if max_size <= 0:
        raise RasterProcessingError("max_size mora biti veci od nule.")
    scale = min(1.0, max_size / max(width, height))
    return max(1, int(round(height * scale))), max(1, int(round(width * scale)))


def band_statistics(
    path: Path | str,
    *,
    bands: Sequence[int] | None = None,
    max_sample_size: int = 1024,
) -> list[dict[str, Any]]:
    """Calculate per-band statistics from a bounded overview read."""
    with rasterio.open(path) as dataset:
        selected = tuple(bands or range(1, dataset.count + 1))
        if not selected or min(selected) < 1 or max(selected) > dataset.count:
            raise RasterProcessingError("Izbor kanala je van opsega rastera.")
        out_height, out_width = _bounded_shape(
            dataset.width, dataset.height, max_sample_size
        )
        data = dataset.read(
            selected,
            out_shape=(len(selected), out_height, out_width),
            masked=True,
            resampling=Resampling.average,
        )
        results = []
        for index, band_number in enumerate(selected):
            values = data[index].compressed()
            if values.size:
                stats = {
                    "band": band_number,
                    "minimum": float(values.min()),
                    "maximum": float(values.max()),
                    "mean": float(values.mean()),
                    "std": float(values.std()),
                    "valid_samples": int(values.size),
                }
            else:
                stats = {
                    "band": band_number,
                    "minimum": None,
                    "maximum": None,
                    "mean": None,
                    "std": None,
                    "valid_samples": 0,
                }
            stats["sample_width"] = out_width
            stats["sample_height"] = out_height
            results.append(stats)
        return results


def reproject_raster(
    source_path: Path | str,
    destination_path: Path | str,
    *,
    target_crs: str = "EPSG:4326",
    resampling: Resampling = Resampling.bilinear,
) -> Path:
    """Reproject every band into a new georeferenced GeoTIFF."""
    destination = Path(destination_path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(source_path) as source:
        if not is_georeferenced(source):
            raise RasterProcessingError("Raster nije georeferenciran i ne moze se reprojektovati.")
        transform, width, height = calculate_default_transform(
            source.crs,
            target_crs,
            source.width,
            source.height,
            *source.bounds,
        )
        profile = source.profile.copy()
        profile.update(crs=target_crs, transform=transform, width=width, height=height)
        with rasterio.open(destination, "w", **profile) as target:
            for band_number in range(1, source.count + 1):
                reproject(
                    source=rasterio.band(source, band_number),
                    destination=rasterio.band(target, band_number),
                    src_transform=source.transform,
                    src_crs=source.crs,
                    src_nodata=source.nodatavals[band_number - 1],
                    dst_transform=transform,
                    dst_crs=target_crs,
                    dst_nodata=source.nodatavals[band_number - 1],
                    resampling=resampling,
                )
    return destination.resolve()


def clip_raster(
    source_path: Path | str,
    destination_path: Path | str,
    geometries: Iterable[dict[str, Any]],
    *,
    geometry_crs: str = "EPSG:4326",
    crop: bool = True,
) -> Path:
    """Clip a raster by GeoJSON geometries, transforming them to source CRS."""
    destination = Path(destination_path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(source_path) as source:
        if not is_georeferenced(source):
            raise RasterProcessingError("Raster nije georeferenciran i ne moze se iseci.")
        transformed = [
            transform_geom(geometry_crs, source.crs, geometry)
            for geometry in geometries
        ]
        if not transformed:
            raise RasterProcessingError("Nije prosledjena geometrija za isecanje.")
        try:
            clipped, clipped_transform = mask(
                source, transformed, crop=crop, nodata=source.nodata, filled=True
            )
        except ValueError as exc:
            raise RasterProcessingError("Geometrija isecanja ne preseca raster.") from exc
        profile = source.profile.copy()
        profile.update(
            height=clipped.shape[1],
            width=clipped.shape[2],
            transform=clipped_transform,
        )
        with rasterio.open(destination, "w", **profile) as target:
            target.write(clipped)
    return destination.resolve()


def clip_raster_to_bounds(
    source_path: Path | str,
    destination_path: Path | str,
    bounds: tuple[float, float, float, float],
    *,
    bounds_crs: str = "EPSG:4326",
) -> Path:
    """Clip a raster to a rectangular bounding box."""
    min_x, min_y, max_x, max_y = bounds
    if min_x >= max_x or min_y >= max_y:
        raise RasterProcessingError("Granice za isecanje nisu ispravne.")
    return clip_raster(
        source_path,
        destination_path,
        [mapping(box(*bounds))],
        geometry_crs=bounds_crs,
    )


def _stretch_band(band: np.ma.MaskedArray) -> np.ndarray:
    values = band.compressed()
    if not values.size:
        return np.zeros(band.shape, dtype=np.uint8)
    low, high = np.percentile(values, (2, 98))
    if not np.isfinite(low) or not np.isfinite(high) or high <= low:
        low, high = float(values.min()), float(values.max())
    if high <= low:
        return np.zeros(band.shape, dtype=np.uint8)
    scaled = np.clip((band.filled(low).astype("float32") - low) / (high - low), 0, 1)
    return (scaled * 255).astype(np.uint8)


def _apply_colormap(values: np.ndarray, colormap: str) -> np.ndarray:
    if colormap not in COLORMAPS:
        raise RasterProcessingError(f"Nepoznata paleta: {colormap}")
    stops = COLORMAPS[colormap]
    result = np.empty(values.shape + (3,), dtype=np.uint8)
    normalized = values.astype("float32") / 255.0
    positions = np.array([stop[0] for stop in stops], dtype="float32")
    colors = np.array([stop[1] for stop in stops], dtype="float32")
    for channel in range(3):
        result[..., channel] = np.interp(
            normalized, positions, colors[:, channel]
        ).astype(np.uint8)
    return result


def _preview_cache_path(
    source_path: Path,
    bands: Sequence[int],
    mode: str,
    colormap: str,
    max_size: int,
    output_directory: Path,
) -> Path:
    signature = (
        f"{source_path.resolve()}|{source_path.stat().st_mtime_ns}|{tuple(bands)}|"
        f"{mode}|{colormap}|{max_size}"
    )
    digest = hashlib.sha256(signature.encode("utf-8")).hexdigest()[:16]
    output_directory.mkdir(parents=True, exist_ok=True)
    return output_directory / f"{source_path.stem}_{digest}.png"


def create_raster_preview(
    path: Path | str,
    *,
    bands: Sequence[int] = (1,),
    mode: str = "single",
    colormap: str = "viridis",
    max_size: int = 1024,
    output_directory: Path | str = DEFAULT_PREVIEW_DIRECTORY,
) -> RasterPreview:
    """Create a downsampled, transparent EPSG:4326 PNG for Folium."""
    source_path = Path(path)
    selected = tuple(int(band) for band in bands)
    if mode not in ("single", "rgb"):
        raise RasterProcessingError("mode mora biti 'single' ili 'rgb'.")
    if mode == "single" and len(selected) != 1:
        raise RasterProcessingError("Single-band prikaz zahteva tacno jedan kanal.")
    if mode == "rgb" and len(selected) != 3:
        raise RasterProcessingError("RGB prikaz zahteva tacno tri kanala.")
    output_directory = Path(output_directory)
    png_path = _preview_cache_path(
        source_path, selected, mode, colormap, max_size, output_directory
    )

    with rasterio.open(source_path) as source:
        if not is_georeferenced(source):
            raise RasterProcessingError(
                "Raster nije georeferenciran: nedostaje CRS ili affine transform."
            )
        if min(selected) < 1 or max(selected) > source.count:
            raise RasterProcessingError("Izabrani kanal ne postoji u rasteru.")
        with WarpedVRT(source, crs="EPSG:4326", resampling=Resampling.bilinear) as vrt:
            out_height, out_width = _bounded_shape(vrt.width, vrt.height, max_size)
            data = vrt.read(
                selected,
                out_shape=(len(selected), out_height, out_width),
                masked=True,
                resampling=Resampling.bilinear,
            )
            masks = np.ma.getmaskarray(data)
            if mode == "rgb":
                rgb = np.dstack([_stretch_band(data[index]) for index in range(3)])
                alpha = (~np.any(masks, axis=0) * 255).astype(np.uint8)
            else:
                stretched = _stretch_band(data[0])
                rgb = _apply_colormap(stretched, colormap)
                alpha = (~masks[0] * 255).astype(np.uint8)
            rgba = np.dstack((rgb, alpha))
            if not png_path.exists():
                Image.fromarray(rgba, mode="RGBA").save(png_path, format="PNG", optimize=True)
            bounds = (
                (float(vrt.bounds.bottom), float(vrt.bounds.left)),
                (float(vrt.bounds.top), float(vrt.bounds.right)),
            )
    return RasterPreview(
        png_path=png_path.resolve(),
        bounds=bounds,
        width=out_width,
        height=out_height,
        bands=selected,
        mode=mode,
    )


def add_raster_overlay(
    map_object: folium.Map,
    preview: RasterPreview,
    *,
    layer_name: str,
    opacity: float = 0.7,
    show: bool = True,
    as_basemap: bool = False,
) -> folium.raster_layers.ImageOverlay:
    """Add a prepared PNG to Folium at its EPSG:4326 bounds."""
    if not 0 <= opacity <= 1:
        raise RasterProcessingError("Providnost mora biti izmedju 0 i 1.")
    overlay = folium.raster_layers.ImageOverlay(
        image=str(preview.png_path),
        bounds=[list(preview.bounds[0]), list(preview.bounds[1])],
        name=layer_name,
        opacity=opacity,
        interactive=True,
        cross_origin=False,
        zindex=1,
        show=show,
        overlay=not as_basemap,
        control=True,
    )
    overlay.add_to(map_object)
    return overlay


def raster_bounds_wgs84(path: Path | str) -> tuple[float, float, float, float]:
    """Return raster bounds transformed to EPSG:4326."""
    with rasterio.open(path) as dataset:
        if not is_georeferenced(dataset):
            raise RasterProcessingError("Raster nije georeferenciran.")
        return transform_bounds(dataset.crs, "EPSG:4326", *dataset.bounds, densify_pts=21)
