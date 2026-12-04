"""Event-conditional flash-flood susceptibility factor stack.

The composed index χ is a relative susceptibility score in [0, 1], not flood
probability or water depth. Factor definitions and default weights follow
``docs/PRODUCT_ARCHITECTURE.md``.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np
import rasterio
import xarray as xr

from .config import EVENT_OUTPUTS, LANDCOVER_DATASETS, PROCESSED_DIR, STUDY_AREA
from .preprocessing import align_to_reference, build_land_mask, load_raster, resolve_rainfall_source


@dataclass(frozen=True)
class SusceptibilityWeights:
    """Convex combination weights for the susceptibility factor stack."""

    runoff: float = 0.35
    antecedent: float = 0.15
    lowland: float = 0.20
    slope_factor: float = 0.10
    intensity_impulse: float = 0.15
    drainage_deficit: float = 0.05

    def as_dict(self) -> dict[str, float]:
        return asdict(self)

    def validate(self) -> None:
        values = self.as_dict()
        total = float(sum(values.values()))
        if abs(total - 1.0) > 1e-6:
            raise ValueError(f"Susceptibility weights must sum to 1.0; got {total:.6f}.")
        if any(weight < 0.0 for weight in values.values()):
            raise ValueError("Susceptibility weights must be non-negative.")


# Expanded product default (architecture §4.3).
DEFAULT_WEIGHTS = SusceptibilityWeights()

# Pre-architecture exploratory stack used in early Ida demos.
LEGACY_WEIGHTS = SusceptibilityWeights(
    runoff=0.45,
    antecedent=0.25,
    lowland=0.20,
    slope_factor=0.10,
    intensity_impulse=0.0,
    drainage_deficit=0.0,
)

FACTOR_NAMES = (
    "runoff",
    "antecedent",
    "lowland",
    "slope_factor",
    "intensity_impulse",
    "drainage_deficit",
)


def _normalize(array: np.ndarray, mask: np.ndarray | None = None) -> np.ndarray:
    """Min-max normalize finite values (optionally within mask) to [0, 1]."""
    data = np.asarray(array, dtype=np.float64)
    valid = np.isfinite(data)
    if mask is not None:
        valid &= mask.astype(bool)
    if not np.any(valid):
        return np.zeros_like(data, dtype=np.float32)
    peak = float(np.nanmax(data[valid]))
    if peak <= 0:
        return np.zeros_like(data, dtype=np.float32)
    out = np.clip(data / peak, 0.0, 1.0)
    out = np.where(np.isfinite(out), out, 0.0)
    return out.astype(np.float32)


def _safe_divide(numerator: np.ndarray, denominator: np.ndarray) -> np.ndarray:
    denom = np.asarray(denominator, dtype=np.float64)
    num = np.asarray(numerator, dtype=np.float64)
    out = np.zeros_like(num, dtype=np.float64)
    valid = np.isfinite(num) & np.isfinite(denom) & (denom > 1e-6)
    out[valid] = num[valid] / denom[valid]
    return np.clip(out, 0.0, 1.0).astype(np.float32)


def load_optional_impervious(reference_path: Path) -> np.ndarray:
    path = Path(LANDCOVER_DATASETS["impervious"])
    with rasterio.open(reference_path) as reference:
        shape = (reference.height, reference.width)
    if not path.exists():
        return np.zeros(shape, dtype=np.float32)
    impervious = align_to_reference(path, reference_path)
    return np.clip(impervious, 0.0, 1.0).astype(np.float32)


def load_optional_drainage_density(reference_path: Path) -> np.ndarray | None:
    """Optional catch-basin density raster in [0, 1]; None if unavailable."""
    path = EVENT_OUTPUTS.get("drainage_density")
    if path is None or not Path(path).exists():
        return None
    density = align_to_reference(path, reference_path)
    return _normalize(density)


def compute_runoff_index(
    rainfall: np.ndarray | None = None,
    impervious: np.ndarray | None = None,
    antecedent: np.ndarray | None = None,
    reference_path: Path | None = None,
    write_output: bool = True,
) -> np.ndarray:
    """Runoff potential R = 0.7 P̂ + 0.2 I + 0.1 A."""
    if reference_path is None:
        rainfall_source = resolve_rainfall_source()
        if rainfall_source is None:
            raise FileNotFoundError("No rainfall raster was available for runoff estimation.")
        reference_path = rainfall_source
    else:
        reference_path = Path(reference_path)

    if rainfall is None:
        rainfall, _, _, _ = load_raster(reference_path)
    if impervious is None:
        impervious = load_optional_impervious(reference_path)
    if antecedent is None:
        if EVENT_OUTPUTS["antecedent_wetness"].exists():
            antecedent, _, _, _ = load_raster(EVENT_OUTPUTS["antecedent_wetness"])
        else:
            antecedent = np.zeros_like(rainfall, dtype=np.float32)

    runoff = (
        _normalize(rainfall) * 0.7
        + np.clip(impervious, 0.0, 1.0).astype(np.float32) * 0.2
        + np.clip(antecedent, 0.0, 1.0).astype(np.float32) * 0.1
    )
    runoff = np.clip(runoff, 0.0, 1.0).astype(np.float32)

    if write_output:
        profile = rasterio.open(reference_path).profile.copy()
        profile.update(dtype="float32", count=1)
        EVENT_OUTPUTS["runoff_index"].parent.mkdir(parents=True, exist_ok=True)
        with rasterio.open(EVENT_OUTPUTS["runoff_index"], "w", **profile) as dst:
            dst.write(runoff, 1)
    return runoff


def compute_intensity_impulse(
    rainfall_total: np.ndarray,
    rainfall_peak: np.ndarray | None = None,
) -> np.ndarray:
    """Short-duration flashiness J = peak / storm-total (clipped)."""
    if rainfall_peak is None:
        # Without a peak-hour raster, treat the field as already peak-like.
        return _normalize(rainfall_total)
    return _safe_divide(np.clip(rainfall_peak, 0.0, None), np.clip(rainfall_total, 0.0, None))


def compute_drainage_deficit(
    impervious: np.ndarray,
    drainage_density: np.ndarray | None = None,
) -> np.ndarray:
    """High imperviousness with low drainage presence → deficit."""
    impervious = np.clip(impervious, 0.0, 1.0).astype(np.float32)
    if drainage_density is None:
        # Neutral deficit when drainage density is unknown: scale with impervious only.
        return (impervious * 0.5).astype(np.float32)
    density = np.clip(drainage_density, 0.0, 1.0).astype(np.float32)
    return np.clip(impervious * (1.0 - density), 0.0, 1.0).astype(np.float32)


def compute_factor_stack(
    reference_path: Path | None = None,
    rainfall_total: np.ndarray | None = None,
    rainfall_peak: np.ndarray | None = None,
    write_runoff: bool = True,
) -> dict[str, np.ndarray]:
    """Build the named susceptibility factors on a shared grid."""
    if reference_path is None:
        resolved = resolve_rainfall_source()
        if resolved is None:
            raise FileNotFoundError("No rainfall raster was available for susceptibility factors.")
        reference_path = resolved
    reference_path = Path(reference_path)

    if rainfall_total is None:
        rainfall_total, _, _, _ = load_raster(reference_path)

    impervious = load_optional_impervious(reference_path)
    if EVENT_OUTPUTS["antecedent_wetness"].exists():
        antecedent, _, _, _ = load_raster(EVENT_OUTPUTS["antecedent_wetness"])
    else:
        antecedent = np.clip(_normalize(rainfall_total) * 0.7 + impervious * 0.3, 0.0, 1.0)

    dem_path = PROCESSED_DIR / "dem_processed.tif"
    slope_path = PROCESSED_DIR / "slope.tif"
    if not dem_path.exists() or not slope_path.exists():
        raise FileNotFoundError("Processed DEM and slope rasters are required; run build_terrain_layers first.")

    dem, _, _, _ = load_raster(dem_path)
    slope, _, _, _ = load_raster(slope_path)
    # Align static terrain to the rainfall/reference grid when shapes differ.
    if dem.shape != rainfall_total.shape:
        dem = align_to_reference(dem_path, reference_path)
        slope = align_to_reference(slope_path, reference_path)

    land_mask = build_land_mask(reference_path=reference_path)
    land = land_mask.astype(bool)

    dem_valid = dem[land] if np.any(land) else dem.ravel()
    dem_min = float(np.nanmin(dem_valid))
    dem_max = float(np.nanmax(dem_valid))
    lowland = np.clip((dem_max - dem) / (dem_max - dem_min + 1e-6), 0.0, 1.0).astype(np.float32)
    slope_factor = (1.0 / (1.0 + np.clip(slope, 0.0, None))).astype(np.float32)

    if rainfall_peak is None and EVENT_OUTPUTS["rainfall_peak_hour"].exists():
        rainfall_peak, _, _, _ = load_raster(EVENT_OUTPUTS["rainfall_peak_hour"])
        if rainfall_peak.shape != rainfall_total.shape:
            rainfall_peak = align_to_reference(EVENT_OUTPUTS["rainfall_peak_hour"], reference_path)

    runoff = compute_runoff_index(
        rainfall=rainfall_total,
        impervious=impervious,
        antecedent=antecedent,
        reference_path=reference_path,
        write_output=write_runoff,
    )
    intensity = compute_intensity_impulse(rainfall_total, rainfall_peak)
    drainage_density = load_optional_drainage_density(reference_path)
    deficit = compute_drainage_deficit(impervious, drainage_density)

    factors = {
        "runoff": np.clip(runoff, 0.0, 1.0).astype(np.float32),
        "antecedent": np.clip(antecedent, 0.0, 1.0).astype(np.float32),
        "lowland": lowland,
        "slope_factor": np.clip(slope_factor, 0.0, 1.0).astype(np.float32),
        "intensity_impulse": intensity,
        "drainage_deficit": deficit,
    }
    for name, array in factors.items():
        array = array.copy()
        array[~land] = np.nan
        factors[name] = array
    return factors


def compose_susceptibility(
    factors: dict[str, np.ndarray],
    weights: SusceptibilityWeights = DEFAULT_WEIGHTS,
) -> tuple[np.ndarray, dict[str, np.ndarray]]:
    """Return χ and per-factor weighted contributions."""
    weights.validate()
    weight_map = weights.as_dict()
    shape = next(iter(factors.values())).shape
    susceptibility = np.zeros(shape, dtype=np.float64)
    contributions: dict[str, np.ndarray] = {}
    for name in FACTOR_NAMES:
        if name not in factors:
            raise KeyError(f"Missing susceptibility factor {name!r}.")
        contribution = weight_map[name] * np.nan_to_num(factors[name], nan=0.0)
        contributions[name] = contribution.astype(np.float32)
        susceptibility += contribution
    susceptibility = np.clip(susceptibility, 0.0, 1.0).astype(np.float32)
    # Preserve nodata where all factors were masked.
    land = np.ones(shape, dtype=bool)
    for array in factors.values():
        land &= np.isfinite(array)
    susceptibility = susceptibility.copy()
    susceptibility[~land] = np.nan
    return susceptibility, contributions


def write_susceptibility_outputs(
    susceptibility: np.ndarray,
    factors: dict[str, np.ndarray],
    contributions: dict[str, np.ndarray],
    reference_path: Path,
    weights: SusceptibilityWeights,
    extras: dict | None = None,
) -> dict:
    """Persist χ, optional factor rasters, and an explainability manifest."""
    reference_path = Path(reference_path)
    profile = rasterio.open(reference_path).profile.copy()
    profile.update(dtype="float32", nodata=-9999.0, count=1)

    land = np.isfinite(susceptibility)
    chi = susceptibility.copy()
    chi[~land] = profile["nodata"]

    EVENT_OUTPUTS["susceptibility_map"].parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(EVENT_OUTPUTS["susceptibility_map"], "w", **profile) as dst:
        dst.write(chi.astype(np.float32), 1)
        dst.update_tags(
            product="flash_flood_susceptibility",
            interpretation="relative_index_not_probability",
            study_area=STUDY_AREA["name"],
        )

    factor_dir = EVENT_OUTPUTS["susceptibility_factors_dir"]
    factor_dir.mkdir(parents=True, exist_ok=True)
    factor_paths = {}
    for name, array in factors.items():
        path = factor_dir / f"{name}.tif"
        out = array.copy()
        out[~np.isfinite(out)] = profile["nodata"]
        with rasterio.open(path, "w", **profile) as dst:
            dst.write(out.astype(np.float32), 1)
        factor_paths[name] = str(path)

    contribution_summary = {
        name: {
            "weight": weights.as_dict()[name],
            "mean_on_land": float(np.nanmean(contributions[name][land])) if np.any(land) else None,
            "max_on_land": float(np.nanmax(contributions[name][land])) if np.any(land) else None,
        }
        for name in FACTOR_NAMES
    }
    manifest = {
        "product": "flash_flood_susceptibility",
        "interpretation": "Relative susceptibility index in [0, 1]; not flood probability or depth.",
        "study_area": STUDY_AREA["name"],
        "weights": weights.as_dict(),
        "weight_recipe": "default" if weights == DEFAULT_WEIGHTS else "custom",
        "factors": factor_paths,
        "contribution_summary": contribution_summary,
        "susceptibility_map": str(EVENT_OUTPUTS["susceptibility_map"]),
        "land_cells": int(land.sum()),
        "mean_susceptibility_on_land": float(np.nanmean(susceptibility[land])) if np.any(land) else None,
        "p90_susceptibility_on_land": float(np.nanpercentile(susceptibility[land], 90)) if np.any(land) else None,
    }
    if extras:
        manifest.update(extras)
    EVENT_OUTPUTS["susceptibility_manifest"].write_text(json.dumps(manifest, indent=2) + "\n")
    return manifest


def compute_susceptibility(
    weights: SusceptibilityWeights = DEFAULT_WEIGHTS,
    reference_path: Path | None = None,
    rainfall_total: np.ndarray | None = None,
    rainfall_peak: np.ndarray | None = None,
    extras: dict | None = None,
) -> dict:
    """End-to-end factor stack → χ GeoTIFF + explainability manifest."""
    if reference_path is None:
        resolved = resolve_rainfall_source()
        if resolved is None:
            raise FileNotFoundError("No rainfall raster was available for susceptibility output creation.")
        reference_path = resolved

    factors = compute_factor_stack(
        reference_path=reference_path,
        rainfall_total=rainfall_total,
        rainfall_peak=rainfall_peak,
        write_runoff=True,
    )
    susceptibility, contributions = compose_susceptibility(factors, weights=weights)
    return write_susceptibility_outputs(
        susceptibility=susceptibility,
        factors=factors,
        contributions=contributions,
        reference_path=reference_path,
        weights=weights,
        extras=extras,
    )


def susceptibility_from_earth2_forcing(
    forcing_path: Path | str,
    ensemble_member: int | None = None,
    weights: SusceptibilityWeights = DEFAULT_WEIGHTS,
    output_rainfall_path: Path | None = None,
) -> dict:
    """Drive susceptibility from a normalized Earth2 NYC precip NetCDF.

    Uses storm-total (sum over leads) as rainfall_total and the max lead
    interval as rainfall_peak for the intensity impulse factor.
    """
    forcing_path = Path(forcing_path)
    if not forcing_path.exists():
        raise FileNotFoundError(f"Earth2 forcing not found: {forcing_path}")

    with xr.open_dataset(forcing_path) as dataset:
        if "precipitation_mm" not in dataset:
            raise ValueError("Forcing NetCDF must contain 'precipitation_mm'.")
        precip = dataset["precipitation_mm"]
        if "ensemble" in precip.dims:
            if ensemble_member is None:
                precip = precip.mean("ensemble")
                member_label = "ensemble_mean"
            else:
                precip = precip.sel(ensemble=ensemble_member)
                member_label = f"ensemble_{ensemble_member}"
        else:
            member_label = "deterministic"

        # Dimensions: lead_time_hours, lat, lon
        storm_total = precip.sum("lead_time_hours")
        peak = precip.max("lead_time_hours")
        lat = precip["lat"].values
        lon = precip["lon"].values

    rainfall_total = np.asarray(storm_total.values, dtype=np.float32)
    rainfall_peak = np.asarray(peak.values, dtype=np.float32)

    # Write a temporary rainfall GeoTIFF aligned to lon/lat centers for the raster stack.
    if output_rainfall_path is None:
        output_rainfall_path = EVENT_OUTPUTS["rainfall_total"]
    output_rainfall_path = Path(output_rainfall_path)
    output_rainfall_path.parent.mkdir(parents=True, exist_ok=True)

    lat = np.asarray(lat, dtype=np.float64)
    lon = np.asarray(lon, dtype=np.float64)
    # rasterio expects north-up; flip if latitude decreases.
    if lat.size >= 2 and lat[0] < lat[-1]:
        rainfall_total = np.flipud(rainfall_total)
        rainfall_peak = np.flipud(rainfall_peak)
        lat = lat[::-1]
    lat_res = abs(float(lat[1] - lat[0])) if lat.size > 1 else 0.25
    lon_res = abs(float(lon[1] - lon[0])) if lon.size > 1 else 0.25
    transform = rasterio.transform.from_origin(
        lon.min() - lon_res / 2.0,
        lat.max() + lat_res / 2.0,
        lon_res,
        lat_res,
    )
    profile = {
        "driver": "GTiff",
        "height": rainfall_total.shape[0],
        "width": rainfall_total.shape[1],
        "count": 1,
        "dtype": "float32",
        "crs": "EPSG:4326",
        "transform": transform,
        "nodata": -9999.0,
        "compress": "deflate",
    }
    with rasterio.open(output_rainfall_path, "w", **profile) as dst:
        dst.write(rainfall_total.astype(np.float32), 1)
    peak_path = EVENT_OUTPUTS["rainfall_peak_hour"]
    with rasterio.open(peak_path, "w", **profile) as dst:
        dst.write(rainfall_peak.astype(np.float32), 1)

    return compute_susceptibility(
        weights=weights,
        reference_path=output_rainfall_path,
        rainfall_total=rainfall_total,
        rainfall_peak=rainfall_peak,
        extras={
            "earth2_forcing": str(forcing_path.resolve()),
            "ensemble_reduction": member_label,
        },
    )


def ensemble_susceptibility_bands(
    member_maps: list[np.ndarray],
) -> dict[str, np.ndarray]:
    """Aggregate per-member χ into mean / P10 / P90 / spread bands."""
    if not member_maps:
        raise ValueError("At least one ensemble susceptibility map is required.")
    stack = np.stack([np.asarray(m, dtype=np.float32) for m in member_maps], axis=0)
    return {
        "mean": np.nanmean(stack, axis=0).astype(np.float32),
        "p10": np.nanpercentile(stack, 10, axis=0).astype(np.float32),
        "p90": np.nanpercentile(stack, 90, axis=0).astype(np.float32),
        "spread_p90_p10": (
            np.nanpercentile(stack, 90, axis=0) - np.nanpercentile(stack, 10, axis=0)
        ).astype(np.float32),
    }


__all__ = [
    "DEFAULT_WEIGHTS",
    "FACTOR_NAMES",
    "LEGACY_WEIGHTS",
    "SusceptibilityWeights",
    "compose_susceptibility",
    "compute_drainage_deficit",
    "compute_factor_stack",
    "compute_intensity_impulse",
    "compute_runoff_index",
    "compute_susceptibility",
    "ensemble_susceptibility_bands",
    "susceptibility_from_earth2_forcing",
    "write_susceptibility_outputs",
]
