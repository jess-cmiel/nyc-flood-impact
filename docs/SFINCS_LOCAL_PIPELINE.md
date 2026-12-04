# SFINCS v2.5.0 local pipeline (offline / no Alienware)

End-to-end Python workflow for cloud-native export, CPU↔GPU validation, and NYC
flood susceptibility scoring. Designed to run on a laptop with synthetic fixtures
while the remote GPU workstation is offline.

## Quick start

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -U pip && pip install -e '.[test]'

# Phase 0 — regenerate fixtures (committed copies already under tests/fixtures/)
python tests/fixtures/make_synthetic_sfincs.py
python tests/fixtures/make_synthetic_vectors.py

# Phase 1 — Zarr + COG
PYTHONPATH=. python -m src.export.cloud_native_export --help
PYTHONPATH=. python -m src.export.cloud_native_export \
  --map tests/fixtures/cpu_baseline/sfincs_map.nc \
  --dem tests/fixtures/subgrid_dem.tif \
  --out-dir outputs/cpu_baseline --scenario ida_cpu --validate

# Phase 2 — CPU vs GPU validation
PYTHONPATH=. python -m src.validation.compare_runs \
  --cpu tests/fixtures/cpu_baseline/sfincs_map.nc \
  --gpu tests/fixtures/gpu_candidate/sfincs_map.nc \
  --out-dir outputs/validation

# Phase 3 — susceptibility
PYTHONPATH=. python -m src.impact.nyc_susceptibility \
  --config configs/nyc_scenarios.yaml \
  --scenario ida_tidesurge_rp10_pluvial \
  --hmax-cog outputs/cpu_baseline/hmax_cog.tif \
  --out-dir outputs/impact

# Full e2e
PYTHONPATH=. pytest tests/test_sfincs_pipeline_e2e.py -v
```

## Created modules

| Path | Role |
| --- | --- |
| `tests/fixtures/make_synthetic_sfincs.py` | UGRID quadtree `sfincs_map.nc` + DEM |
| `tests/fixtures/make_synthetic_vectors.py` | Buildings / CI / transit / tracts |
| `src/export/cloud_native_export.py` | Native Zarr + `hmax`/`zsmax` COGs |
| `src/validation/compare_runs.py` | RMSE/MAE/P99, CSI, CFL bottlenecks |
| `src/impact/nyc_susceptibility.py` | Depth tiers + tract susceptibility |
| `configs/nyc_scenarios.yaml` | Compound surge/pluvial/SLR matrix |

## NYC Open Data exposure layers

```bash
make fetch-nyc-exposure-quick   # Lower Manhattan / Gowanus / Red Hook subset
# make fetch-nyc-exposure-full  # citywide (large)
make fetch-nyc-validation       # FVI / 311 / FloodNet empirical layers
```

Stages GeoPackages under `data/exposure/` (gitignored) in `domain_crs`
(`EPSG:2263`). `src.impact.nyc_susceptibility` prefers these over synthetic
fixtures when present. See `scripts/fetch_nyc_exposure.py`.

## Empirical benchmarking + FVI blind-spot analysis

```bash
make empirical-benchmark
```

Writes:

- `outputs/validation/nyc_empirical_benchmark.json`
- `outputs/validation/fvi_blindspot_tracts.gpkg`

This evaluates modeled `hmax` against historical 311/FloodNet point evidence
and classifies tracts into four blind-spot quadrants against MOCEJ FVI.

## DEP GI counterfactual infiltration grids

```bash
make build-infiltration
```

Writes:

- `data/static/nyc_infiltration_baseline_cn.nc`
- `data/static/nyc_infiltration_gi_cn.nc`

These are SFINCS/HydroMT-compatible spatial infiltration grids (`cn_netcdf`)
with AMC scaling and GI-adjusted CN/retention.

## Export refinements (Phase 3)

`src.export.cloud_native_export` now supports:

- `--remove-disconnected-flooding` / `--no-remove-disconnected-flooding`
- `--min-connected-area-m2`
- `--downscale-mode {zsmax_minus_dem,direct_hmax}`

Defaults are loaded from `configs/nyc_scenarios.yaml` under `export_targets`.
Provenance is written into Zarr attrs and COG TIFF tags:
`disconnected_cells_removed`, `downscale_mode`, `min_connected_area_m2`.

## Decision dashboard (Streamlit + PyDeck)

Install app extras, then launch the interactive 3D WebGL dashboard:

```bash
pip install -e '.[test,app]'
make app
# equivalent: streamlit run src/app/dashboard.py
```

The dashboard shows Alienware GPU connectivity, scenario selector (`S01`–`S07`),
executive KPIs (flooded buildings, subway disruption, FVI blind-spots, cascading
outages, Expected Annual Damage), extruded building footprints colored by
`hmax`, and analytical tabs for DEP GI counterfactuals, empirical 311/FloodNet
hit-rates, and CPU↔GPU / CFL bottlenecks. Use **Generate Executive Neighborhood
Brief** to download a Markdown/HTML resilience summary.

## Alienware GPU worker (hybrid Mac → Tailscale dispatcher)

On the Alienware (`100.99.103.37` over Tailscale):

```bash
pip install -e '.[app]'
make worker
# equivalent: python -m compute.remote_worker --host 0.0.0.0 --port 8765
```

Endpoints:

- `GET /health` — CUDA backend, `nvidia-smi` telemetry, disk space
- `POST /jobs/run` — remote `export` / `validation` / `infiltration` / `susceptibility`

On the Mac, `RemoteAlienwareClient` probes Tailscale with a 1.5 s timeout and
automatically falls back to local CPU (`ComputeContext(mode="cpu")`) when the
workstation is offline. The dashboard status badge reflects this.

## Cascading risk & Expected Annual Damage (EAD)

`src/impact/cascading_risk.py` builds a NetworkX dependency graph (substations /
DEP pumps / subway portals → lines → tracts), propagates secondary outages when
asset `hmax` exceeds 0.50 m, and integrates scenario depth–damage curves with
`annual_exceedance_prob` weights (`S01`–`S07` in `configs/nyc_scenarios.yaml`).
GI benefit is the S07 (no GI) vs S06 (with DEP GI) counterfactual.

## TODO hooks (Alienware / NYC Open Data)

When the remote workstation is back online, replace paths in
`configs/nyc_scenarios.yaml` → `data_hooks`:

- `alienware_sfincs_maps.cpu_reference` / `gpu_candidate` → real `sfincs_map.nc`
- Optional: `pip install -e '.[sfincs]'` for `hydromt_sfincs` downscaling (fallback already works)
