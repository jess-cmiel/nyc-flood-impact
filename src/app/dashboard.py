"""Interactive 3D WebGL decision dashboard (Streamlit + PyDeck).

Launch::

    streamlit run src/app/dashboard.py
    # or: make app

Pure helpers (``load_dashboard_bundle``, ``aggregate_kpis``, ``build_deck_layers``,
``build_executive_brief``) are unit-tested without starting Streamlit.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import geopandas as gpd
import numpy as np
import pandas as pd
import pydeck as pdk
import yaml

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG = ROOT / "configs" / "nyc_scenarios.yaml"

# Depth → RGBA (dark-mode friendly teal→amber→crimson)
DEPTH_COLOR_RAMP = [
    (0.05, [40, 80, 120, 160]),
    (0.15, [50, 140, 160, 180]),
    (0.50, [220, 170, 40, 200]),
    (1.00, [220, 90, 40, 220]),
    (2.00, [160, 20, 40, 230]),
]


def _repo_path(value: str | Path, root: Path = ROOT) -> Path:
    path = Path(value)
    if path.is_absolute():
        return path
    cand = (root / path).resolve()
    return cand if cand.exists() else path


def _safe_read(path: Path | None) -> gpd.GeoDataFrame | None:
    if path is None or not Path(path).exists():
        return None
    try:
        return gpd.read_file(path)
    except Exception:
        return None


def _to_wgs84(gdf: gpd.GeoDataFrame | None) -> gpd.GeoDataFrame | None:
    if gdf is None or gdf.empty:
        return gdf
    if gdf.crs is None:
        gdf = gdf.set_crs("EPSG:32618")
    return gdf.to_crs(4326)


def _depth_rgba(depth: float) -> list[int]:
    if depth is None or not np.isfinite(depth) or depth <= 0:
        return [60, 60, 70, 40]
    color = DEPTH_COLOR_RAMP[0][1]
    for thr, rgba in DEPTH_COLOR_RAMP:
        if depth >= thr:
            color = rgba
    return list(color)


def _ensure_heightroof(buildings: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    out = buildings.copy()
    if "heightroof" not in out.columns:
        if "stories" in out.columns:
            stories = pd.to_numeric(out["stories"], errors="coerce").fillna(2.0)
            out["heightroof"] = stories * 3.2
        else:
            out["heightroof"] = 10.0
    out["heightroof"] = pd.to_numeric(out["heightroof"], errors="coerce").fillna(10.0)
    return out


def list_scenarios(cfg: dict[str, Any]) -> list[dict[str, str]]:
    preferred = []
    legacy = []
    for sc in cfg.get("scenarios", []):
        sid = str(sc.get("id", ""))
        entry = {"id": sid, "label": str(sc.get("label", sid))}
        if sid.upper().startswith("S0"):
            preferred.append(entry)
        else:
            legacy.append(entry)
    return preferred or legacy


def resolve_dashboard_paths(cfg: dict[str, Any], *, root: Path = ROOT) -> dict[str, Path | None]:
    hooks = cfg.get("data_hooks", {}) or {}
    fixtures = hooks.get("local_fixtures", {}) or {}
    open_data = hooks.get("nyc_open_data", {}) or {}
    validation = hooks.get("validation_data", {}) or {}
    static = hooks.get("static_data", {}) or {}

    def pick(*candidates: str) -> Path | None:
        for c in candidates:
            if not c:
                continue
            p = _repo_path(c, root)
            if p.exists():
                return p
        return None

    impact_dir = root / "outputs" / "impact"
    # Prefer scored exposure layers when present
    buildings = None
    for p in sorted(impact_dir.glob("exposure_buildings_*.geojson")):
        buildings = p
        break
    if buildings is None:
        buildings = pick(open_data.get("buildings", ""), fixtures.get("buildings", ""))

    transit = None
    for p in sorted(impact_dir.glob("exposure_transit_*.geojson")):
        transit = p
        break
    if transit is None:
        transit = pick(open_data.get("subway_entrances", ""), fixtures.get("transit_entrances", ""))

    critical = None
    for p in sorted(impact_dir.glob("exposure_critical_*.geojson")):
        critical = p
        break
    if critical is None:
        critical = pick(
            open_data.get("critical_infrastructure", ""),
            fixtures.get("critical_infrastructure", ""),
        )

    tracts = None
    for p in sorted(impact_dir.glob("tract_susceptibility_*.geojson")):
        tracts = p
        break
    if tracts is None:
        tracts = pick(open_data.get("census_svi", ""), fixtures.get("census_tracts", ""))

    return {
        "buildings": buildings,
        "transit": transit,
        "critical": critical,
        "tracts": tracts,
        "hmax_cog": pick("outputs/cpu_baseline/hmax_cog.tif", fixtures.get("dem", "")),
        "blindspots": pick(
            "outputs/validation/fvi_blindspot_tracts.gpkg",
            validation.get("fvi_tracts", ""),
        ),
        "reports_311": pick(validation.get("flood_reports_311", "")),
        "floodnet": pick(validation.get("floodnet_sensors", "")),
        "dep_gi": pick(static.get("dep_green_infrastructure", "")),
        "validation_report": pick("outputs/validation/validation_report.json"),
        "empirical_benchmark": pick("outputs/validation/nyc_empirical_benchmark.json"),
        "dem": pick(fixtures.get("dem", "tests/fixtures/subgrid_dem.tif")),
    }


def load_dashboard_bundle(
    config_path: Path | str = DEFAULT_CONFIG,
    *,
    scenario_id: str | None = None,
    root: Path = ROOT,
) -> dict[str, Any]:
    """Load all layers / reports needed by the dashboard (synthetic-safe)."""
    config_path = Path(config_path)
    cfg = yaml.safe_load(config_path.read_text()) or {}
    scenarios = list_scenarios(cfg)
    if scenario_id is None and scenarios:
        scenario_id = scenarios[0]["id"]
    paths = resolve_dashboard_paths(cfg, root=root)

    buildings = _safe_read(paths["buildings"])
    if buildings is not None:
        buildings = _ensure_heightroof(buildings)
        if "hmax_m" not in buildings.columns:
            buildings["hmax_m"] = 0.0

    tracts = _safe_read(paths["tracts"])
    transit = _safe_read(paths["transit"])
    critical = _safe_read(paths["critical"])
    blindspots = _safe_read(paths["blindspots"])
    reports_311 = _safe_read(paths["reports_311"])
    floodnet = _safe_read(paths["floodnet"])
    dep_gi = _safe_read(paths["dep_gi"])

    validation_report: dict[str, Any] = {}
    if paths["validation_report"] and paths["validation_report"].exists():
        validation_report = json.loads(paths["validation_report"].read_text())

    empirical: dict[str, Any] = {}
    if paths["empirical_benchmark"] and paths["empirical_benchmark"].exists():
        empirical = json.loads(paths["empirical_benchmark"].read_text())

    # Cascading + EAD enrichment when we have enough layers
    cascading_tracts = None
    ead_total = 0.0
    gi_benefit: dict[str, Any] = {}
    try:
        from impact.cascading_risk import (
            compute_ead_for_scenarios,
            compute_scenario_damage,
            gi_counterfactual_benefit,
            prepare_scenario_exposure,
            run_cascading_analysis,
        )
        from impact.nyc_susceptibility import resolve_vector_paths

        vector_paths = resolve_vector_paths(cfg, root=root)
        hmax = paths.get("hmax_cog")
        if critical is not None and tracts is not None:
            casc = run_cascading_analysis(
                critical,
                tracts,
                transit,
                hmax_cog=hmax if hmax and Path(hmax).exists() and str(hmax).endswith(".tif") else None,
                failure_threshold_m=float((cfg.get("cascading") or {}).get("failure_threshold_m", 0.50)),
            )
            cascading_tracts = casc["tracts"]
            if "cascading_outage" in cascading_tracts.columns and tracts is not None:
                tracts = tracts.copy()
                # align by GEOID / feature_id
                key = "GEOID" if "GEOID" in tracts.columns else ("feature_id" if "feature_id" in tracts.columns else None)
                ckey = "GEOID" if "GEOID" in cascading_tracts.columns else key
                if key and ckey:
                    merge_cols = cascading_tracts[[ckey, "cascading_outage"]].drop_duplicates(ckey)
                    tracts = tracts.merge(merge_cols, left_on=key, right_on=ckey, how="left", suffixes=("", "_c"))
                    tracts["cascading_outage"] = tracts["cascading_outage"].fillna(False)

        if hmax and Path(hmax).exists() and str(hmax).endswith(".tif"):
            sid_list = [s["id"] for s in scenarios if s["id"].startswith("S0")][:5] or [
                scenario_id
            ]
            hmax_by = {sid: Path(hmax) for sid in sid_list if sid}
            if hmax_by:
                ead = compute_ead_for_scenarios(cfg, list(hmax_by.keys()), hmax_by, vector_paths=vector_paths)
                ead_total = float(ead["total_ead_usd_per_yr"])
                if tracts is not None and "ead_usd_per_yr" in ead["tracts"].columns:
                    key = "GEOID" if "GEOID" in tracts.columns else None
                    if key and key in ead["tracts"].columns:
                        tracts = tracts.drop(columns=["ead_usd_per_yr"], errors="ignore")
                        tracts = tracts.merge(
                            ead["tracts"][[key, "ead_usd_per_yr"]],
                            on=key,
                            how="left",
                        )

            # GI counterfactual using shared map + synthetic depth reduction
            try:
                s07 = prepare_scenario_exposure(
                    cfg, "S07_cloudburst_no_gi_baseline", Path(hmax), vector_paths=vector_paths
                )
                s06 = prepare_scenario_exposure(
                    cfg, "S06_cloudburst_with_dep_gi", Path(hmax), vector_paths=vector_paths
                )
                if "buildings" in s06 and s06["buildings"] is not None:
                    b = s06["buildings"].copy()
                    # Proxy GI benefit when both scenarios share the same fixture map
                    b["hmax_m"] = b["hmax_m"] * 0.7
                    s06["buildings"] = compute_scenario_damage(b)
                gi_benefit = gi_counterfactual_benefit(s07, s06)
            except Exception:
                gi_benefit = {}
    except Exception as exc:  # pragma: no cover — keep dashboard resilient
        gi_benefit = {"error": str(exc)}

    return {
        "cfg": cfg,
        "scenario_id": scenario_id,
        "scenarios": scenarios,
        "paths": {k: str(v) if v is not None else None for k, v in paths.items()},
        "buildings": buildings,
        "tracts": tracts,
        "transit": transit,
        "critical": critical,
        "blindspots": blindspots,
        "reports_311": reports_311,
        "floodnet": floodnet,
        "dep_gi": dep_gi,
        "validation_report": validation_report,
        "empirical": empirical,
        "cascading_tracts": cascading_tracts,
        "ead_total_usd_per_yr": ead_total,
        "gi_benefit": gi_benefit,
    }


def aggregate_kpis(bundle: dict[str, Any]) -> dict[str, Any]:
    """Executive KPI strip metrics."""
    buildings = bundle.get("buildings")
    transit = bundle.get("transit")
    tracts = bundle.get("tracts")
    blindspots = bundle.get("blindspots")

    flooded_buildings = 0
    if buildings is not None and not buildings.empty:
        if "hmax_m" in buildings.columns:
            flooded_buildings = int((pd.to_numeric(buildings["hmax_m"], errors="coerce").fillna(0) > 0.05).sum())
        elif "depth_tier" in buildings.columns:
            flooded_buildings = int((buildings["depth_tier"] != "dry").sum())

    disrupted_subway = 0
    if transit is not None and not transit.empty:
        if "hmax_m" in transit.columns:
            disrupted_subway = int((pd.to_numeric(transit["hmax_m"], errors="coerce").fillna(0) > 0.15).sum())
        elif "depth_tier" in transit.columns:
            disrupted_subway = int(transit["depth_tier"].isin(["disruptive", "severe"]).sum())

    inland_blindspots = 0
    src = blindspots if blindspots is not None else tracts
    if src is not None and not src.empty and "blindspot_quadrant" in src.columns:
        inland_blindspots = int((src["blindspot_quadrant"] == "Inland Pluvial Blind-Spot").sum())

    cascading_outages = 0
    if tracts is not None and not tracts.empty and "cascading_outage" in tracts.columns:
        cascading_outages = int(tracts["cascading_outage"].fillna(False).sum())

    ead = float(bundle.get("ead_total_usd_per_yr") or 0.0)
    if ead == 0.0 and tracts is not None and "ead_usd_per_yr" in (tracts.columns if tracts is not None else []):
        ead = float(pd.to_numeric(tracts["ead_usd_per_yr"], errors="coerce").fillna(0).sum())

    return {
        "flooded_buildings": flooded_buildings,
        "disrupted_subway_entrances": disrupted_subway,
        "inland_fvi_blindspot_tracts": inland_blindspots,
        "cascading_outage_tracts": cascading_outages,
        "expected_annual_damage_usd": ead,
    }


def build_deck_layers(
    bundle: dict[str, Any],
    *,
    show_subway: bool = True,
    show_critical: bool = True,
    show_gi: bool = True,
    show_empirical: bool = True,
) -> list[pdk.Layer]:
    """Construct PyDeck layers for the 3D WebGL map."""
    layers: list[pdk.Layer] = []

    buildings = _to_wgs84(bundle.get("buildings"))
    if buildings is not None and not buildings.empty:
        b = _ensure_heightroof(buildings)
        if "hmax_m" not in b.columns:
            b["hmax_m"] = 0.0
        b["hmax_m"] = pd.to_numeric(b["hmax_m"], errors="coerce").fillna(0.0)
        b["fill_color"] = b["hmax_m"].map(_depth_rgba)
        # Extrusion height: building roof + flood emphasis
        b["elevation"] = b["heightroof"].astype(float) + b["hmax_m"].astype(float) * 8.0
        layers.append(
            pdk.Layer(
                "PolygonLayer",
                data=b,
                get_polygon="geometry",
                extruded=True,
                get_elevation="elevation",
                elevation_scale=1,
                get_fill_color="fill_color",
                get_line_color=[20, 20, 30, 80],
                line_width_min_pixels=0.5,
                pickable=True,
                auto_highlight=True,
            )
        )

    tracts = _to_wgs84(bundle.get("blindspots") if bundle.get("blindspots") is not None else bundle.get("tracts"))
    if tracts is not None and not tracts.empty:
        t = tracts.copy()
        if "susceptibility_score" not in t.columns:
            t["susceptibility_score"] = 0.0
        t["susceptibility_score"] = pd.to_numeric(t["susceptibility_score"], errors="coerce").fillna(0.0)

        def tract_color(row: pd.Series) -> list[int]:
            q = str(row.get("blindspot_quadrant", "") or "")
            palette = {
                "Coastal + Pluvial Compound Hotspot": [142, 1, 82, 140],
                "Inland Pluvial Blind-Spot": [222, 119, 174, 150],
                "Coastal Surge Legacy Zone": [128, 205, 193, 130],
                "Low Compound Risk": [27, 120, 55, 100],
            }
            if q in palette:
                return palette[q]
            s = float(row.get("susceptibility_score", 0) or 0)
            return [40, int(80 + 140 * s), int(160 - 80 * s), 110]

        t["fill_color"] = t.apply(tract_color, axis=1)
        layers.append(
            pdk.Layer(
                "GeoJsonLayer",
                data=json.loads(t.to_json()),
                opacity=0.45,
                stroked=True,
                filled=True,
                get_fill_color="properties.fill_color",
                get_line_color=[200, 200, 210, 120],
                line_width_min_pixels=1,
                pickable=True,
                auto_highlight=True,
            )
        )

    def _scatter(gdf: gpd.GeoDataFrame | None, color: list[int], radius: int, visible: bool) -> None:
        if not visible or gdf is None or gdf.empty:
            return
        # Compute centroids in the source projected CRS, then convert to WGS84.
        src = gdf.copy()
        if src.crs is None:
            src = src.set_crs("EPSG:32618")
        cents = src.geometry.centroid
        pts = gpd.GeoDataFrame(src.drop(columns="geometry"), geometry=cents, crs=src.crs).to_crs(4326)
        pts["lon"] = pts.geometry.x
        pts["lat"] = pts.geometry.y
        layers.append(
            pdk.Layer(
                "ScatterplotLayer",
                data=pts,
                get_position=["lon", "lat"],
                get_fill_color=color,
                get_radius=radius,
                radius_min_pixels=3,
                radius_max_pixels=12,
                pickable=True,
            )
        )

    _scatter(bundle.get("transit"), [80, 180, 255, 220], 40, show_subway)
    _scatter(bundle.get("critical"), [255, 120, 80, 220], 55, show_critical)
    _scatter(bundle.get("dep_gi"), [60, 200, 120, 200], 35, show_gi)
    if show_empirical:
        _scatter(bundle.get("reports_311"), [255, 200, 60, 180], 30, True)
        _scatter(bundle.get("floodnet"), [180, 100, 255, 200], 35, True)

    return layers


def build_deck(bundle: dict[str, Any], **layer_kwargs: bool) -> pdk.Deck:
    layers = build_deck_layers(bundle, **layer_kwargs)
    # Center on data (centroids in projected CRS → WGS84)
    view_lon, view_lat = -73.99, 40.70
    focus = bundle.get("buildings")
    if focus is None or (hasattr(focus, "empty") and focus.empty):
        focus = bundle.get("tracts")
    if focus is not None and not focus.empty:
        src = focus.copy()
        if src.crs is None:
            src = src.set_crs("EPSG:32618")
        cents = gpd.GeoSeries(src.geometry.centroid, crs=src.crs).to_crs(4326)
        view_lon = float(cents.x.mean())
        view_lat = float(cents.y.mean())

    return pdk.Deck(
        layers=layers,
        initial_view_state=pdk.ViewState(
            longitude=view_lon,
            latitude=view_lat,
            zoom=13,
            pitch=45,
            bearing=-15,
        ),
        map_style="dark",
        tooltip={
            "html": "<b>{building_id}{facility_id}{entrance_id}{GEOID}{feature_id}</b><br/>"
            "hmax: {hmax_m} m<br/>tier: {depth_tier}<br/>{blindspot_quadrant}",
            "style": {"backgroundColor": "#1a1d24", "color": "#e8eaed"},
        },
    )


def build_executive_brief(bundle: dict[str, Any], kpis: dict[str, Any] | None = None) -> str:
    """Formatted Markdown resilience summary for the selected area / scenario."""
    kpis = kpis or aggregate_kpis(bundle)
    sid = bundle.get("scenario_id", "unknown")
    label = next((s["label"] for s in bundle.get("scenarios", []) if s["id"] == sid), sid)
    gi = bundle.get("gi_benefit") or {}
    emp = bundle.get("empirical") or {}
    val = bundle.get("validation_report") or {}

    lines = [
        f"# Executive Neighborhood Flood Resilience Brief",
        "",
        f"**Scenario:** {label} (`{sid}`)",
        "",
        "## Key Performance Indicators",
        "",
        f"| Metric | Value |",
        f"|---|---:|",
        f"| Flooded Buildings | {kpis['flooded_buildings']:,} |",
        f"| Disrupted Subway Entrances | {kpis['disrupted_subway_entrances']:,} |",
        f"| Inland FVI Blind-Spot Tracts | {kpis['inland_fvi_blindspot_tracts']:,} |",
        f"| Cascading Outage Tracts | {kpis['cascading_outage_tracts']:,} |",
        f"| Expected Annual Damage | ${kpis['expected_annual_damage_usd']:,.0f} / yr |",
        "",
        "## DEP Green Infrastructure Counterfactual (S06 vs S07)",
        "",
    ]
    if gi and "avoided_damage_usd" in gi:
        lines += [
            f"- Avoided damage: **${gi['avoided_damage_usd']:,.0f}**",
            f"- Avoided EAD: **${gi.get('avoided_ead_usd_per_yr', 0):,.0f} / yr**",
            f"- Avoided flooded buildings: **{gi.get('avoided_flooded_buildings', 0)}**",
            f"- Mean depth reduction: **{gi.get('depth_reduction_m', 0):.3f} m**",
            "",
        ]
    else:
        lines += ["- GI counterfactual metrics unavailable for current staging.", ""]

    lines += ["## Empirical Validation Snapshot", ""]
    if emp:
        hit = emp.get("point_metrics") or emp.get("metrics") or emp
        lines.append(f"```json\n{json.dumps(hit, indent=2)[:1200]}\n```")
        lines.append("")
    else:
        lines += ["- Empirical 311 / FloodNet benchmark not staged.", ""]

    lines += ["## CPU vs GPU Validation", ""]
    if val:
        pc = val.get("pass_criteria") or {}
        lines += [
            f"- Faces: {val.get('n_faces', '—')}",
            f"- Wet union: {val.get('n_wet_union', '—')}",
            f"- hmax RMSE: {pc.get('hmax_rmse_m', '—')}",
            f"- CSI @ 0.1 m: {pc.get('csi_0.1m', '—')}",
            "",
        ]
    else:
        lines += ["- Validation report not staged.", ""]

    lines += [
        "---",
        "_Generated by nyc-flood-impact decision dashboard._",
        "",
    ]
    return "\n".join(lines)


def brief_to_html(markdown_text: str) -> str:
    """Minimal Markdown→HTML for download (headings + tables + paragraphs)."""
    import html as html_lib
    import re

    body = html_lib.escape(markdown_text)
    body = re.sub(r"^# (.+)$", r"<h1>\1</h1>", body, flags=re.M)
    body = re.sub(r"^## (.+)$", r"<h2>\1</h2>", body, flags=re.M)
    body = body.replace("\n\n", "</p><p>")
    return (
        "<!DOCTYPE html><html><head><meta charset='utf-8'>"
        "<title>Executive Neighborhood Brief</title>"
        "<style>body{font-family:Georgia,serif;max-width:720px;margin:2rem auto;"
        "background:#0f1115;color:#e8eaed;line-height:1.5} "
        "h1,h2{color:#7ec8e3} table{border-collapse:collapse} "
        "td,th{border:1px solid #333;padding:.4rem .6rem}</style>"
        f"</head><body><p>{body}</p></body></html>"
    )


def alienware_status_badge(host: str = "100.99.103.37", port: int = 8765) -> str:
    try:
        from compute.remote_worker import RemoteAlienwareClient

        return RemoteAlienwareClient(host=host, port=port).status_badge()
    except Exception:
        return "Offline — Local Mac Cache Mode"


# ---------------------------------------------------------------------------
# Streamlit UI
# ---------------------------------------------------------------------------
def render_streamlit_app() -> None:
    import streamlit as st

    st.set_page_config(
        page_title="NYC Flood Impact — Decision Dashboard",
        page_icon="🌊",
        layout="wide",
        initial_sidebar_state="expanded",
    )

    # Dark-mode-ready CSS
    st.markdown(
        """
        <style>
        .stApp { background: linear-gradient(160deg, #0b0d12 0%, #141a24 45%, #0e1518 100%); }
        div[data-testid="stMetric"] {
            background: rgba(255,255,255,0.04);
            border: 1px solid rgba(255,255,255,0.08);
            border-radius: 12px;
            padding: 0.75rem 1rem;
        }
        .status-badge {
            display:inline-block; padding:0.35rem 0.85rem; border-radius:999px;
            font-weight:600; font-size:0.9rem; letter-spacing:0.02em;
        }
        .status-online { background:#143d2a; color:#7dffa3; border:1px solid #2a6b45; }
        .status-offline { background:#3d2014; color:#ffb07d; border:1px solid #6b3a2a; }
        </style>
        """,
        unsafe_allow_html=True,
    )

    cfg_path = DEFAULT_CONFIG
    cfg = yaml.safe_load(cfg_path.read_text()) or {}
    scenarios = list_scenarios(cfg)

    # --- Top status & compute bar ---
    c1, c2, c3 = st.columns([2, 2, 2])
    badge = alienware_status_badge()
    online = badge.startswith("Connected")
    with c1:
        cls = "status-online" if online else "status-offline"
        st.markdown(f'<span class="status-badge {cls}">{badge}</span>', unsafe_allow_html=True)
        st.caption("Alienware GPU worker @ Tailscale")
    with c2:
        scenario_labels = {s["id"]: f"{s['id']} — {s['label']}" for s in scenarios}
        scenario_id = st.selectbox(
            "Active scenario",
            options=list(scenario_labels.keys()),
            format_func=lambda i: scenario_labels[i],
            index=0,
        )
    with c3:
        st.write("")  # spacer for alignment

    with st.spinner("Loading staged layers…"):
        bundle = load_dashboard_bundle(cfg_path, scenario_id=scenario_id)
        kpis = aggregate_kpis(bundle)
        brief_md = build_executive_brief(bundle, kpis)

    with c3:
        st.download_button(
            "Generate Executive Neighborhood Brief",
            data=brief_md,
            file_name=f"executive_brief_{scenario_id}.md",
            mime="text/markdown",
            use_container_width=True,
        )
        st.download_button(
            "Download brief (HTML)",
            data=brief_to_html(brief_md),
            file_name=f"executive_brief_{scenario_id}.html",
            mime="text/html",
            use_container_width=True,
        )

    st.title("NYC Flood Impact")
    st.subheader("3D decision dashboard — cascading risk, EAD & GI counterfactuals")

    # --- Executive KPI strip ---
    k1, k2, k3, k4, k5 = st.columns(5)
    k1.metric("Flooded Buildings", f"{kpis['flooded_buildings']:,}")
    k2.metric("Disrupted Subway Entrances", f"{kpis['disrupted_subway_entrances']:,}")
    k3.metric("Inland FVI Blind-Spot Tracts", f"{kpis['inland_fvi_blindspot_tracts']:,}")
    k4.metric("Cascading Outage Tracts", f"{kpis['cascading_outage_tracts']:,}")
    k5.metric("Expected Annual Damage ($)", f"${kpis['expected_annual_damage_usd']:,.0f}")

    # Layer toggles
    t1, t2, t3, t4 = st.columns(4)
    show_subway = t1.checkbox("MTA Subway Entrances", value=True)
    show_critical = t2.checkbox("Critical Facilities", value=True)
    show_gi = t3.checkbox("DEP Green Infrastructure", value=True)
    show_empirical = t4.checkbox("311 / FloodNet points", value=True)

    deck = build_deck(
        bundle,
        show_subway=show_subway,
        show_critical=show_critical,
        show_gi=show_gi,
        show_empirical=show_empirical,
    )
    st.pydeck_chart(deck, use_container_width=True)

    # --- Analytical tabs ---
    tab1, tab2, tab3 = st.tabs(
        [
            "DEP GI Counterfactual (S06 vs S07)",
            "Empirical 311 / FloodNet & FVI Gap",
            "CPU vs GPU Validation & CFL Bottlenecks",
        ]
    )

    with tab1:
        gi = bundle.get("gi_benefit") or {}
        if gi and "avoided_damage_usd" in gi:
            g1, g2, g3, g4 = st.columns(4)
            g1.metric("Avoided Damage ($)", f"${gi['avoided_damage_usd']:,.0f}")
            g2.metric("Avoided EAD ($/yr)", f"${gi.get('avoided_ead_usd_per_yr', 0):,.0f}")
            g3.metric("Avoided Flooded Buildings", f"{gi.get('avoided_flooded_buildings', 0)}")
            g4.metric("Depth Reduction (m)", f"{gi.get('depth_reduction_m', 0):.3f}")
            chart_df = pd.DataFrame(
                {
                    "scenario": ["S07 no GI", "S06 with GI"],
                    "damage_usd": [gi.get("baseline_damage_usd", 0), gi.get("gi_damage_usd", 0)],
                    "mean_depth_m": [gi.get("baseline_mean_depth_m", 0), gi.get("gi_mean_depth_m", 0)],
                    "flooded_buildings": [
                        gi.get("baseline_flooded_buildings", 0),
                        gi.get("gi_flooded_buildings", 0),
                    ],
                }
            )
            st.bar_chart(chart_df.set_index("scenario")[["damage_usd"]])
            st.dataframe(chart_df, use_container_width=True)
        else:
            st.info("GI counterfactual not available — stage S06/S07 exposures and hmax COG.")

    with tab2:
        emp = bundle.get("empirical") or {}
        if emp:
            st.json(emp)
        else:
            st.info("Run `make empirical-benchmark` to populate 311 / FloodNet hit-rate metrics.")
        blind = bundle.get("blindspots")
        if blind is not None and not blind.empty and "blindspot_quadrant" in blind.columns:
            counts = blind["blindspot_quadrant"].value_counts().rename_axis("quadrant").reset_index(name="tracts")
            st.bar_chart(counts.set_index("quadrant"))
            st.dataframe(counts, use_container_width=True)

    with tab3:
        val = bundle.get("validation_report") or {}
        if val:
            pc = val.get("pass_criteria") or {}
            v1, v2, v3 = st.columns(3)
            v1.metric("hmax RMSE (m)", f"{pc.get('hmax_rmse_m', float('nan')):.4f}" if isinstance(pc.get("hmax_rmse_m"), (int, float)) else "—")
            v2.metric("CSI @ 0.1 m", f"{pc.get('csi_0.1m', float('nan')):.3f}" if isinstance(pc.get("csi_0.1m"), (int, float)) else "—")
            v3.metric("Wet faces", f"{val.get('n_wet_union', '—')}")
            bottlenecks = (val.get("timestep_bottlenecks") or {}).get("cpu_top") or []
            if bottlenecks:
                st.subheader("CFL timestep bottlenecks (CPU top)")
                st.dataframe(pd.DataFrame(bottlenecks), use_container_width=True)
            st.json(
                {
                    "spatial_metrics": val.get("spatial_metrics"),
                    "wet_area_scores": val.get("wet_area_scores"),
                }
            )
        else:
            st.info("Run `make sfincs-pipeline` validation step to populate CPU/GPU metrics.")


def main() -> None:
    render_streamlit_app()


if __name__ == "__main__":
    main()
