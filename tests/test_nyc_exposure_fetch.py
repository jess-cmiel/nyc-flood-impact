"""Validate staged NYC Open Data exposure GeoPackages + susceptibility wiring."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import geopandas as gpd
import numpy as np
import pytest
import rasterio
import yaml
from rasterio.transform import from_origin

ROOT = Path(__file__).resolve().parents[1]
EXPOSURE_DIR = ROOT / "data" / "exposure"
CONFIG = ROOT / "configs" / "nyc_scenarios.yaml"
QUICK_BBOX = (-74.025, 40.665, -73.970, 40.735)

GPKG_FILES = {
    "buildings": EXPOSURE_DIR / "nyc_building_footprints.gpkg",
    "subway": EXPOSURE_DIR / "mta_subway_entrances.gpkg",
    "critical": EXPOSURE_DIR / "nyc_critical_facilities.gpkg",
    "svi": EXPOSURE_DIR / "nyc_census_tracts_svi.gpkg",
}


def _domain_crs() -> str:
    cfg = yaml.safe_load(CONFIG.read_text())
    return str(cfg.get("domain_crs") or "EPSG:2263")


@pytest.fixture(scope="module")
def exposure_layers():
    """Ensure quick NYC exposure layers exist (fetch once if missing)."""
    missing = [p for p in GPKG_FILES.values() if not p.exists() or p.stat().st_size == 0]
    if missing:
        cmd = [
            sys.executable,
            str(ROOT / "scripts" / "fetch_nyc_exposure.py"),
            "--quick",
            "--force",
        ]
        proc = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, check=False)
        assert proc.returncode == 0, proc.stdout + "\n" + proc.stderr
    for path in GPKG_FILES.values():
        assert path.exists() and path.stat().st_size > 0, path
    return {k: gpd.read_file(v) for k, v in GPKG_FILES.items()}


def test_gpkg_crs_and_valid_geometries(exposure_layers):
    domain = _domain_crs()
    epsg = int(domain.split(":")[-1])
    for name, gdf in exposure_layers.items():
        assert not gdf.empty, name
        assert gdf.crs is not None and gdf.crs.to_epsg() == epsg, (name, gdf.crs)
        assert gdf.geometry.notna().all(), name
        assert (~gdf.geometry.is_empty).all(), name
        # Allow a tiny fraction of invalids after make_valid edge cases
        valid_frac = float(gdf.geometry.is_valid.mean())
        assert valid_frac >= 0.99, (name, valid_frac)


def test_required_columns_and_identifiers(exposure_layers):
    buildings = exposure_layers["buildings"]
    assert {"building_id", "bin", "geometry"}.issubset(buildings.columns)
    assert buildings["bin"].notna().all()
    assert (buildings["bin"].astype(str).str.len() > 0).all()

    subway = exposure_layers["subway"]
    assert {"entrance_id", "station", "line", "geometry"}.issubset(subway.columns)
    assert subway["entrance_id"].notna().all()
    assert subway["station"].notna().all()

    critical = exposure_layers["critical"]
    assert {"facility_id", "name", "type", "geometry"}.issubset(critical.columns)
    assert critical["facility_id"].notna().all()

    svi = exposure_layers["svi"]
    assert {"GEOID", "svi", "RPL_THEMES", "geometry"}.issubset(svi.columns)
    assert svi["GEOID"].notna().all()
    rpl = svi["RPL_THEMES"].astype(float)
    assert rpl.notna().all()
    assert ((rpl >= 0.0) & (rpl <= 1.0)).all()
    assert np.allclose(svi["svi"].astype(float), rpl)


def test_config_points_at_staged_gpkg():
    cfg = yaml.safe_load(CONFIG.read_text())
    open_data = cfg["data_hooks"]["nyc_open_data"]
    assert open_data["buildings"].endswith("nyc_building_footprints.gpkg")
    assert open_data["subway_entrances"].endswith("mta_subway_entrances.gpkg")
    assert open_data["critical_infrastructure"].endswith("nyc_critical_facilities.gpkg")
    assert open_data["census_svi"].endswith("nyc_census_tracts_svi.gpkg")
    # Synthetic fallback still documented
    assert "local_fixtures" in cfg["data_hooks"]


def _write_lower_manhattan_hmax_cog(path: Path) -> Path:
    """Synthetic hmax COG in EPSG:2263 covering the quick exposure bbox."""
    import geopandas as gpd
    from shapely.geometry import box

    minx, miny, maxx, maxy = QUICK_BBOX
    frame = gpd.GeoDataFrame(geometry=[box(minx, miny, maxx, maxy)], crs="EPSG:4326").to_crs(2263)
    minx2263, miny2263, maxx2263, maxy2263 = frame.total_bounds
    res = 50.0  # feet (EPSG:2263)
    width = max(8, int(np.ceil((maxx2263 - minx2263) / res)))
    height = max(8, int(np.ceil((maxy2263 - miny2263) / res)))
    # Coastal-ish gradient: deeper toward southwest waterfront
    xs = np.linspace(0, 1, width)
    ys = np.linspace(0, 1, height)
    xx, yy = np.meshgrid(xs, ys)
    data = (0.8 + 1.2 * (1 - xx) * (1 - yy)).astype(np.float32)
    transform = from_origin(minx2263, maxy2263, res, res)
    path.parent.mkdir(parents=True, exist_ok=True)
    profile = {
        "driver": "GTiff",
        "height": height,
        "width": width,
        "count": 1,
        "dtype": "float32",
        "crs": "EPSG:2263",
        "transform": transform,
        "nodata": -9999.0,
        "compress": "deflate",
    }
    with rasterio.open(path, "w", **profile) as dst:
        dst.write(data, 1)
    return path


def test_susceptibility_with_real_nyc_layers(exposure_layers, tmp_path):
    from impact.nyc_susceptibility import run_susceptibility, resolve_vector_paths, load_scenario_config

    cog = _write_lower_manhattan_hmax_cog(tmp_path / "hmax_lower_manhattan.tif")
    cfg = load_scenario_config(CONFIG)
    paths = resolve_vector_paths(cfg, root=ROOT)
    assert paths["buildings"].resolve() == GPKG_FILES["buildings"].resolve()
    assert paths["census_tracts"].resolve() == GPKG_FILES["svi"].resolve()

    out = run_susceptibility(
        CONFIG,
        "ida_tidesurge_rp10_pluvial",
        cog,
        tmp_path / "impact_real",
        vector_paths=paths,
    )
    summary = json.loads(Path(out["summary_json"]).read_text())
    assert summary["n_tracts"] > 0
    assert summary["mean_susceptibility"] > 0.0
    assert summary["max_susceptibility"] > 0.0
    # At least some exposures classified as wet
    wetish = sum(
        summary["tier_counts"][layer].get("nuisance", 0)
        + summary["tier_counts"][layer].get("disruptive", 0)
        + summary["tier_counts"][layer].get("severe", 0)
        for layer in summary["tier_counts"]
    )
    assert wetish > 0
