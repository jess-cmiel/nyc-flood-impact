#!/usr/bin/env python3
"""Interactive flood/susceptibility preview map generator."""

from __future__ import annotations

import argparse
import base64
import io
import json
from pathlib import Path
from typing import Any

import folium
import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
from branca.colormap import LinearColormap
from folium.plugins import MarkerCluster
from PIL import Image
from pyproj import Transformer
from rasterio.transform import array_bounds
from rasterio.warp import Resampling, calculate_default_transform, reproject


def _rgba_overlay_from_cog(
    cog_path: Path,
    *,
    dry_threshold: float = 0.05,
    vmin: float = 0.05,
    vmax: float = 3.0,
) -> tuple[str, list[list[float]], LinearColormap]:
    with rasterio.open(cog_path) as src:
        data = src.read(1)
        nodata = src.nodata
        dst_transform, dst_width, dst_height = calculate_default_transform(
            src.crs, "EPSG:4326", src.width, src.height, *src.bounds
        )
        dst = np.full((dst_height, dst_width), np.nan, dtype=np.float32)
        reproject(
            source=data,
            destination=dst,
            src_transform=src.transform,
            src_crs=src.crs,
            src_nodata=nodata,
            dst_transform=dst_transform,
            dst_crs="EPSG:4326",
            dst_nodata=np.nan,
            resampling=Resampling.bilinear,
        )

    cmap = LinearColormap(
        colors=["#4B9CD3", "#6A5ACD", "#7B2CBF", "#B5179E", "#D00000"],
        vmin=vmin,
        vmax=vmax,
    )
    cmap.caption = "Flood depth hmax [m]"

    val = np.clip((dst - vmin) / max(vmax - vmin, 1e-6), 0.0, 1.0)
    rgba = np.zeros((dst.shape[0], dst.shape[1], 4), dtype=np.uint8)
    valid = np.isfinite(dst) & (dst >= dry_threshold)
    if valid.any():
        # Colorize through the branca colormap
        flat = val[valid]
        colors = np.array(
            [
                tuple(int(255 * c) for c in cmap.rgba_floats_tuple(float(x)))
                for x in flat
            ],
            dtype=np.uint8,
        )
        rgba[valid] = colors
        rgba[valid, 3] = 200

    png = io.BytesIO()
    Image.fromarray(rgba, mode="RGBA").save(png, format="PNG")
    png_b64 = base64.b64encode(png.getvalue()).decode("ascii")

    south, west, north, east = array_bounds(
        dst.shape[0], dst.shape[1], dst_transform
    )
    bounds = [[south, west], [north, east]]
    return f"data:image/png;base64,{png_b64}", bounds, cmap


def _tier_color(tier: str) -> str:
    return {
        "dry": "#8d99ae",
        "nuisance": "#2b8cbe",
        "disruptive": "#f39c12",
        "severe": "#d73027",
    }.get(str(tier).lower(), "#8d99ae")


def _load_layer(path: Path | None) -> gpd.GeoDataFrame | None:
    if path is None or not Path(path).exists():
        return None
    gdf = gpd.read_file(path)
    return gdf if not gdf.empty else None


def _derive_tract_metrics(
    tracts: gpd.GeoDataFrame,
    buildings: gpd.GeoDataFrame | None,
) -> gpd.GeoDataFrame:
    out = tracts.copy()
    if out.crs is None:
        out = out.set_crs(4326)
    if "feature_id" not in out.columns:
        out["feature_id"] = np.arange(len(out)).astype(str)
    if "susceptibility_score" not in out.columns:
        out["susceptibility_score"] = out.get("impact_score", 0.0)
    if "RPL_THEMES" not in out.columns:
        out["RPL_THEMES"] = out.get("svi", np.nan)

    out["peak_depth"] = pd.to_numeric(out.get("hmax_m", np.nan), errors="coerce")
    out["flooded_buildings"] = 0
    if buildings is not None and not buildings.empty:
        b = buildings.copy()
        if b.crs != out.crs:
            b = b.to_crs(out.crs)
        b["is_flooded"] = pd.to_numeric(b.get("hmax_m", 0.0), errors="coerce").fillna(0.0) >= 0.05
        joined = gpd.sjoin(
            b[["is_flooded", "hmax_m", "geometry"]],
            out[["feature_id", "geometry"]],
            predicate="intersects",
            how="left",
        )
        counts = (
            joined[joined["is_flooded"]]
            .groupby("feature_id")
            .size()
            .rename("flooded_buildings")
        )
        peaks = (
            joined.groupby("feature_id")["hmax_m"]
            .max()
            .rename("peak_depth")
        )
        out = out.merge(counts, on="feature_id", how="left", suffixes=("", "_joined"))
        out = out.merge(peaks, on="feature_id", how="left", suffixes=("", "_joined"))
        out["flooded_buildings"] = (
            out["flooded_buildings_joined"].fillna(out["flooded_buildings"]).fillna(0).astype(int)
        )
        out["peak_depth"] = out["peak_depth_joined"].fillna(out["peak_depth"])
        for col in ("flooded_buildings_joined", "peak_depth_joined"):
            if col in out.columns:
                out = out.drop(columns=col)
    return out


def create_preview_map(
    *,
    cog_path: Path,
    susceptibility_path: Path,
    buildings_path: Path | None = None,
    subway_path: Path | None = None,
    critical_path: Path | None = None,
    validation_report: Path | None = None,
    fvi_blindspot_path: Path | None = None,
    dep_gi_path: Path | None = None,
    out_html: Path,
) -> Path:
    image_uri, bounds, colormap = _rgba_overlay_from_cog(cog_path)
    center = [(bounds[0][0] + bounds[1][0]) / 2, (bounds[0][1] + bounds[1][1]) / 2]
    m = folium.Map(location=center, zoom_start=12, tiles="OpenStreetMap")

    folium.raster_layers.ImageOverlay(
        image=image_uri,
        bounds=bounds,
        opacity=0.85,
        name="Flood Depth Raster (hmax)",
        interactive=False,
    ).add_to(m)
    colormap.add_to(m)

    tracts = gpd.read_file(susceptibility_path)
    buildings = _load_layer(buildings_path)
    subway = _load_layer(subway_path)
    critical = _load_layer(critical_path)
    tracts = _derive_tract_metrics(tracts, buildings)
    tracts_wgs = tracts.to_crs(4326)

    score_cmap = LinearColormap(
        colors=["#ffffcc", "#fed976", "#fd8d3c", "#e31a1c"], vmin=0.0, vmax=1.0
    )
    score_cmap.caption = "Susceptibility score"

    folium.GeoJson(
        tracts_wgs,
        name="NYC Census Tract Susceptibility",
        style_function=lambda f: {
            "fillColor": score_cmap(
                float(f["properties"].get("susceptibility_score", 0.0) or 0.0)
            ),
            "fillOpacity": 0.45,
            "color": "#555",
            "weight": 0.8,
        },
        tooltip=folium.GeoJsonTooltip(
            fields=["feature_id", "RPL_THEMES", "flooded_buildings", "peak_depth"],
            aliases=["Tract GEOID", "RPL_THEMES", "Flooded buildings", "Peak depth (m)"],
            localize=True,
            sticky=False,
        ),
    ).add_to(m)
    score_cmap.add_to(m)

    def add_asset_markers(gdf: gpd.GeoDataFrame | None, name: str, id_col: str) -> None:
        if gdf is None or gdf.empty:
            return
        g = gdf.to_crs(4326)
        cluster = MarkerCluster(name=name, control=True)
        cluster.add_to(m)
        for _, row in g.iterrows():
            geom = row.geometry
            if geom is None or geom.is_empty:
                continue
            pt = geom if geom.geom_type == "Point" else geom.centroid
            depth = float(row.get("hmax_m", np.nan)) if row.get("hmax_m") is not None else np.nan
            tier = str(row.get("depth_tier", "dry"))
            popup = (
                f"<b>{name}</b><br>"
                f"ID: {row.get(id_col, '')}<br>"
                f"Tier: {tier}<br>"
                f"hmax: {depth:.3f} m"
            )
            folium.CircleMarker(
                location=[pt.y, pt.x],
                radius=5,
                color=_tier_color(tier),
                fill=True,
                fill_color=_tier_color(tier),
                fill_opacity=0.9,
                popup=popup,
            ).add_to(cluster)

    add_asset_markers(subway, "Exposed Subway Entrances", "feature_id")
    add_asset_markers(critical, "Critical Facilities", "feature_id")

    if fvi_blindspot_path and fvi_blindspot_path.exists():
        blind = gpd.read_file(fvi_blindspot_path).to_crs(4326)
        colors = {
            "Coastal + Pluvial Compound Hotspot": "#8e0152",
            "Inland Pluvial Blind-Spot": "#de77ae",
            "Coastal Surge Legacy Zone": "#80cdc1",
            "Low Compound Risk": "#1b7837",
        }
        folium.GeoJson(
            blind,
            name="MOCEJ FVI Blind-Spot Quadrants",
            show=False,
            style_function=lambda f: {
                "fillColor": colors.get(f["properties"].get("blindspot_quadrant"), "#999999"),
                "fillOpacity": 0.35,
                "color": "#333",
                "weight": 0.7,
            },
            tooltip=folium.GeoJsonTooltip(
                fields=["feature_id", "blindspot_quadrant", "surge_fvi", "susceptibility_score"],
                aliases=["Tract GEOID", "Blind-spot quadrant", "Surge FVI", "SFINCS susceptibility"],
                localize=True,
                sticky=False,
            ),
        ).add_to(m)

    if dep_gi_path and dep_gi_path.exists():
        gi = gpd.read_file(dep_gi_path).to_crs(4326)
        group = folium.FeatureGroup(name="DEP Green Infrastructure", show=False)
        for _, row in gi.iterrows():
            geom = row.geometry
            if geom is None or geom.is_empty:
                continue
            pt = geom if geom.geom_type == "Point" else geom.centroid
            popup = (
                f"<b>DEP GI</b><br>"
                f"ID: {row.get('asset_id', '')}<br>"
                f"Type: {row.get('gi_type', '')}<br>"
                f"Status: {row.get('status_norm', row.get('status', ''))}"
            )
            folium.CircleMarker(
                [pt.y, pt.x],
                radius=4,
                color="#2ca25f",
                fill=True,
                fill_color="#2ca25f",
                fill_opacity=0.9,
                popup=popup,
            ).add_to(group)
        group.add_to(m)

    # Add CPU/GPU diagnostics layer when report exists
    if validation_report and validation_report.exists():
        rep = json.loads(validation_report.read_text())
        group = folium.FeatureGroup(name="CPU vs GPU Validation Diffs", show=False)
        transformer = Transformer.from_crs("EPSG:32618", "EPSG:4326", always_xy=True)
        for row in rep.get("timestep_bottlenecks", {}).get("cpu_top", [])[:20]:
            lon, lat = transformer.transform(row["x"], row["y"])
            folium.CircleMarker(
                location=[lat, lon],
                radius=4,
                color="#6a4c93",
                fill=True,
                fill_color="#6a4c93",
                fill_opacity=0.8,
                popup=(
                    f"Face {row['face_index']}<br>"
                    f"Level {row['refinement_level']}<br>"
                    f"avg dt: {row['average_required_timestep_s']:.3f}s<br>"
                    f"% limiting: {row['percentage_limiting_timestep']:.1f}"
                ),
            ).add_to(group)
        group.add_to(m)

    # Tier legend panel
    legend_html = """
    <div style="position: fixed; bottom: 20px; left: 20px; z-index:9999; background: white;
                border:1px solid #bbb; border-radius:4px; padding:10px; font-size:12px;">
      <b>Exposure tiers</b><br>
      <span style="color:#2b8cbe;">●</span> nuisance (0.05–0.15 m)<br>
      <span style="color:#f39c12;">●</span> disruptive (0.15–0.50 m)<br>
      <span style="color:#d73027;">●</span> severe (&gt; 0.50 m)
    </div>
    """
    m.get_root().html.add_child(folium.Element(legend_html))
    folium.LayerControl(collapsed=False).add_to(m)

    out_html.parent.mkdir(parents=True, exist_ok=True)
    m.save(str(out_html))
    return out_html


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="python -m src.viz.map_preview",
        description="Generate interactive flood susceptibility preview map",
    )
    p.add_argument("--cog", type=Path, default=Path("outputs/cpu_baseline/hmax_cog.tif"))
    p.add_argument(
        "--susceptibility",
        type=Path,
        default=Path("outputs/impact/tract_susceptibility_ida_tidesurge_rp10_pluvial.geojson"),
    )
    p.add_argument(
        "--buildings",
        type=Path,
        default=Path("outputs/impact/exposure_buildings_ida_tidesurge_rp10_pluvial.geojson"),
    )
    p.add_argument(
        "--subway",
        type=Path,
        default=Path("outputs/impact/exposure_transit_entrances_ida_tidesurge_rp10_pluvial.geojson"),
    )
    p.add_argument(
        "--critical",
        type=Path,
        default=Path("outputs/impact/exposure_critical_infrastructure_ida_tidesurge_rp10_pluvial.geojson"),
    )
    p.add_argument(
        "--validation-report",
        type=Path,
        default=Path("outputs/validation/validation_report.json"),
    )
    p.add_argument(
        "--out",
        type=Path,
        default=Path("outputs/viz/flood_susceptibility_preview.html"),
    )
    p.add_argument("--fvi-blindspot", type=Path, default=Path("outputs/validation/fvi_blindspot_tracts.gpkg"))
    p.add_argument("--dep-gi", type=Path, default=Path("data/static/nyc_dep_green_infrastructure.gpkg"))
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    out = create_preview_map(
        cog_path=args.cog,
        susceptibility_path=args.susceptibility,
        buildings_path=args.buildings,
        subway_path=args.subway,
        critical_path=args.critical,
        validation_report=args.validation_report,
        fvi_blindspot_path=args.fvi_blindspot,
        dep_gi_path=args.dep_gi,
        out_html=args.out,
    )
    print(json.dumps({"html": str(out)}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
