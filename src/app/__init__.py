"""Interactive decision dashboard (Streamlit + PyDeck)."""

from .dashboard import (
    aggregate_kpis,
    build_deck_layers,
    build_executive_brief,
    load_dashboard_bundle,
)

__all__ = [
    "aggregate_kpis",
    "build_deck_layers",
    "build_executive_brief",
    "load_dashboard_bundle",
]
