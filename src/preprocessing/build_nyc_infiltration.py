#!/usr/bin/env python3
"""Build NYC baseline and GI-enhanced infiltration grids for SFINCS v2.5.0."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
import xarray as xr
from rasterio.features import rasterize


AMC_FACTORS = {
    "AMC_I": 1.2,   # drier -> higher storage
    "AMC_II": 1.0,  # baseline
    "AMC_III": 0.75,  # wetter -> lower storage
}

GI_CN_DELTA_DEFAULT = {
    "bioswale": 8.0,
    "rain garden": 9.0,
    "green roof": 6.0,
    "permeable pavement": 7.0,
    "subsurface detention": 5.0,
}


def _infer_practice_type(text: str) -> str:
    t = (text or "").lower()
    if "bioswale" in t:
        return "bioswale"
    if "rain" in t and "garden" in t:
        return "rain garden"
    if "roof" in t:
        return "green roof"
    if "permeable" in t:
        return "permeable pavement"
    if "detention" in t or "subsurface" in t:
        return "subsurface detention"
    return "bioswale"


def _smax_from_cn(cn: np.ndarray) -> np.ndarray:
    # SCS retention S(mm) = 25400/CN - 254
    return (25400.0 / np.maximum(cn, 1e-6)) - 254.0


def _baseline_cn_from_dem(dem: np.ndarray) -> np.ndarray:
    # Lightweight synthetic CN baseline from normalized elevation proxy:
    # lower areas (floodplains) slightly more impervious -> higher CN.
    d = dem.astype(np.float32)
    finite = np.isfinite(d)
    lo = np.nanpercentile(d[finite], 5) if finite.any() else 0.0
    hi = np.nanpercentile(d[finite], 95) if finite.any() else 1.0
    norm = np.clip((d - lo) / max(hi - lo, 1e-6), 0.0, 1.0)
    cn = 82.0 - 18.0 * norm  # roughly 64..82
    return np.clip(cn, 30.0, 98.0)


def _rasterize_gi(gi: gpd.GeoDataFrame, profile: dict) -> dict[str, np.ndarray]:
    height = profile["height"]
    width = profile["width"]
    transform = profile["transform"]
    arrays: dict[str, np.ndarray] = {}
    if gi.empty:
        return arrays
    for practice, part in gi.groupby("practice_norm"):
        geoms = [(g, 1) for g in part.geometry if g is not None and not g.is_empty]
        if not geoms:
            continue
        arr = rasterize(
            geoms,
            out_shape=(height, width),
            transform=transform,
            fill=0,
            dtype="uint8",
            all_touched=True,
        )
        arrays[practice] = arr
    return arrays


def build_infiltration_grids(
    *,
    dem_path: Path,
    gi_path: Path,
    out_baseline: Path,
    out_gi: Path,
    amc: str = "AMC_II",
    gi_storage_mm: float = 12.0,
    gi_delta_cn: dict[str, float] | None = None,
) -> dict[str, Any]:
    with rasterio.open(dem_path) as src:
        dem = src.read(1).astype(np.float32)
        profile = {
            "height": src.height,
            "width": src.width,
            "transform": src.transform,
            "crs": src.crs,
            "nodata": src.nodata,
        }
    nodata = profile["nodata"]
    valid = np.isfinite(dem)
    if nodata is not None:
        valid &= dem != nodata

    cn_base = _baseline_cn_from_dem(dem)
    cn_base = np.where(valid, cn_base, np.nan)
    smax_base = _smax_from_cn(cn_base)
    amc_factor = AMC_FACTORS.get(amc, AMC_FACTORS["AMC_II"])
    smax_base_amc = smax_base * amc_factor

    gi = gpd.read_file(gi_path) if gi_path.exists() else gpd.GeoDataFrame(geometry=[], crs=profile["crs"])
    if not gi.empty and gi.crs != profile["crs"]:
        gi = gi.to_crs(profile["crs"])
    if not gi.empty:
        gi = gi.copy()
        gi["practice_norm"] = gi.get("gi_type", gi.get("practice_type", "")).astype(str).map(_infer_practice_type)
        status = gi.get("status_norm", gi.get("status", pd.Series(index=gi.index, dtype=str))).astype(str)
        gi = gi[status.str.lower().str.contains("construct")].copy()

    delta_lookup = dict(GI_CN_DELTA_DEFAULT)
    if gi_delta_cn:
        delta_lookup.update({k.lower(): float(v) for k, v in gi_delta_cn.items()})

    cn_gi = cn_base.copy()
    gi_storage = np.zeros_like(cn_base, dtype=np.float32)

    if not gi.empty:
        mask_by_practice = _rasterize_gi(gi, profile)
        for practice, mask in mask_by_practice.items():
            delta = float(delta_lookup.get(practice.lower(), 6.0))
            ix = mask > 0
            cn_gi[ix] = cn_gi[ix] - delta
            gi_storage[ix] = np.maximum(gi_storage[ix], gi_storage_mm)

    cn_gi = np.clip(cn_gi, 30.0, 98.0)
    cn_gi = np.where(valid, cn_gi, np.nan)
    smax_gi = _smax_from_cn(cn_gi) + gi_storage
    smax_gi_amc = smax_gi * amc_factor

    y = np.arange(profile["height"])
    x = np.arange(profile["width"])
    attrs = {
        "Conventions": "CF-1.8",
        "title": "NYC infiltration grid for SFINCS v2.5.0",
        "grid_mapping": "crs",
        "amc_class": amc,
    }
    crs_var = xr.DataArray(0, attrs={"spatial_ref": str(profile["crs"])})
    ds_base = xr.Dataset(
        data_vars={
            "cn": (("y", "x"), cn_base.astype(np.float32), {"long_name": "Curve Number", "units": "1"}),
            "smax_mm": (("y", "x"), smax_base_amc.astype(np.float32), {"long_name": "Max retention storage", "units": "mm"}),
            "dem": (("y", "x"), dem.astype(np.float32), {"units": "m"}),
            "crs": crs_var,
        },
        coords={"y": y, "x": x},
        attrs=attrs,
    )
    ds_gi = xr.Dataset(
        data_vars={
            "cn": (("y", "x"), cn_gi.astype(np.float32), {"long_name": "Curve Number (GI adjusted)", "units": "1"}),
            "smax_mm": (("y", "x"), smax_gi_amc.astype(np.float32), {"long_name": "Max retention storage (GI adjusted)", "units": "mm"}),
            "gi_storage_mm": (("y", "x"), gi_storage.astype(np.float32), {"units": "mm"}),
            "dem": (("y", "x"), dem.astype(np.float32), {"units": "m"}),
            "crs": crs_var,
        },
        coords={"y": y, "x": x},
        attrs=attrs | {"gi_practices_applied": int(np.count_nonzero(gi_storage > 0))},
    )

    out_baseline.parent.mkdir(parents=True, exist_ok=True)
    out_gi.parent.mkdir(parents=True, exist_ok=True)
    ds_base.to_netcdf(out_baseline)
    ds_gi.to_netcdf(out_gi)

    return {
        "baseline_nc": str(out_baseline),
        "gi_nc": str(out_gi),
        "amc": amc,
        "n_gi_cells": int(np.count_nonzero(np.isfinite(gi_storage) & (gi_storage > 0))),
    }


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--dem", type=Path, default=Path("tests/fixtures/subgrid_dem.tif"))
    p.add_argument("--gi", type=Path, default=Path("data/static/nyc_dep_green_infrastructure.gpkg"))
    p.add_argument("--out-baseline", type=Path, default=Path("data/static/nyc_infiltration_baseline_cn.nc"))
    p.add_argument("--out-gi", type=Path, default=Path("data/static/nyc_infiltration_gi_cn.nc"))
    p.add_argument("--amc", choices=["AMC_I", "AMC_II", "AMC_III"], default="AMC_II")
    p.add_argument("--gi-storage-mm", type=float, default=12.0)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    out = build_infiltration_grids(
        dem_path=args.dem,
        gi_path=args.gi,
        out_baseline=args.out_baseline,
        out_gi=args.out_gi,
        amc=args.amc,
        gi_storage_mm=args.gi_storage_mm,
    )
    print(json.dumps(out, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
