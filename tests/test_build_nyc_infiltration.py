from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import geopandas as gpd
import numpy as np
import rasterio
import xarray as xr

ROOT = Path(__file__).resolve().parents[1]


def _run(args: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, *args],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
        env={**dict(__import__("os").environ), "PYTHONPATH": str(ROOT)},
    )


def test_build_nyc_infiltration_outputs(tmp_path):
    # Ensure GI layer exists
    r0 = _run(["scripts/fetch_nyc_exposure.py", "--quick", "--force"])
    assert r0.returncode == 0, r0.stdout + r0.stderr
    gi = ROOT / "data/static/nyc_dep_green_infrastructure.gpkg"
    assert gi.exists() and gi.stat().st_size > 0

    # Build a deterministic GI fixture overlapping the synthetic DEM extent so
    # we can assert CN decreases on GI-intersecting cells.
    with rasterio.open(ROOT / "tests/fixtures/subgrid_dem.tif") as src:
        cx = src.bounds.left + (src.bounds.right - src.bounds.left) * 0.5
        cy = src.bounds.bottom + (src.bounds.top - src.bounds.bottom) * 0.5
        crs = src.crs
    gi_local = tmp_path / "gi_local.gpkg"
    gpd.GeoDataFrame(
        {
            "asset_id": ["GI-LOCAL-1"],
            "gi_type": ["bioswale"],
            "status": ["Constructed"],
            "status_norm": ["Constructed"],
            "geometry": gpd.points_from_xy([cx], [cy], crs=crs),
        },
        crs=crs,
    ).to_file(gi_local, layer="dep_green_infrastructure", driver="GPKG")

    base_nc = tmp_path / "nyc_infiltration_baseline_cn.nc"
    gi_nc = tmp_path / "nyc_infiltration_gi_cn.nc"
    r1 = _run(
        [
            "-m",
            "src.preprocessing.build_nyc_infiltration",
            "--dem",
            "tests/fixtures/subgrid_dem.tif",
            "--gi",
            str(gi_local),
            "--out-baseline",
            str(base_nc),
            "--out-gi",
            str(gi_nc),
            "--amc",
            "AMC_II",
        ]
    )
    assert r1.returncode == 0, r1.stdout + r1.stderr
    assert base_nc.exists() and gi_nc.exists()

    ds_base = xr.open_dataset(base_nc)
    ds_gi = xr.open_dataset(gi_nc)
    assert {"cn", "smax_mm", "dem"}.issubset(ds_base.variables)
    assert {"cn", "smax_mm", "gi_storage_mm"}.issubset(ds_gi.variables)

    cn_base = ds_base["cn"].values
    cn_gi = ds_gi["cn"].values
    valid_base = np.isfinite(cn_base)
    valid_gi = np.isfinite(cn_gi)
    assert np.nanmin(cn_base[valid_base]) >= 30.0
    assert np.nanmax(cn_base[valid_base]) <= 98.0
    assert np.nanmin(cn_gi[valid_gi]) >= 30.0
    assert np.nanmax(cn_gi[valid_gi]) <= 98.0

    gi_cells = np.isfinite(ds_gi["gi_storage_mm"].values) & (ds_gi["gi_storage_mm"].values > 0)
    if gi_cells.any():
        assert float(np.nanmean(cn_gi[gi_cells])) < float(np.nanmean(cn_base[gi_cells]))

    # AMC_III should reduce storage relative to AMC_II
    gi_nc_amc3 = tmp_path / "nyc_infiltration_gi_amc3.nc"
    r2 = _run(
        [
            "-m",
            "src.preprocessing.build_nyc_infiltration",
            "--dem",
            "tests/fixtures/subgrid_dem.tif",
            "--gi",
            str(gi_local),
            "--out-baseline",
            str(tmp_path / "tmp_base_amc3.nc"),
            "--out-gi",
            str(gi_nc_amc3),
            "--amc",
            "AMC_III",
        ]
    )
    assert r2.returncode == 0, r2.stdout + r2.stderr
    ds_gi_amc3 = xr.open_dataset(gi_nc_amc3)
    assert float(np.nanmean(ds_gi_amc3["smax_mm"].values)) < float(np.nanmean(ds_gi["smax_mm"].values))

    ds_base.close()
    ds_gi.close()
    ds_gi_amc3.close()
