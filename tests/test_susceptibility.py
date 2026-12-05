import json

import numpy as np
import pytest
import rasterio
from rasterio.transform import from_origin

from nyc_flash_flood_case_study.hydrology import (
    DEFAULT_WEIGHTS,
    LEGACY_WEIGHTS,
    SusceptibilityWeights,
    compose_susceptibility,
    compute_drainage_deficit,
    compute_intensity_impulse,
    ensemble_susceptibility_bands,
)


def test_weights_must_be_convex():
    with pytest.raises(ValueError, match="sum to 1"):
        SusceptibilityWeights(runoff=0.5, antecedent=0.5, lowland=0.5, slope_factor=0, intensity_impulse=0, drainage_deficit=0).validate()
    with pytest.raises(ValueError, match="non-negative"):
        SusceptibilityWeights(
            runoff=1.2,
            antecedent=-0.2,
            lowland=0.0,
            slope_factor=0.0,
            intensity_impulse=0.0,
            drainage_deficit=0.0,
        ).validate()
    DEFAULT_WEIGHTS.validate()
    LEGACY_WEIGHTS.validate()


def test_intensity_impulse_is_peak_over_total():
    total = np.array([[10.0, 20.0], [5.0, 0.0]], dtype=np.float32)
    peak = np.array([[5.0, 20.0], [1.0, 0.0]], dtype=np.float32)
    impulse = compute_intensity_impulse(total, peak)
    assert impulse.shape == total.shape
    assert np.isclose(impulse[0, 0], 0.5)
    assert np.isclose(impulse[0, 1], 1.0)
    assert impulse[1, 1] == 0.0


def test_drainage_deficit_rises_when_impervious_high_and_drains_low():
    impervious = np.array([[1.0, 1.0], [0.0, 0.5]], dtype=np.float32)
    density = np.array([[0.0, 1.0], [0.0, 0.5]], dtype=np.float32)
    deficit = compute_drainage_deficit(impervious, density)
    assert np.isclose(deficit[0, 0], 1.0)
    assert np.isclose(deficit[0, 1], 0.0)
    assert np.isclose(deficit[1, 0], 0.0)
    assert np.isclose(deficit[1, 1], 0.25)


def test_compose_susceptibility_matches_weighted_sum():
    shape = (4, 5)
    factors = {
        "runoff": np.full(shape, 1.0, dtype=np.float32),
        "antecedent": np.full(shape, 0.0, dtype=np.float32),
        "lowland": np.full(shape, 0.0, dtype=np.float32),
        "slope_factor": np.full(shape, 0.0, dtype=np.float32),
        "intensity_impulse": np.full(shape, 0.0, dtype=np.float32),
        "drainage_deficit": np.full(shape, 0.0, dtype=np.float32),
    }
    chi, contributions = compose_susceptibility(factors, weights=DEFAULT_WEIGHTS)
    assert np.allclose(chi, DEFAULT_WEIGHTS.runoff)
    assert np.allclose(contributions["runoff"], DEFAULT_WEIGHTS.runoff)


def test_ensemble_bands_preserve_shape_and_ordering():
    a = np.array([[0.1, 0.2], [0.3, 0.4]], dtype=np.float32)
    b = np.array([[0.2, 0.4], [0.6, 0.8]], dtype=np.float32)
    c = np.array([[0.3, 0.6], [0.9, 1.0]], dtype=np.float32)
    bands = ensemble_susceptibility_bands([a, b, c])
    assert bands["mean"].shape == a.shape
    assert np.all(bands["p90"] >= bands["p10"] - 1e-6)
    assert np.allclose(bands["spread_p90_p10"], bands["p90"] - bands["p10"])


def test_compute_susceptibility_writes_manifest(tmp_path, monkeypatch):
    from nyc_flash_flood_case_study import config, hydrology, preprocessing

    height, width = 6, 8
    transform = from_origin(-74.1, 40.7, 0.01, 0.01)
    profile = {
        "driver": "GTiff",
        "height": height,
        "width": width,
        "count": 1,
        "dtype": "float32",
        "crs": "EPSG:4326",
        "transform": transform,
        "nodata": -9999.0,
    }

    processed = tmp_path / "processed"
    processed.mkdir()
    rainfall = processed / "rainfall_total.tif"
    dem = processed / "dem_processed.tif"
    slope = processed / "slope.tif"
    wetness = processed / "antecedent_wetness.tif"
    land_mask = processed / "land_mask.tif"

    rng = np.random.default_rng(0)
    rain = rng.random((height, width), dtype=np.float32) * 40
    dem_arr = rng.random((height, width), dtype=np.float32) * 20
    slope_arr = rng.random((height, width), dtype=np.float32) * 2
    wet = rng.random((height, width), dtype=np.float32)
    mask = np.ones((height, width), dtype=np.uint8)
    mask[:, -1] = 0

    for path, array in [
        (rainfall, rain),
        (dem, dem_arr),
        (slope, slope_arr),
        (wetness, wet),
    ]:
        with rasterio.open(path, "w", **profile) as dst:
            dst.write(array, 1)
    mask_profile = profile.copy()
    mask_profile.update(dtype="uint8", nodata=0)
    with rasterio.open(land_mask, "w", **mask_profile) as dst:
        dst.write(mask, 1)

    monkeypatch.setitem(config.EVENT_OUTPUTS, "rainfall_total", rainfall)
    monkeypatch.setitem(config.EVENT_OUTPUTS, "antecedent_wetness", wetness)
    monkeypatch.setitem(config.EVENT_OUTPUTS, "runoff_index", processed / "runoff_index.tif")
    monkeypatch.setitem(config.EVENT_OUTPUTS, "susceptibility_map", processed / "flash_flood_susceptibility.tif")
    monkeypatch.setitem(config.EVENT_OUTPUTS, "susceptibility_factors_dir", processed / "susceptibility_factors")
    monkeypatch.setitem(config.EVENT_OUTPUTS, "susceptibility_manifest", processed / "susceptibility_manifest.json")
    monkeypatch.setitem(config.EVENT_OUTPUTS, "rainfall_peak_hour", processed / "rainfall_peak_hour.tif")
    monkeypatch.setitem(config.EVENT_OUTPUTS, "land_mask", land_mask)
    monkeypatch.setattr(config, "PROCESSED_DIR", processed)
    monkeypatch.setattr(hydrology, "PROCESSED_DIR", processed)
    monkeypatch.setattr(hydrology, "EVENT_OUTPUTS", config.EVENT_OUTPUTS)
    monkeypatch.setattr(preprocessing, "EVENT_OUTPUTS", config.EVENT_OUTPUTS)
    monkeypatch.setattr(preprocessing, "resolve_rainfall_source", lambda: rainfall)
    monkeypatch.setattr(hydrology, "resolve_rainfall_source", lambda: rainfall)
    monkeypatch.setattr(hydrology, "load_optional_impervious", lambda _ref: np.full((height, width), 0.4, dtype=np.float32))
    monkeypatch.setattr(hydrology, "build_land_mask", lambda reference_path=None, output_path=None: mask.astype(np.float32))

    manifest = hydrology.compute_susceptibility(weights=DEFAULT_WEIGHTS, reference_path=rainfall)
    assert config.EVENT_OUTPUTS["susceptibility_map"].exists()
    assert config.EVENT_OUTPUTS["susceptibility_manifest"].exists()
    saved = json.loads(config.EVENT_OUTPUTS["susceptibility_manifest"].read_text())
    assert saved["weights"]["runoff"] == pytest.approx(0.35)
    assert set(saved["factors"]) >= {"runoff", "intensity_impulse", "drainage_deficit"}
    assert manifest["land_cells"] == int(mask.sum())
