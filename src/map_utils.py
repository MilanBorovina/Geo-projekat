"""Folium map construction, styling, legends and bounded layer rendering."""

from __future__ import annotations

from dataclasses import dataclass
from html import escape
import json
from typing import Any, Sequence

from branca.element import MacroElement, Template
from branca.colormap import linear
import folium
from folium.plugins import MarkerCluster
import geopandas as gpd
import pandas as pd


DEFAULT_COLORS = (
    "#246BCE", "#159D82", "#D68C32", "#B5483A", "#7B5CB8",
    "#2E8B57", "#C45A9A", "#65717E", "#A66D1F", "#008C95",
)


@dataclass(frozen=True)
class LayerStyle:
    """User-controlled visual options for one vector layer."""

    color: str = "#246BCE"
    weight: float = 3.0
    opacity: float = 0.8
    fill_opacity: float = 0.35
    marker_radius: float = 6.0
    color_column: str | None = None
    tooltip_fields: tuple[str, ...] = ()
    numeric_bins: int = 5
    cluster_points: bool = False


def create_base_map(
    center: tuple[float, float] = (44.2, 20.8),
    zoom_start: int = 7,
) -> folium.Map:
    """Create a map with an explicit OpenStreetMap base layer."""
    return folium.Map(
        location=list(center),
        zoom_start=zoom_start,
        tiles=None,
        control_scale=True,
        prefer_canvas=True,
    )


def add_osm_basemap(map_object: folium.Map) -> None:
    """Add the required OpenStreetMap tile layer."""
    folium.TileLayer(
        tiles="OpenStreetMap",
        name="OpenStreetMap",
        overlay=False,
        control=True,
        show=True,
    ).add_to(map_object)


def _geometry_family(frame: gpd.GeoDataFrame) -> str:
    types = frame.geometry.dropna().geom_type.unique().tolist()
    if any("Point" in geometry_type for geometry_type in types):
        return "point"
    if any("Line" in geometry_type for geometry_type in types):
        return "line"
    return "polygon"


def _json_value(value: Any) -> Any:
    if value is None or value is pd.NA:
        return None
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        return str(value)
    if isinstance(value, (pd.Timestamp,)):
        return value.isoformat()
    if hasattr(value, "item"):
        value = value.item()
    if isinstance(value, (str, int, float, bool)):
        return value
    return str(value)


def _prepare_colors(
    frame: gpd.GeoDataFrame,
    style: LayerStyle,
) -> tuple[gpd.GeoDataFrame, dict[str, str] | None, Any | None]:
    prepared = frame.copy()
    if not style.color_column or style.color_column not in prepared.columns:
        prepared["_map_color"] = style.color
        return prepared, None, None

    series = prepared[style.color_column]
    if pd.api.types.is_numeric_dtype(series):
        numeric = pd.to_numeric(series, errors="coerce")
        valid = numeric.dropna()
        if valid.empty or valid.min() == valid.max():
            prepared["_map_color"] = style.color
            return prepared, None, None
        colormap = linear.YlOrRd_09.scale(float(valid.min()), float(valid.max()))
        try:
            classes = pd.cut(
                numeric, bins=max(2, style.numeric_bins), duplicates="drop"
            )
            labels = classes.astype(str)
            intervals = [interval for interval in classes.cat.categories]
            mapping = {
                str(interval): colormap(float(interval.mid)) for interval in intervals
            }
            mapping["Nema vrednosti"] = style.color
            prepared["_map_class"] = labels.where(numeric.notna(), "Nema vrednosti")
            prepared["_map_color"] = prepared["_map_class"].map(mapping)
        except ValueError:
            mapping = {"jedna klasa": style.color}
            prepared["_map_class"] = "jedna klasa"
            prepared["_map_color"] = style.color
        return prepared, mapping, None

    categories = series.fillna("Nema vrednosti").astype(str)
    unique = sorted(categories.unique().tolist())
    mapping = {
        category: DEFAULT_COLORS[index % len(DEFAULT_COLORS)]
        for index, category in enumerate(unique)
    }
    prepared["_map_color"] = categories.map(mapping)
    prepared["_map_class"] = categories
    return prepared, mapping, None


def _add_categorical_legend(
    map_object: folium.Map,
    title: str,
    mapping: dict[str, str],
) -> None:
    items = "".join(
        f'<div><span style="display:inline-block;width:12px;height:12px;'
        f'background:{color};margin-right:6px"></span>{escape(label)}</div>'
        for label, color in list(mapping.items())[:20]
    )
    legend_index = getattr(map_object, "_flood_legend_count", 0)
    setattr(map_object, "_flood_legend_count", legend_index + 1)
    bottom = 28 + legend_index * 32
    template = Template(
        """
        {% macro html(this, kwargs) %}
        <div style="position:fixed;bottom:{{this.bottom}}px;right:12px;z-index:9999;
                    background:white;border:1px solid #777;padding:8px 10px;
                    font-size:12px;max-height:220px;overflow:auto">
          <strong>{{this.title}}</strong>{{this.items|safe}}
        </div>
        {% endmacro %}
        """
    )
    legend = MacroElement()
    legend._template = template
    legend.title = escape(title)
    legend.items = items
    legend.bottom = bottom
    map_object.get_root().add_child(legend)


def _tooltip_html(row: pd.Series, fields: Sequence[str]) -> str:
    lines = []
    for field in fields:
        if field in row:
            lines.append(f"<strong>{escape(field)}</strong>: {escape(str(row[field]))}")
    return "<br>".join(lines)


def add_geodataframe_layer(
    map_object: folium.Map,
    frame: gpd.GeoDataFrame,
    layer_name: str,
    *,
    style: LayerStyle | None = None,
    show: bool = True,
    max_features: int = 10_000,
) -> dict[str, Any]:
    """Add a bounded GeoDataFrame as a styled, toggleable Folium layer."""
    style = style or LayerStyle()
    if frame.empty:
        return {"layer": layer_name, "rendered": 0, "truncated": False, "bounds": None}
    if frame.crs is None:
        raise ValueError(f"Sloj {layer_name} nema CRS.")
    if max_features <= 0:
        raise ValueError("max_features mora biti vece od nule.")
    source_count = len(frame)
    bounded = frame.to_crs(epsg=4326).iloc[:max_features].copy()
    bounded = bounded[~bounded.geometry.isna() & ~bounded.geometry.is_empty].copy()
    prepared, category_mapping, numeric_colormap = _prepare_colors(bounded, style)
    family = _geometry_family(prepared)
    feature_group = folium.FeatureGroup(name=layer_name, show=show, overlay=True)

    if family == "point":
        point_frame = prepared.explode(index_parts=False, ignore_index=True)
        container: Any = feature_group
        if style.cluster_points or len(point_frame) > 500:
            container = MarkerCluster(name=f"{layer_name} klaster").add_to(feature_group)
        for _, row in point_frame.iterrows():
            geometry = row[point_frame.geometry.name]
            if geometry.geom_type != "Point":
                continue
            tooltip = _tooltip_html(row, style.tooltip_fields)
            folium.CircleMarker(
                location=[geometry.y, geometry.x],
                radius=style.marker_radius,
                color=row["_map_color"],
                fill=True,
                fill_color=row["_map_color"],
                fill_opacity=style.fill_opacity,
                opacity=style.opacity,
                weight=max(1, style.weight / 2),
                tooltip=folium.Tooltip(tooltip) if tooltip else None,
            ).add_to(container)
    else:
        tooltip_fields = [
            field for field in style.tooltip_fields if field in prepared.columns
        ]
        safe = prepared.copy()
        for column in safe.columns:
            if column != safe.geometry.name:
                safe[column] = safe[column].map(_json_value)
        geojson = json.loads(safe.to_json(drop_id=True))
        folium.GeoJson(
            geojson,
            name=layer_name,
            style_function=lambda feature: {
                "color": feature["properties"].get("_map_color", style.color),
                "weight": style.weight,
                "opacity": style.opacity,
                "fillColor": feature["properties"].get("_map_color", style.color),
                "fillOpacity": style.fill_opacity,
            },
            tooltip=folium.GeoJsonTooltip(fields=tooltip_fields) if tooltip_fields else None,
            show=show,
        ).add_to(feature_group)

    feature_group.add_to(map_object)
    if category_mapping:
        _add_categorical_legend(map_object, style.color_column or layer_name, category_mapping)
    if numeric_colormap:
        numeric_colormap.add_to(map_object)
    bounds = prepared.total_bounds.tolist()
    return {
        "layer": layer_name,
        "rendered": len(prepared),
        "truncated": source_count > max_features,
        "bounds": bounds,
    }


def fit_map_to_bounds(map_object: folium.Map, bounds: Sequence[float] | None) -> None:
    """Fit a Folium map to [minx, miny, maxx, maxy] bounds."""
    if bounds and len(bounds) == 4:
        min_x, min_y, max_x, max_y = bounds
        map_object.fit_bounds([[min_y, min_x], [max_y, max_x]])


def add_layer_control(map_object: folium.Map) -> None:
    """Add a collapsed layer toggle control after all layers are present."""
    folium.LayerControl(collapsed=False, position="topright").add_to(map_object)
