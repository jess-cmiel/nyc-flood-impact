#!/usr/bin/env python3
"""Compare CPU reference vs GPU candidate SFINCS map outputs.

Reports spatial error metrics for ``zsmax``, ``hmax``, and velocity magnitude
(``uv``) over wet cells (``h > huvmin``), wet-area IoU/CSI at 0.1 m and 0.3 m,
max-error cell coordinates, and top-20 CFL timestep bottleneck faces.

Outputs:
  - validation_report.json
  - validation_summary.md
  - validation_diff.png  (when matplotlib is available)

Usage::

    python -m src.validation.compare_runs \\
        --cpu tests/fixtures/cpu_baseline/sfincs_map.nc \\
        --gpu tests/fixtures/gpu_candidate/sfincs_map.nc \\
        --out-dir outputs/validation
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import numpy as np
import xarray as xr


DEPTH_THRESHOLDS = (0.1, 0.3)
DEFAULT_HUVMIN = 0.05


def _load_map(path: Path) -> xr.Dataset:
    ds = xr.open_dataset(path)
    required = {"hmax", "zsmax", "mesh2d_face_x", "mesh2d_face_y"}
    missing = required - set(ds.variables)
    if missing:
        raise ValueError(f"{path} missing {sorted(missing)}")
    return ds


def _huvmin(ds: xr.Dataset, override: float | None = None) -> float:
    if override is not None:
        return float(override)
    return float(getattr(ds, "huvmin", DEFAULT_HUVMIN))


def _velocity(ds: xr.Dataset) -> np.ndarray:
    if "uv" in ds:
        return ds["uv"].values.astype(np.float64)
    if "u" in ds and "v" in ds:
        return np.hypot(ds["u"].values, ds["v"].values)
    raise KeyError("Neither 'uv' nor ('u','v') present for velocity magnitude")


def _wet_mask(h: np.ndarray, huvmin: float) -> np.ndarray:
    return np.isfinite(h) & (h > huvmin)


def _rmse(a: np.ndarray, b: np.ndarray) -> float:
    if a.size == 0:
        return float("nan")
    return float(np.sqrt(np.mean((a - b) ** 2)))


def _mae(a: np.ndarray, b: np.ndarray) -> float:
    if a.size == 0:
        return float("nan")
    return float(np.mean(np.abs(a - b)))


def _p99_abs(a: np.ndarray, b: np.ndarray) -> float:
    if a.size == 0:
        return float("nan")
    return float(np.percentile(np.abs(a - b), 99))


def _csi(ref_wet: np.ndarray, cand_wet: np.ndarray) -> dict[str, float]:
    """Critical Success Index / IoU for binary wet masks."""
    hits = int(np.logical_and(ref_wet, cand_wet).sum())
    false_alarms = int(np.logical_and(~ref_wet, cand_wet).sum())
    misses = int(np.logical_and(ref_wet, ~cand_wet).sum())
    denom = hits + false_alarms + misses
    csi = hits / denom if denom else float("nan")
    union = int(np.logical_or(ref_wet, cand_wet).sum())
    iou = hits / union if union else float("nan")
    return {
        "hits": hits,
        "false_alarms": false_alarms,
        "misses": misses,
        "csi": float(csi),
        "iou": float(iou),
    }


def _field_metrics(
    name: str,
    ref: np.ndarray,
    cand: np.ndarray,
    mask: np.ndarray,
    face_x: np.ndarray,
    face_y: np.ndarray,
) -> dict[str, Any]:
    r = ref[mask]
    c = cand[mask]
    err = np.abs(cand - ref)
    # Max error over the comparison mask (wet union)
    if mask.any():
        local = np.where(mask, err, -np.inf)
        imax = int(np.argmax(local))
        max_err = float(err[imax])
        max_xy = [float(face_x[imax]), float(face_y[imax])]
        max_face = imax
    else:
        max_err = float("nan")
        max_xy = [float("nan"), float("nan")]
        max_face = -1
    return {
        "variable": name,
        "n_wet_cells": int(mask.sum()),
        "rmse": _rmse(r, c),
        "mae": _mae(r, c),
        "p99_abs_error": _p99_abs(r, c),
        "max_abs_error": max_err,
        "max_error_face_index": max_face,
        "max_error_xy": max_xy,
        "ref_mean": float(np.mean(r)) if r.size else float("nan"),
        "cand_mean": float(np.mean(c)) if c.size else float("nan"),
    }


def timestep_bottlenecks(
    ds: xr.Dataset,
    *,
    top_n: int = 20,
) -> list[dict[str, Any]]:
    """Rank faces throttling the CFL timestep."""
    if "average_required_timestep" not in ds or "percentage_limiting_timestep" not in ds:
        return []
    dt = ds["average_required_timestep"].values.astype(np.float64)
    pct = ds["percentage_limiting_timestep"].values.astype(np.float64)
    face_x = ds["mesh2d_face_x"].values
    face_y = ds["mesh2d_face_y"].values
    level = ds["mesh2d_face_level"].values if "mesh2d_face_level" in ds else np.zeros_like(dt)
    dx = ds["mesh2d_face_dx"].values if "mesh2d_face_dx" in ds else np.full_like(dt, np.nan)

    # Rank by high limiting percentage, then low required dt
    score = pct - 1e-3 * dt
    order = np.argsort(-score)[:top_n]
    rows = []
    for rank, idx in enumerate(order, start=1):
        rows.append(
            {
                "rank": rank,
                "face_index": int(idx),
                "x": float(face_x[idx]),
                "y": float(face_y[idx]),
                "refinement_level": int(level[idx]),
                "face_dx_m": float(dx[idx]),
                "average_required_timestep_s": float(dt[idx]),
                "percentage_limiting_timestep": float(pct[idx]),
            }
        )
    return rows


def compare_runs(
    cpu_path: Path,
    gpu_path: Path,
    *,
    huvmin: float | None = None,
    top_n: int = 20,
) -> dict[str, Any]:
    """Compute full validation report dictionary."""
    cpu = _load_map(cpu_path)
    gpu = _load_map(gpu_path)
    if cpu.sizes["mesh2d_nFaces"] != gpu.sizes["mesh2d_nFaces"]:
        raise ValueError(
            f"Face count mismatch: CPU={cpu.sizes['mesh2d_nFaces']} GPU={gpu.sizes['mesh2d_nFaces']}"
        )

    thr = _huvmin(cpu, huvmin)
    h_cpu = cpu["hmax"].values.astype(np.float64)
    h_gpu = gpu["hmax"].values.astype(np.float64)
    wet = _wet_mask(h_cpu, thr) | _wet_mask(h_gpu, thr)
    face_x = cpu["mesh2d_face_x"].values
    face_y = cpu["mesh2d_face_y"].values

    metrics = [
        _field_metrics("zsmax", cpu["zsmax"].values.astype(np.float64), gpu["zsmax"].values.astype(np.float64), wet, face_x, face_y),
        _field_metrics("hmax", h_cpu, h_gpu, wet, face_x, face_y),
        _field_metrics("uv", _velocity(cpu), _velocity(gpu), wet, face_x, face_y),
    ]

    wet_area = {}
    for t in DEPTH_THRESHOLDS:
        key = f"{t:.1f}m"
        wet_area[key] = _csi(h_cpu > t, h_gpu > t)

    bottlenecks_cpu = timestep_bottlenecks(cpu, top_n=top_n)
    bottlenecks_gpu = timestep_bottlenecks(gpu, top_n=top_n)

    report = {
        "cpu_map": str(cpu_path),
        "gpu_map": str(gpu_path),
        "huvmin": thr,
        "n_faces": int(cpu.sizes["mesh2d_nFaces"]),
        "n_wet_union": int(wet.sum()),
        "spatial_metrics": metrics,
        "wet_area_scores": wet_area,
        "timestep_bottlenecks": {
            "cpu_top": bottlenecks_cpu,
            "gpu_top": bottlenecks_gpu,
        },
        "pass_criteria": {
            "hmax_rmse_m": metrics[1]["rmse"],
            "hmax_p99_m": metrics[1]["p99_abs_error"],
            "csi_0.1m": wet_area["0.1m"]["csi"],
            "csi_0.3m": wet_area["0.3m"]["csi"],
            # Soft gates for synthetic / early GPU bring-up
            "suggested_hmax_rmse_lt": 0.05,
            "suggested_csi_0.1m_gt": 0.90,
        },
    }
    cpu.close()
    gpu.close()
    return report


def render_summary_md(report: dict[str, Any]) -> str:
    lines = [
        "# SFINCS CPU vs GPU Validation Summary",
        "",
        f"- **CPU map:** `{report['cpu_map']}`",
        f"- **GPU map:** `{report['gpu_map']}`",
        f"- **huvmin:** {report['huvmin']} m",
        f"- **Faces:** {report['n_faces']} (wet union: {report['n_wet_union']})",
        "",
        "## Spatial error metrics (wet cells)",
        "",
        "| Variable | N | RMSE | MAE | P99 |Δ| | Max |Δ| | Max-error XY |",
        "|---|---:|---:|---:|---:|---:|---|",
    ]
    for m in report["spatial_metrics"]:
        xy = m["max_error_xy"]
        lines.append(
            f"| {m['variable']} | {m['n_wet_cells']} | {m['rmse']:.4g} | {m['mae']:.4g} | "
            f"{m['p99_abs_error']:.4g} | {m['max_abs_error']:.4g} | "
            f"({xy[0]:.1f}, {xy[1]:.1f}) |"
        )
    lines += ["", "## Wet-area IoU / CSI", ""]
    lines.append("| Threshold | Hits | FA | Miss | CSI | IoU |")
    lines.append("|---|---:|---:|---:|---:|---:|")
    for thr, scores in report["wet_area_scores"].items():
        lines.append(
            f"| {thr} | {scores['hits']} | {scores['false_alarms']} | {scores['misses']} | "
            f"{scores['csi']:.4f} | {scores['iou']:.4f} |"
        )

    lines += ["", "## Top CFL timestep bottlenecks (CPU)", ""]
    lines.append("| Rank | Face | Level | dx [m] | avg dt [s] | % limiting | XY |")
    lines.append("|---:|---:|---:|---:|---:|---:|---|")
    for row in report["timestep_bottlenecks"]["cpu_top"][:20]:
        lines.append(
            f"| {row['rank']} | {row['face_index']} | {row['refinement_level']} | "
            f"{row['face_dx_m']:.1f} | {row['average_required_timestep_s']:.4g} | "
            f"{row['percentage_limiting_timestep']:.1f} | ({row['x']:.1f}, {row['y']:.1f}) |"
        )
    lines.append("")
    return "\n".join(lines)


def plot_diff(report: dict[str, Any], cpu_path: Path, gpu_path: Path, out_png: Path) -> Path | None:
    """Write a simple diagnostic scatter/hist plot if matplotlib is available."""
    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        return None

    cpu = _load_map(cpu_path)
    gpu = _load_map(gpu_path)
    thr = report["huvmin"]
    h_cpu = cpu["hmax"].values
    h_gpu = gpu["hmax"].values
    wet = _wet_mask(h_cpu, thr) | _wet_mask(h_gpu, thr)
    x = cpu["mesh2d_face_x"].values
    y = cpu["mesh2d_face_y"].values
    diff = h_gpu - h_cpu

    fig, axes = plt.subplots(1, 3, figsize=(12, 3.8), constrained_layout=True)

    sc0 = axes[0].scatter(x[wet], y[wet], c=h_cpu[wet], s=12, cmap="Blues", vmin=0)
    axes[0].set_title("CPU hmax (wet)")
    axes[0].set_aspect("equal")
    fig.colorbar(sc0, ax=axes[0], fraction=0.046)

    lim = np.nanpercentile(np.abs(diff[wet]), 99) if wet.any() else 1.0
    lim = max(lim, 1e-3)
    sc1 = axes[1].scatter(x[wet], y[wet], c=diff[wet], s=12, cmap="coolwarm", vmin=-lim, vmax=lim)
    axes[1].set_title("GPU − CPU hmax")
    axes[1].set_aspect("equal")
    fig.colorbar(sc1, ax=axes[1], fraction=0.046)

    axes[2].hist(diff[wet], bins=30, color="steelblue", edgecolor="white")
    axes[2].set_title("hmax error histogram")
    axes[2].set_xlabel("GPU − CPU [m]")

    for ax in axes[:2]:
        ax.set_xlabel("Easting [m]")
        ax.set_ylabel("Northing [m]")

    out_png = Path(out_png)
    out_png.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_png, dpi=120)
    plt.close(fig)
    cpu.close()
    gpu.close()
    return out_png


def write_validation_outputs(
    report: dict[str, Any],
    out_dir: Path,
    *,
    cpu_path: Path | None = None,
    gpu_path: Path | None = None,
) -> dict[str, str]:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    json_path = out_dir / "validation_report.json"
    md_path = out_dir / "validation_summary.md"
    json_path.write_text(json.dumps(report, indent=2) + "\n")
    md_path.write_text(render_summary_md(report))
    paths = {"json": str(json_path), "markdown": str(md_path)}
    if cpu_path and gpu_path:
        png = plot_diff(report, cpu_path, gpu_path, out_dir / "validation_diff.png")
        if png is not None:
            paths["plot"] = str(png)
    return paths


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="python -m src.validation.compare_runs",
        description="Compare CPU vs GPU SFINCS map outputs",
    )
    p.add_argument("--cpu", type=Path, required=True, help="Reference CPU sfincs_map.nc")
    p.add_argument("--gpu", type=Path, required=True, help="GPU candidate sfincs_map.nc")
    p.add_argument("--out-dir", type=Path, required=True, help="Directory for report artifacts")
    p.add_argument("--huvmin", type=float, default=None, help="Wet-cell depth threshold (m)")
    p.add_argument("--top-n", type=int, default=20, help="Top-N CFL bottleneck faces")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    report = compare_runs(args.cpu, args.gpu, huvmin=args.huvmin, top_n=args.top_n)
    paths = write_validation_outputs(report, args.out_dir, cpu_path=args.cpu, gpu_path=args.gpu)
    print(json.dumps({"report": paths, "metrics": report["spatial_metrics"], "csi": report["wet_area_scores"]}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
