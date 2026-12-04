PYTHON ?= python3
VENV ?= .venv
ACTIVATE = . $(VENV)/bin/activate
export PYTHONPATH := .

help:
	@echo "Available targets: setup, install, demo, fixtures, sfincs-pipeline,"
	@echo "  fetch-nyc-exposure-quick, fetch-nyc-exposure-full, fetch-nyc-validation,"
	@echo "  build-infiltration, empirical-benchmark, preview-map, app, worker, test, clean"

setup:
	$(PYTHON) -m venv $(VENV)

install:
	$(ACTIVATE) && python -m pip install --upgrade pip
	$(ACTIVATE) && python -m pip install -e '.[test,app]'

demo:
	$(ACTIVATE) && python -m nyc_flash_flood_case_study --demo

fixtures:
	$(ACTIVATE) && python tests/fixtures/make_synthetic_sfincs.py
	$(ACTIVATE) && python tests/fixtures/make_synthetic_vectors.py

sfincs-pipeline: fixtures
	$(ACTIVATE) && python -m src.export.cloud_native_export \
		--map tests/fixtures/cpu_baseline/sfincs_map.nc \
		--dem tests/fixtures/subgrid_dem.tif \
		--out-dir outputs/cpu_baseline --scenario ida_cpu --validate
	$(ACTIVATE) && python -m src.export.cloud_native_export \
		--map tests/fixtures/gpu_candidate/sfincs_map.nc \
		--dem tests/fixtures/subgrid_dem.tif \
		--out-dir outputs/gpu_candidate --scenario ida_gpu --validate
	$(ACTIVATE) && python -m src.validation.compare_runs \
		--cpu tests/fixtures/cpu_baseline/sfincs_map.nc \
		--gpu tests/fixtures/gpu_candidate/sfincs_map.nc \
		--out-dir outputs/validation
	$(ACTIVATE) && python -m src.impact.nyc_susceptibility \
		--config configs/nyc_scenarios.yaml \
		--scenario ida_tidesurge_rp10_pluvial \
		--hmax-cog outputs/cpu_baseline/hmax_cog.tif \
		--out-dir outputs/impact

fetch-nyc-exposure-quick:
	$(ACTIVATE) && python scripts/fetch_nyc_exposure.py --quick --force

fetch-nyc-exposure-full:
	$(ACTIVATE) && python scripts/fetch_nyc_exposure.py --full --force

fetch-nyc-validation:
	$(ACTIVATE) && python scripts/fetch_nyc_validation.py --quick --force

build-infiltration:
	$(ACTIVATE) && python -m src.preprocessing.build_nyc_infiltration \
		--dem tests/fixtures/subgrid_dem.tif \
		--gi data/static/nyc_dep_green_infrastructure.gpkg \
		--out-baseline data/static/nyc_infiltration_baseline_cn.nc \
		--out-gi data/static/nyc_infiltration_gi_cn.nc \
		--amc AMC_II

empirical-benchmark:
	$(ACTIVATE) && python -m src.validation.nyc_empirical_validation \
		--hmax-cog outputs/cpu_baseline/hmax_cog.tif \
		--susceptibility-tracts outputs/impact/tract_susceptibility_ida_tidesurge_rp10_pluvial.geojson \
		--fvi-tracts data/validation/nyc_fvi_tracts.gpkg \
		--reports-311 data/validation/nyc_311_flood_reports.gpkg \
		--floodnet-sensors data/validation/nyc_floodnet_sensors.gpkg \
		--out-json outputs/validation/nyc_empirical_benchmark.json \
		--out-blindspot-gpkg outputs/validation/fvi_blindspot_tracts.gpkg

preview-map:
	$(ACTIVATE) && python -m src.viz.map_preview \
		--cog outputs/cpu_baseline/hmax_cog.tif \
		--susceptibility outputs/impact/tract_susceptibility_ida_tidesurge_rp10_pluvial.geojson \
		--validation-report outputs/validation/validation_report.json \
		--out outputs/viz/flood_susceptibility_preview.html

app:
	$(ACTIVATE) && streamlit run src/app/dashboard.py

worker:
	$(ACTIVATE) && python -m compute.remote_worker --host 0.0.0.0 --port 8765

test:
	$(ACTIVATE) && python -m pytest tests/ -v

clean:
	rm -rf $(VENV) data/processed data/raw data/exposure figures outputs
