"""End-to-end integration test: Phases 0 → 1 → 2 → 3."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest
import rasterio
import xarray as xr

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"
CONFIG = ROOT / "configs" / "nyc_scenarios.yaml"


def _run(args: list[str], cwd: Path = ROOT) -> subprocess.CompletedProcess:
    env_python = sys.executable
    return subprocess.run(
        [env_python, *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        check=False,
        env={**dict(**{k: v for k, v in __import__("os").environ.items()}), "PYTHONPATH": str(ROOT)},
    )


@pytest.fixture(scope="module")
def phase0_fixtures(tmp_path_factory):
    """Regenerate fixtures into a temp dir so the test is self-contained."""
    out = tmp_path_factory.mktemp("sfincs_fixtures")
    # Generate maps + DEM
    r = _run([str(FIXTURES / "make_synthetic_sfincs.py"), "--out-root", str(out)])
    assert r.returncode == 0, r.stderr
    # Generate vectors
    vec = out / "vectors"
    r2 = _run([str(FIXTURES / "make_synthetic_vectors.py"), "--out-dir", str(vec)])
    assert r2.returncode == 0, r2.stderr
    manifest = json.loads((out / "fixture_manifest.json").read_text())
    assert manifest["n_faces"] > 0
    assert (out / "cpu_baseline" / "sfincs_map.nc").exists()
    assert (out / "gpu_candidate" / "sfincs_map.nc").exists()
    assert (out / "subgrid_dem.tif").exists()
    assert (vec / "buildings.geojson").exists()
    return out


def test_phase0_ugrid_schema(phase0_fixtures):
    path = phase0_fixtures / "cpu_baseline" / "sfincs_map.nc"
    ds = xr.open_dataset(path)
    for var in (
        "mesh2d_face_x",
        "mesh2d_face_y",
        "zsmax",
        "hmax",
        "uv",
        "average_required_timestep",
        "percentage_limiting_timestep",
    ):
        assert var in ds
    assert "mesh2d_nFaces" in ds.dims
    assert ds.attrs.get("sfincs_version") == "2.5.0"
    ds.close()

    with rasterio.open(phase0_fixtures / "subgrid_dem.tif") as src:
        assert src.crs.to_epsg() == 32618


def test_phase1_cloud_native_export(phase0_fixtures, tmp_path):
    out = tmp_path / "export_cpu"
    r = _run(
        [
            "-m",
            "src.export.cloud_native_export",
            "--map",
            str(phase0_fixtures / "cpu_baseline" / "sfincs_map.nc"),
            "--dem",
            str(phase0_fixtures / "subgrid_dem.tif"),
            "--out-dir",
            str(out),
            "--scenario",
            "e2e_cpu",
            "--validate",
        ]
    )
    assert r.returncode == 0, r.stdout + r.stderr
    assert (out / "sfincs_quadtree.zarr").exists()
    assert (out / "hmax_cog.tif").exists()
    assert (out / "zsmax_cog.tif").exists()

    ds = xr.open_zarr(out / "sfincs_quadtree.zarr")
    assert "scenario" in ds.dims
    assert "hmax" in ds
    assert "proj:epsg" in ds.attrs
    ds.close()

    # Append second scenario into same store
    out_gpu = tmp_path / "export_gpu"
    r2 = _run(
        [
            "-m",
            "src.export.cloud_native_export",
            "--map",
            str(phase0_fixtures / "gpu_candidate" / "sfincs_map.nc"),
            "--dem",
            str(phase0_fixtures / "subgrid_dem.tif"),
            "--out-dir",
            str(out_gpu),
            "--scenario",
            "e2e_gpu",
            "--validate",
        ]
    )
    assert r2.returncode == 0, r2.stdout + r2.stderr


def test_phase2_compare_runs(phase0_fixtures, tmp_path):
    out = tmp_path / "validation"
    r = _run(
        [
            "-m",
            "src.validation.compare_runs",
            "--cpu",
            str(phase0_fixtures / "cpu_baseline" / "sfincs_map.nc"),
            "--gpu",
            str(phase0_fixtures / "gpu_candidate" / "sfincs_map.nc"),
            "--out-dir",
            str(out),
        ]
    )
    assert r.returncode == 0, r.stdout + r.stderr
    report = json.loads((out / "validation_report.json").read_text())
    assert len(report["spatial_metrics"]) == 3
    assert "0.1m" in report["wet_area_scores"]
    assert "0.3m" in report["wet_area_scores"]
    assert len(report["timestep_bottlenecks"]["cpu_top"]) == 20
    assert (out / "validation_summary.md").exists()
    assert (out / "validation_diff.png").exists()


def test_phase3_susceptibility(phase0_fixtures, tmp_path):
    # Export COG first
    export_dir = tmp_path / "export"
    r = _run(
        [
            "-m",
            "src.export.cloud_native_export",
            "--map",
            str(phase0_fixtures / "cpu_baseline" / "sfincs_map.nc"),
            "--dem",
            str(phase0_fixtures / "subgrid_dem.tif"),
            "--out-dir",
            str(export_dir),
            "--scenario",
            "e2e_cpu",
        ]
    )
    assert r.returncode == 0, r.stdout + r.stderr

    # Point config fixtures at temp vectors via a patched config
    import yaml

    cfg = yaml.safe_load(CONFIG.read_text())
    vec = phase0_fixtures / "vectors"
    # Force synthetic fixtures for this e2e path (ignore any local NYC Open Data cache).
    cfg["data_hooks"]["nyc_open_data"] = {}
    cfg["data_hooks"]["local_fixtures"].update(
        {
            "dem": str(phase0_fixtures / "subgrid_dem.tif"),
            "buildings": str(vec / "buildings.geojson"),
            "critical_infrastructure": str(vec / "critical_infrastructure.geojson"),
            "transit_entrances": str(vec / "transit_entrances.geojson"),
            "census_tracts": str(vec / "census_tracts.geojson"),
        }
    )
    cfg_path = tmp_path / "nyc_scenarios.yaml"
    cfg_path.write_text(yaml.safe_dump(cfg))

    impact_dir = tmp_path / "impact"
    r2 = _run(
        [
            "-m",
            "src.impact.nyc_susceptibility",
            "--config",
            str(cfg_path),
            "--scenario",
            "ida_tidesurge_rp10_pluvial",
            "--hmax-cog",
            str(export_dir / "hmax_cog.tif"),
            "--out-dir",
            str(impact_dir),
        ]
    )
    assert r2.returncode == 0, r2.stdout + r2.stderr
    summary = json.loads((impact_dir / "impact_summary_ida_tidesurge_rp10_pluvial.json").read_text())
    assert summary["n_tracts"] == 9
    assert 0.0 <= summary["mean_susceptibility"] <= 1.0
    assert (impact_dir / "tract_susceptibility_ida_tidesurge_rp10_pluvial.geojson").exists()


def test_phases_0_to_3_sequential(phase0_fixtures, tmp_path):
    """Single sequential chain matching the user workflow."""
    work = tmp_path / "pipeline"
    work.mkdir()

    # Phase 1
    cpu_out = work / "cpu"
    assert (
        _run(
            [
                "-m",
                "src.export.cloud_native_export",
                "--map",
                str(phase0_fixtures / "cpu_baseline" / "sfincs_map.nc"),
                "--dem",
                str(phase0_fixtures / "subgrid_dem.tif"),
                "--out-dir",
                str(cpu_out),
                "--scenario",
                "cpu",
                "--validate",
            ]
        ).returncode
        == 0
    )

    # Phase 2
    val_out = work / "validation"
    assert (
        _run(
            [
                "-m",
                "src.validation.compare_runs",
                "--cpu",
                str(phase0_fixtures / "cpu_baseline" / "sfincs_map.nc"),
                "--gpu",
                str(phase0_fixtures / "gpu_candidate" / "sfincs_map.nc"),
                "--out-dir",
                str(val_out),
            ]
        ).returncode
        == 0
    )

    # Phase 3
    import yaml

    cfg = yaml.safe_load(CONFIG.read_text())
    vec = phase0_fixtures / "vectors"
    cfg["data_hooks"]["nyc_open_data"] = {}
    cfg["data_hooks"]["local_fixtures"].update(
        {
            "buildings": str(vec / "buildings.geojson"),
            "critical_infrastructure": str(vec / "critical_infrastructure.geojson"),
            "transit_entrances": str(vec / "transit_entrances.geojson"),
            "census_tracts": str(vec / "census_tracts.geojson"),
        }
    )
    cfg_path = work / "cfg.yaml"
    cfg_path.write_text(yaml.safe_dump(cfg))
    impact_out = work / "impact"
    r = _run(
        [
            "-m",
            "src.impact.nyc_susceptibility",
            "--config",
            str(cfg_path),
            "--scenario",
            "ida_tidesurge_rp10_pluvial",
            "--hmax-cog",
            str(cpu_out / "hmax_cog.tif"),
            "--out-dir",
            str(impact_out),
        ]
    )
    assert r.returncode == 0, r.stdout + r.stderr
    assert (impact_out / "impact_summary_ida_tidesurge_rp10_pluvial.json").exists()
