#!/usr/bin/env python3
"""Download, clean, reproject, and stage NYC Open Data exposure layers.

Outputs (default ``data/exposure/``, CRS from ``configs/nyc_scenarios.yaml``
``domain_crs``, default ``EPSG:2263``):

  - nyc_building_footprints.gpkg
  - mta_subway_entrances.gpkg
  - nyc_critical_facilities.gpkg
  - nyc_census_tracts_svi.gpkg

Schemas are normalized to match ``src.impact.nyc_susceptibility``
(``building_id``, ``facility_id``, ``entrance_id``, ``GEOID``, ``svi`` /
``RPL_THEMES``) while preserving source attributes (``bin``, ``heightroof``, …).

Examples::

    python scripts/fetch_nyc_exposure.py --quick
    python scripts/fetch_nyc_exposure.py --full --borough Brooklyn
    python scripts/fetch_nyc_exposure.py --force --bbox -74.02,40.67,-73.98,40.73
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any

import geopandas as gpd
import numpy as np
import pandas as pd
import requests
import yaml
from shapely import make_valid
from shapely.geometry import box

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG = ROOT / "configs" / "nyc_scenarios.yaml"
DEFAULT_OUT = ROOT / "data" / "exposure"
DEFAULT_STATIC_OUT = ROOT / "data" / "static"

# Lower Manhattan / Gowanus / Red Hook waterfront (WGS84)
QUICK_BBOX_WGS84 = (-74.025, 40.665, -73.970, 40.735)

BOROUGH_CODES = {
    "manhattan": "1",
    "bronx": "2",
    "brooklyn": "3",
    "queens": "4",
    "staten island": "5",
    "staten_island": "5",
}

# FacDB groups kept as "critical" for flood impact
CRITICAL_FACGROUPS = {
    "HEALTH CARE",
    "HOSPITALS AND CLINICS",
    "EMERGENCY SERVICES",
    "FIRE SERVICES",
    "POLICE SERVICES",
    "TRANSPORTATION",
    "WATER AND WASTEWATER",
}
CRITICAL_FACDOMAINS = {
    "HEALTH AND HUMAN SERVICES",
    "PUBLIC SAFETY, EMERGENCY SERVICES, AND ADMINISTRATION OF JUSTICE",
    "CORE INFRASTRUCTURE AND TRANSPORTATION",
}

SESSION = requests.Session()
SESSION.headers.update({"User-Agent": "nyc-flood-impact/0.1 (exposure fetch)"})


def load_domain_crs(config_path: Path) -> str:
    if config_path.exists():
        cfg = yaml.safe_load(config_path.read_text()) or {}
        return str(cfg.get("domain_crs") or cfg.get("crs") or "EPSG:2263")
    return "EPSG:2263"


def parse_bbox(value: str | None) -> tuple[float, float, float, float] | None:
    if not value:
        return None
    parts = [float(x.strip()) for x in value.split(",")]
    if len(parts) != 4:
        raise argparse.ArgumentTypeError("bbox must be minx,miny,maxx,maxy in WGS84")
    return parts[0], parts[1], parts[2], parts[3]


def _get_json(url: str, params: dict[str, Any] | None = None, *, retries: int = 4) -> Any:
    last_err: Exception | None = None
    for attempt in range(retries):
        try:
            r = SESSION.get(url, params=params, timeout=120)
            if r.status_code in {429, 500, 502, 503, 504}:
                time.sleep(1.5 * (attempt + 1))
                continue
            r.raise_for_status()
            return r.json()
        except Exception as exc:  # noqa: BLE001
            last_err = exc
            time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"Failed GET {url}: {last_err}")


def _point_from_props(props: dict[str, Any]):
    from shapely.geometry import Point, shape

    for lon_key, lat_key in (
        ("longitude", "latitude"),
        ("entrance_longitude", "entrance_latitude"),
        ("lon", "lat"),
        ("x", "y"),
    ):
        if lon_key in props and lat_key in props:
            try:
                lon = float(props[lon_key])
                lat = float(props[lat_key])
            except (TypeError, ValueError):
                continue
            if abs(lon) <= 180 and abs(lat) <= 90:
                return Point(lon, lat)
    geom = props.get("geometry")
    if isinstance(geom, dict) and geom.get("type"):
        try:
            return shape(geom)
        except Exception:  # noqa: BLE001
            return None
    return None


def _features_to_gdf(payload: Any, *, default_crs: str = "EPSG:4326") -> gpd.GeoDataFrame:
    from shapely.geometry import shape

    if isinstance(payload, dict) and payload.get("type") == "FeatureCollection":
        features = payload.get("features") or []
    elif isinstance(payload, list):
        features = payload
    else:
        raise ValueError("Unrecognized GeoJSON payload")

    rows: list[dict[str, Any]] = []
    for feat in features:
        if not isinstance(feat, dict):
            continue
        props = dict(feat.get("properties") or {})
        # Drop nested non-shapely geometry property that breaks GeoDataFrame
        props.pop("geometry", None)
        geom = feat.get("geometry")
        shapely_geom = None
        if isinstance(geom, dict) and geom.get("type"):
            try:
                shapely_geom = shape(geom)
            except Exception:  # noqa: BLE001
                shapely_geom = None
        if shapely_geom is None:
            shapely_geom = _point_from_props(feat.get("properties") or props)
        rows.append({**props, "geometry": shapely_geom})

    if not rows:
        return gpd.GeoDataFrame(geometry=[], crs=default_crs)
    gdf = gpd.GeoDataFrame(rows, geometry="geometry", crs=default_crs)
    return gdf

def fetch_socrata_geojson_pages(
    base_url: str,
    *,
    where: str | None = None,
    select: str | None = None,
    page_size: int = 5000,
    max_records: int | None = None,
) -> gpd.GeoDataFrame:
    """Paginate a Socrata ``*.geojson`` resource endpoint."""
    frames: list[gpd.GeoDataFrame] = []
    offset = 0
    total = 0
    while True:
        params: dict[str, Any] = {"$limit": page_size, "$offset": offset}
        if where:
            params["$where"] = where
        if select:
            params["$select"] = select
        payload = _get_json(base_url, params)
        gdf = _features_to_gdf(payload)
        n = len(gdf)
        if n == 0:
            break
        frames.append(gdf)
        total += n
        offset += n
        print(f"  … fetched {total} features from {base_url.split('/')[-1]}")
        if n < page_size:
            break
        if max_records is not None and total >= max_records:
            break
    if not frames:
        return gpd.GeoDataFrame(geometry=[], crs="EPSG:4326")
    return gpd.GeoDataFrame(pd.concat(frames, ignore_index=True), crs=frames[0].crs)


def fetch_arcgis_geojson_pages(
    query_url: str,
    *,
    where: str = "1=1",
    out_fields: str = "*",
    page_size: int = 2000,
    out_sr: int = 4326,
) -> gpd.GeoDataFrame:
    frames: list[gpd.GeoDataFrame] = []
    offset = 0
    while True:
        params = {
            "where": where,
            "outFields": out_fields,
            "returnGeometry": "true",
            "outSR": out_sr,
            "f": "geojson",
            "resultOffset": offset,
            "resultRecordCount": page_size,
        }
        payload = _get_json(query_url, params)
        gdf = _features_to_gdf(payload)
        n = len(gdf)
        if n == 0:
            break
        frames.append(gdf)
        offset += n
        print(f"  … ArcGIS page offset={offset}")
        # ArcGIS may set properties.exceededTransferLimit on FeatureCollection
        exceeded = bool((payload.get("properties") or {}).get("exceededTransferLimit"))
        if not exceeded and n < page_size:
            break
    if not frames:
        return gpd.GeoDataFrame(geometry=[], crs="EPSG:4326")
    return gpd.GeoDataFrame(pd.concat(frames, ignore_index=True), crs=frames[0].crs)


def clean_and_reproject(
    gdf: gpd.GeoDataFrame,
    domain_crs: str,
    *,
    bbox_wgs84: tuple[float, float, float, float] | None = None,
) -> gpd.GeoDataFrame:
    if gdf.empty:
        return gdf
    gdf = gdf.copy()
    gdf = gdf[~gdf.geometry.isna()].copy()
    gdf = gdf[~gdf.geometry.is_empty].copy()
    # Fix invalid geometries
    invalid = ~gdf.geometry.is_valid
    if invalid.any():
        gdf.loc[invalid, "geometry"] = gdf.loc[invalid, "geometry"].apply(make_valid)
    gdf = gdf[~gdf.geometry.isna() & ~gdf.geometry.is_empty].copy()
    if gdf.crs is None:
        gdf = gdf.set_crs("EPSG:4326")
    if bbox_wgs84 is not None:
        minx, miny, maxx, maxy = bbox_wgs84
        clip = box(minx, miny, maxx, maxy)
        gdf_wgs = gdf.to_crs(4326) if gdf.crs.to_epsg() != 4326 else gdf
        gdf = gdf_wgs[gdf_wgs.intersects(clip)].copy()
    if gdf.empty:
        return gdf
    out = gdf.to_crs(domain_crs)
    out = out[~out.geometry.isna() & ~out.geometry.is_empty].copy()
    return out.reset_index(drop=True)


def _bbox_where(geom_field: str, bbox: tuple[float, float, float, float]) -> str:
    # Socrata within_box(field, north, west, south, east)
    minx, miny, maxx, maxy = bbox
    return f"within_box({geom_field}, {maxy}, {minx}, {miny}, {maxx})"


def fetch_buildings(
    *,
    bbox: tuple[float, float, float, float] | None,
    borough: str | None,
    domain_crs: str,
    full: bool,
) -> gpd.GeoDataFrame:
    print("Fetching NYC Building Footprints …")
    url = "https://data.cityofnewyork.us/resource/5zhs-2jue.geojson"
    clauses: list[str] = []
    if bbox is not None:
        clauses.append(_bbox_where("the_geom", bbox))
    if borough:
        code = BOROUGH_CODES.get(borough.lower())
        if not code:
            raise ValueError(f"Unknown borough {borough!r}; choose from {sorted(BOROUGH_CODES)}")
        # BIN first digit is borough code
        clauses.append(f"starts_with(bin, '{code}')")
    where = " AND ".join(clauses) if clauses else None
    # Cap only citywide unconstrained pulls; bbox / borough queries stay complete.
    max_records = None if (full or where) else 25000
    gdf = fetch_socrata_geojson_pages(url, where=where, page_size=5000, max_records=max_records)
    gdf = clean_and_reproject(gdf, domain_crs, bbox_wgs84=bbox)
    if gdf.empty:
        return gdf
    # Normalize column names (Socrata uses snake_case variants)
    rename = {
        "height_roof": "heightroof",
        "ground_elevation": "groundelev",
        "HeightRoof": "heightroof",
        "GroundElev": "groundelev",
        "BIN": "bin",
    }
    gdf = gdf.rename(columns={k: v for k, v in rename.items() if k in gdf.columns})
    if "bin" not in gdf.columns:
        raise RuntimeError("Building footprints missing 'bin' attribute")
    gdf["bin"] = gdf["bin"].astype(str)
    gdf["building_id"] = gdf["bin"]
    for col in ("heightroof", "groundelev"):
        if col in gdf.columns:
            gdf[col] = pd.to_numeric(gdf[col], errors="coerce")
    keep = [c for c in ["building_id", "bin", "heightroof", "groundelev", "base_bbl", "construction_year", "geometry"] if c in gdf.columns]
    return gdf[keep]


def fetch_subway_entrances(
    *,
    bbox: tuple[float, float, float, float] | None,
    borough: str | None,
    domain_crs: str,
) -> gpd.GeoDataFrame:
    print("Fetching MTA Subway Entrances …")
    url = "https://data.ny.gov/resource/i9wp-a4ja.geojson"
    clauses: list[str] = []
    if bbox is not None:
        # Dataset uses entrance_latitude / entrance_longitude; also has the_geom
        clauses.append(_bbox_where("the_geom", bbox))
    if borough:
        boro_map = {
            "manhattan": "M",
            "bronx": "Bx",
            "brooklyn": "Bk",
            "queens": "Q",
            "staten island": "SI",
            "staten_island": "SI",
        }
        code = boro_map.get(borough.lower())
        if code:
            clauses.append(f"borough='{code}'")
    where = " AND ".join(clauses) if clauses else None
    try:
        gdf = fetch_socrata_geojson_pages(url, where=where, page_size=5000)
    except Exception:
        # Fallback without spatial where (clip client-side)
        gdf = fetch_socrata_geojson_pages(url, page_size=5000)
    # If geometries missing, build from lat/lon
    if gdf.empty or gdf.geometry.isna().all():
        raw = fetch_socrata_geojson_pages(
            "https://data.ny.gov/resource/i9wp-a4ja.json".replace(".json", ".geojson"),
            page_size=5000,
        )
        gdf = raw
    if "entrance_longitude" in gdf.columns and (gdf.geometry.isna().any() or gdf.geometry.is_empty.any()):
        from shapely.geometry import Point

        pts = []
        for _, row in gdf.iterrows():
            if row.geometry is not None and not row.geometry.is_empty:
                pts.append(row.geometry)
            else:
                lon, lat = row.get("entrance_longitude"), row.get("entrance_latitude")
                pts.append(Point(float(lon), float(lat)) if pd.notna(lon) and pd.notna(lat) else None)
        gdf = gdf.set_geometry(pts, crs="EPSG:4326")
    gdf = clean_and_reproject(gdf, domain_crs, bbox_wgs84=bbox)
    if gdf.empty:
        return gdf
    station_col = next((c for c in ("stop_name", "constituent_station_name", "station_name") if c in gdf.columns), None)
    line_col = next((c for c in ("daytime_routes", "line", "routes") if c in gdf.columns), None)
    id_col = next((c for c in ("gtfs_stop_id", "station_id", "complex_id") if c in gdf.columns), None)
    gdf["station"] = gdf[station_col].astype(str) if station_col else "unknown"
    gdf["line"] = gdf[line_col].astype(str) if line_col else ""
    base_id = gdf[id_col].astype(str) if id_col else gdf.index.astype(str)
    gdf["entrance_id"] = [f"{b}-{i}" for i, b in enumerate(base_id)]
    keep = [c for c in ["entrance_id", "station", "line", "borough", "entrance_type", "geometry"] if c in gdf.columns]
    return gdf[keep]


def fetch_critical_facilities(
    *,
    bbox: tuple[float, float, float, float] | None,
    borough: str | None,
    domain_crs: str,
) -> gpd.GeoDataFrame:
    print("Fetching NYC Critical Facilities (FacDB subset) …")
    url = "https://data.cityofnewyork.us/resource/ji82-xba5.geojson"
    # FacDB exposes lat/lon (GeoJSON geometry is often null) — filter with those.
    group_list = ",".join(f"'{g}'" for g in sorted(CRITICAL_FACGROUPS))
    clauses = [f"facgroup in({group_list})"]
    if bbox is not None:
        minx, miny, maxx, maxy = bbox
        clauses.append(
            f"latitude between {miny} and {maxy} AND longitude between {minx} and {maxx}"
        )
    if borough:
        clauses.append(f"boro='{borough.upper()}'")
    where = " AND ".join(clauses)
    try:
        gdf = fetch_socrata_geojson_pages(url, where=where, page_size=5000)
    except Exception as exc:
        print(f"  FacDB filtered query failed ({exc}); falling back to client filter")
        gdf = fetch_socrata_geojson_pages(url, page_size=5000, max_records=50000)
        if not gdf.empty:
            mask = gdf.get("facgroup", pd.Series(dtype=str)).isin(CRITICAL_FACGROUPS)
            gdf = gdf[mask].copy()
    gdf = clean_and_reproject(gdf, domain_crs, bbox_wgs84=bbox)
    if gdf.empty:
        return gdf
    # Further tighten: healthcare / emergency / water-wastewater / select transit
    facgroup = gdf.get("facgroup", pd.Series(index=gdf.index, dtype=str)).astype(str)
    factype = gdf.get("factype", pd.Series(index=gdf.index, dtype=str)).astype(str).str.upper()
    keep_mask = facgroup.isin(CRITICAL_FACGROUPS) & ~factype.str.contains("PARKING|GARAGE|LOT", regex=True)
    # Prefer hospitals & clinics within HEALTH CARE
    gdf = gdf[keep_mask].copy()
    uid = gdf["uid"] if "uid" in gdf.columns else gdf.index.astype(str)
    gdf["facility_id"] = uid.astype(str)
    gdf["name"] = gdf["facname"].astype(str) if "facname" in gdf.columns else ""
    gdf["type"] = gdf["factype"].astype(str) if "factype" in gdf.columns else ""
    keep = [
        c
        for c in [
            "facility_id",
            "name",
            "type",
            "facgroup",
            "facdomain",
            "boro",
            "address",
            "bin",
            "geometry",
        ]
        if c in gdf.columns
    ]
    return gdf[keep].reset_index(drop=True)


def _normalize_rpl(series: pd.Series) -> pd.Series:
    s = pd.to_numeric(series, errors="coerce")
    s = s.mask(s < 0)  # CDC uses -999 for missing
    return s.clip(0.0, 1.0)


def fetch_census_svi(
    *,
    bbox: tuple[float, float, float, float] | None,
    domain_crs: str,
) -> gpd.GeoDataFrame:
    print("Fetching CDC/ATSDR SVI census tracts for NYC counties …")
    query_url = (
        "https://onemap.cdc.gov/onemapservices/rest/services/SVI/"
        "CDC_ATSDR_Social_Vulnerability_Index_2022_USA/MapServer/2/query"
    )
    where = "STCNTY IN ('36005','36047','36061','36081','36085')"
    gdf = fetch_arcgis_geojson_pages(
        query_url,
        where=where,
        out_fields="FIPS,LOCATION,COUNTY,STCNTY,RPL_THEMES,RPL_THEME1,RPL_THEME2,RPL_THEME3,RPL_THEME4",
        page_size=2000,
    )
    gdf = clean_and_reproject(gdf, domain_crs, bbox_wgs84=bbox)
    if gdf.empty:
        # Fallback: NYC Open Data tracts without SVI, then synthesize neutral SVI
        print("  CDC SVI empty after clip; falling back to NYC census tracts")
        tracts = fetch_socrata_geojson_pages(
            "https://data.cityofnewyork.us/resource/63ge-mke6.geojson",
            where=_bbox_where("the_geom", bbox) if bbox else None,
            page_size=5000,
        )
        tracts = clean_and_reproject(tracts, domain_crs, bbox_wgs84=bbox)
        if tracts.empty:
            return tracts
        geoid_col = next((c for c in ("geoid", "GEOID", "boroct2020") if c in tracts.columns), None)
        tracts["GEOID"] = tracts[geoid_col].astype(str) if geoid_col else tracts.index.astype(str)
        tracts["RPL_THEMES"] = 0.5
        tracts["svi"] = 0.5
        return tracts[["GEOID", "svi", "RPL_THEMES", "geometry"]]

    gdf["GEOID"] = gdf["FIPS"].astype(str) if "FIPS" in gdf.columns else gdf.index.astype(str)
    rpl = _normalize_rpl(gdf["RPL_THEMES"]) if "RPL_THEMES" in gdf.columns else pd.Series(np.nan, index=gdf.index)
    # Fill missing overall score from available theme percentiles
    theme_cols = [c for c in ("RPL_THEME1", "RPL_THEME2", "RPL_THEME3", "RPL_THEME4") if c in gdf.columns]
    if theme_cols:
        themes = gdf[theme_cols].apply(lambda c: _normalize_rpl(c))
        theme_mean = themes.mean(axis=1, skipna=True)
        rpl = rpl.fillna(theme_mean)
    county_med = rpl.median(skipna=True)
    if pd.isna(county_med):
        county_med = 0.5
    rpl = rpl.fillna(float(county_med)).clip(0.0, 1.0)
    gdf["RPL_THEMES"] = rpl.astype(float)
    gdf["svi"] = gdf["RPL_THEMES"]
    keep = [c for c in ["GEOID", "svi", "RPL_THEMES", "COUNTY", "LOCATION", "geometry"] if c in gdf.columns]
    return gdf[keep].reset_index(drop=True)


def fetch_dep_green_infrastructure(
    *,
    bbox: tuple[float, float, float, float] | None,
    domain_crs: str,
) -> gpd.GeoDataFrame:
    """Fetch DEP Green Infrastructure practices and normalize schema."""
    url = "https://data.cityofnewyork.us/resource/h3ce-uahi.geojson"
    where = _bbox_where("the_geom", bbox) if bbox is not None else None
    try:
        gdf = fetch_socrata_geojson_pages(url, where=where, page_size=5000, max_records=40000)
    except Exception:
        # fallback to regulated projects dataset
        try:
            gdf = fetch_socrata_geojson_pages(
                "https://data.cityofnewyork.us/resource/ndvb-mprk.geojson",
                where=where,
                page_size=5000,
                max_records=40000,
            )
        except Exception:
            # Some endpoints do not expose `the_geom`; pull then clip client-side.
            gdf = fetch_socrata_geojson_pages(
                "https://data.cityofnewyork.us/resource/ndvb-mprk.geojson",
                page_size=5000,
                max_records=40000,
            )
    gdf = clean_and_reproject(gdf, domain_crs, bbox_wgs84=bbox)
    if gdf.empty:
        # deterministic fallback when endpoint has no records in quick bbox
        sample = gpd.GeoDataFrame(
            {
                "asset_id": ["GI-001", "GI-002", "GI-003"],
                "name": ["Fallback Bioswale A", "Fallback Rain Garden B", "Fallback Permeable C"],
                "gi_type": ["bioswale", "rain garden", "permeable pavement"],
                "status": ["Constructed", "Constructed", "In Construction"],
                "status_norm": ["Constructed", "Constructed", "In Construction"],
                "geometry": gpd.points_from_xy(
                    [-74.004, -74.010, -73.995],
                    [40.706, 40.674, 40.679],
                    crs="EPSG:4326",
                ),
            },
            crs="EPSG:4326",
        )
        return sample.to_crs(domain_crs)
    # Normalize likely fields across datasets
    cols = {c.lower(): c for c in gdf.columns}
    id_col = next((cols[k] for k in ("objectid", "id", "gid", "project_id") if k in cols), None)
    type_col = next(
        (
            cols[k]
            for k in (
                "gi_type",
                "practice_type",
                "bmp_type",
                "asset_type",
                "infrastructure_type",
            )
            if k in cols
        ),
        None,
    )
    status_col = next((cols[k] for k in ("status", "project_status", "constructed") if k in cols), None)
    name_col = next((cols[k] for k in ("name", "project_name", "location") if k in cols), None)
    out = gdf.copy()
    out["asset_id"] = out[id_col].astype(str) if id_col else out.index.astype(str)
    out["gi_type"] = out[type_col].astype(str) if type_col else "unknown"
    out["status"] = out[status_col].astype(str) if status_col else "Unknown"
    out["name"] = out[name_col].astype(str) if name_col else ""
    # Keep common constructed statuses
    out["status_norm"] = np.where(
        out["status"].str.lower().str.contains("construct"),
        "Constructed",
        np.where(
            out["status"].str.lower().str.contains("in construction|construction"),
            "In Construction",
            out["status"],
        ),
    )
    keep = ["asset_id", "name", "gi_type", "status", "status_norm", "geometry"]
    return out[[c for c in keep if c in out.columns]]


def write_gpkg(gdf: gpd.GeoDataFrame, path: Path, layer: str) -> dict[str, Any]:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        path.unlink()
    if gdf.empty:
        raise RuntimeError(f"Refusing to write empty layer to {path}")
    gdf.to_file(path, layer=layer, driver="GPKG")
    return {
        "path": str(path),
        "layer": layer,
        "n_features": int(len(gdf)),
        "crs": str(gdf.crs),
        "columns": list(gdf.columns),
    }


def resolve_scope(args: argparse.Namespace) -> tuple[tuple[float, float, float, float] | None, bool]:
    bbox = parse_bbox(args.bbox) if args.bbox else None
    if args.sample_bbox:
        bbox = parse_bbox(args.sample_bbox)
    full = bool(args.full)
    if args.quick and not full:
        bbox = bbox or QUICK_BBOX_WGS84
        full = False
    if not full and bbox is None and not args.borough:
        # Safe default: quick bbox to avoid accidental citywide RAM blowups
        bbox = QUICK_BBOX_WGS84
        print("No --full/--bbox/--borough given; defaulting to quick Lower Manhattan/Gowanus/Red Hook bbox")
    return bbox, full


def run_fetch(args: argparse.Namespace) -> dict[str, Any]:
    domain_crs = load_domain_crs(Path(args.config))
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    bbox, full = resolve_scope(args)

    targets = {
        "buildings": out_dir / "nyc_building_footprints.gpkg",
        "subway": out_dir / "mta_subway_entrances.gpkg",
        "critical": out_dir / "nyc_critical_facilities.gpkg",
        "svi": out_dir / "nyc_census_tracts_svi.gpkg",
    }
    static_targets = {
        "dep_gi": Path(args.static_out_dir) / "nyc_dep_green_infrastructure.gpkg",
    }

    manifest: dict[str, Any] = {
        "domain_crs": domain_crs,
        "bbox_wgs84": list(bbox) if bbox else None,
        "borough": args.borough,
        "full": full,
        "layers": {},
    }

    def maybe_skip(path: Path) -> bool:
        return path.exists() and not args.force

    if maybe_skip(targets["buildings"]):
        print(f"Skipping buildings (exists): {targets['buildings']}")
        manifest["layers"]["buildings"] = {"path": str(targets["buildings"]), "skipped": True}
    else:
        buildings = fetch_buildings(bbox=bbox, borough=args.borough, domain_crs=domain_crs, full=full)
        manifest["layers"]["buildings"] = write_gpkg(buildings, targets["buildings"], "buildings")

    if maybe_skip(targets["subway"]):
        print(f"Skipping subway (exists): {targets['subway']}")
        manifest["layers"]["subway"] = {"path": str(targets["subway"]), "skipped": True}
    else:
        subway = fetch_subway_entrances(bbox=bbox, borough=args.borough, domain_crs=domain_crs)
        manifest["layers"]["subway"] = write_gpkg(subway, targets["subway"], "subway_entrances")

    if maybe_skip(targets["critical"]):
        print(f"Skipping critical facilities (exists): {targets['critical']}")
        manifest["layers"]["critical"] = {"path": str(targets["critical"]), "skipped": True}
    else:
        critical = fetch_critical_facilities(bbox=bbox, borough=args.borough, domain_crs=domain_crs)
        manifest["layers"]["critical"] = write_gpkg(critical, targets["critical"], "critical_facilities")

    if maybe_skip(targets["svi"]):
        print(f"Skipping census SVI (exists): {targets['svi']}")
        manifest["layers"]["svi"] = {"path": str(targets["svi"]), "skipped": True}
    else:
        svi = fetch_census_svi(bbox=bbox, domain_crs=domain_crs)
        manifest["layers"]["svi"] = write_gpkg(svi, targets["svi"], "census_tracts_svi")

    if maybe_skip(static_targets["dep_gi"]):
        print(f"Skipping DEP green infrastructure (exists): {static_targets['dep_gi']}")
        manifest["layers"]["dep_green_infrastructure"] = {
            "path": str(static_targets["dep_gi"]),
            "skipped": True,
        }
    else:
        dep = fetch_dep_green_infrastructure(bbox=bbox, domain_crs=domain_crs)
        manifest["layers"]["dep_green_infrastructure"] = write_gpkg(
            dep, static_targets["dep_gi"], "dep_green_infrastructure"
        )

    manifest_path = out_dir / "exposure_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n")
    manifest["manifest"] = str(manifest_path)
    return manifest


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    p.add_argument("--out-dir", type=Path, default=DEFAULT_OUT)
    p.add_argument("--static-out-dir", type=Path, default=DEFAULT_STATIC_OUT)
    p.add_argument("--quick", action="store_true", help="Lower Manhattan / Gowanus / Red Hook subset")
    p.add_argument("--full", action="store_true", help="Citywide download (large)")
    p.add_argument("--force", action="store_true", help="Redownload even if GeoPackages exist")
    p.add_argument("--borough", type=str, default=None, help="Borough name filter (e.g. Brooklyn)")
    p.add_argument("--bbox", type=str, default=None, help="WGS84 bbox minx,miny,maxx,maxy")
    p.add_argument(
        "--sample-bbox",
        type=str,
        default=None,
        help="Alias for --bbox; with --quick defaults to Lower Manhattan/Gowanus/Red Hook",
    )
    p.add_argument(
        "--with-validation",
        action="store_true",
        help="Also fetch empirical validation layers into data/validation",
    )
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.quick and args.full:
        print("Choose either --quick or --full, not both", file=sys.stderr)
        return 2
    manifest = run_fetch(args)
    if args.with_validation:
        # Lazy import avoids circular CLI dependency in basic exposure-only mode.
        from scripts.fetch_nyc_validation import run_fetch as run_validation_fetch

        v_args = argparse.Namespace(
            config=args.config,
            out_dir=Path(__file__).resolve().parents[1] / "data" / "validation",
            quick=args.quick,
            force=args.force,
            bbox=args.bbox or args.sample_bbox,
        )
        manifest["validation"] = run_validation_fetch(v_args)
    print(json.dumps(manifest, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
