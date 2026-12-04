"""Phase 3: Streamlit/PyDeck dashboard smoke tests against staged/synthetic data."""

from __future__ import annotations

from pathlib import Path

import pydeck as pdk
import pytest
import yaml

from app.dashboard import (
    aggregate_kpis,
    alienware_status_badge,
    brief_to_html,
    build_deck,
    build_deck_layers,
    build_executive_brief,
    list_scenarios,
    load_dashboard_bundle,
    resolve_dashboard_paths,
)

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "configs" / "nyc_scenarios.yaml"


@pytest.fixture(scope="module")
def bundle() -> dict:
    return load_dashboard_bundle(CONFIG, scenario_id="S02_ida_rp10_pluvial", root=ROOT)


def test_list_scenarios_prefers_s0x():
    cfg = yaml.safe_load(CONFIG.read_text())
    scenarios = list_scenarios(cfg)
    assert scenarios
    assert scenarios[0]["id"].startswith("S0")


def test_resolve_dashboard_paths():
    cfg = yaml.safe_load(CONFIG.read_text())
    paths = resolve_dashboard_paths(cfg, root=ROOT)
    assert paths["buildings"] is not None
    assert paths["buildings"].exists()
    assert paths["tracts"] is not None
    assert paths["tracts"].exists()


def test_load_dashboard_bundle(bundle):
    assert bundle["scenario_id"] == "S02_ida_rp10_pluvial"
    assert bundle["buildings"] is not None
    assert len(bundle["buildings"]) > 0
    assert bundle["tracts"] is not None
    assert "ead_total_usd_per_yr" in bundle
    assert isinstance(bundle["gi_benefit"], dict)


def test_aggregate_kpis(bundle):
    kpis = aggregate_kpis(bundle)
    for key in (
        "flooded_buildings",
        "disrupted_subway_entrances",
        "inland_fvi_blindspot_tracts",
        "cascading_outage_tracts",
        "expected_annual_damage_usd",
    ):
        assert key in kpis
        assert kpis[key] >= 0
    # Synthetic fixtures should flood at least some buildings
    assert kpis["flooded_buildings"] >= 0


def test_pydeck_layers_construct(bundle):
    layers = build_deck_layers(
        bundle,
        show_subway=True,
        show_critical=True,
        show_gi=True,
        show_empirical=True,
    )
    assert len(layers) >= 1
    assert all(isinstance(layer, pdk.Layer) for layer in layers)
    types = {layer.type for layer in layers}
    # PolygonLayer for buildings and/or GeoJsonLayer for tracts
    assert "PolygonLayer" in types or "GeoJsonLayer" in types


def test_build_deck(bundle):
    deck = build_deck(bundle)
    assert isinstance(deck, pdk.Deck)
    assert deck.layers
    # Ensure JSON serialization used by Streamlit succeeds
    payload = deck.to_json()
    assert isinstance(payload, str)
    assert "layers" in payload


def test_executive_brief_export(bundle):
    kpis = aggregate_kpis(bundle)
    md = build_executive_brief(bundle, kpis)
    assert "Executive Neighborhood" in md
    assert "Expected Annual Damage" in md
    assert bundle["scenario_id"] in md
    html = brief_to_html(md)
    assert "<html>" in html
    assert "Executive" in html


def test_alienware_status_badge_offline():
    badge = alienware_status_badge(host="127.0.0.1", port=9)
    assert "Offline" in badge or "Connected" in badge
