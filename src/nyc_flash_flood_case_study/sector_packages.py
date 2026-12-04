"""Multi-sector product packages on one technical spine.

Same Earth-2 → χ → twin → agent core; different buyers, outputs, and skins.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Literal


SectorId = Literal[
    "gov_planning",
    "emergency_response",
    "real_estate",
    "insurance",
    "transit_utilities",
    "lending_capital",
]


@dataclass(frozen=True)
class SectorPackage:
    """Advertisable vertical package — features are selections over the shared stack."""

    sector_id: SectorId
    market_name: str
    buyer: str
    pitch: str
    primary_modes: list[str]
    featured_capabilities: list[str]
    headline_outputs: list[str]
    api_hooks: list[str]
    role_skin: str
    compliance_notes: str
    differentiator: str
    adjacent_upsells: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


SECTOR_PACKAGES: tuple[SectorPackage, ...] = (
    SectorPackage(
        sector_id="gov_planning",
        market_name="Government planning & capital programs",
        buyer="City planning, DEP/DOT capital, resilience offices, MPO staff",
        pitch=(
            "Stress-test green infrastructure and conveyance portfolios against "
            "Earth-2 counterfactuals — then prove equity-weighted risk reduction."
        ),
        primary_modes=["learn", "prep"],
        featured_capabilities=[
            "HENS / planning ensembles",
            "Intervention before/after studio",
            "Equity & silence maps",
            "2035 capital planning vignettes",
            "Learn-mode failure signatures from past storms",
        ],
        headline_outputs=[
            "Scenario comparison decks (baseline vs GI packages)",
            "Tract-level residual risk & equity scores",
            "Prioritized CIP candidate list with Δχ / disruption metrics",
        ],
        api_hooks=["scenarios", "interventions", "equity_layers", "export_geojson"],
        role_skin="planner",
        compliance_notes="Decision support for planning — not a substitute for certified engineering design.",
        differentiator="Event-conditional AI weather + editable city interventions, not static FEMA panels.",
        adjacent_upsells=["emergency_response", "transit_utilities"],
    ),
    SectorPackage(
        sector_id="emergency_response",
        market_name="Emergency management & field response",
        buyer="OEM/NYCEM-style EOCs, FDNY/DOT/DEP ops, incident commanders",
        pitch=(
            "See where the next 0–24 h will hit, triage 311, stage pumps with cuOpt, "
            "and corroborate with FloodNet + cameras — in one Learn↔Prep twin."
        ),
        primary_modes=["prep"],
        featured_capabilities=[
            "StormScope nowcast + FCN3/SFNO short-range ladder",
            "311 triage inbox",
            "Cosmos jeopardy + FloodNet depths",
            "OpsBrief agent + cuOpt staging",
            "Field one-thumb mode + collab camera handoff",
        ],
        headline_outputs=[
            "Live/near-live hotspot & triage boards",
            "Pump/crew staging plans with citations",
            "Shared SceneState links for multi-agency calls",
        ],
        api_hooks=["nowcast", "triage_queue", "ops_brief", "staging_routes", "jeopardy"],
        role_skin="ops",
        compliance_notes="Human acknowledgment required; not an autonomous public warning system.",
        differentiator="Forecast→impact→dispatch loop with explainable triage, not a rain map alone.",
        adjacent_upsells=["gov_planning", "transit_utilities"],
    ),
    SectorPackage(
        sector_id="real_estate",
        market_name="Real estate development & property operations",
        buyer="Developers, asset managers, property insurers' clients, REITs, brokers",
        pitch=(
            "Show investors and tenants event-conditional flood storylines at the parcel "
            "and street canyon — plus mitigation what-ifs that change the narrative."
        ),
        primary_modes=["learn", "prep"],
        featured_capabilities=[
            "My-block / parcel pin + twin dive",
            "Parcel exposure under short-range & counterfactual weather",
            "Intervention ROI vignettes (site drainage, barriers)",
            "Plain-language story exports for IC memos",
            "Landmark-first public-safe views",
        ],
        headline_outputs=[
            "Parcel dossier (χ under scenarios + nearby failures)",
            "15-second shareable story clips with attributions",
            "Mitigation option cards (cost class vs residual watch score)",
        ],
        api_hooks=["parcel_query", "story_export", "scenario_diff", "address_search"],
        role_skin="public",
        compliance_notes="Marketing and diligence aid — not a flood-insurance determination or appraisal.",
        differentiator="Street-canyon twin + intervention morphs beat flat flood-zone PDFs.",
        adjacent_upsells=["insurance", "lending_capital"],
    ),
    SectorPackage(
        sector_id="insurance",
        market_name="Insurance, reinsurance & parametric",
        buyer="Carriers, MGAs, reinsurers, municipal parametric buyers, brokers",
        pitch=(
            "Blend Earth-2 short-range ensembles with street evidence for portfolio "
            "situational awareness, claims surge hints, and transparent trigger research."
        ),
        primary_modes=["prep", "learn"],
        featured_capabilities=[
            "Ensemble P10/P90 χ & hotspot footprints",
            "Event replay calibration vs 311/FloodNet",
            "Portfolio pin layer (policy locations)",
            "Trigger research sandbox (depth/χ/area thresholds — experimental)",
            "Confidence veil & observation agreement",
        ],
        headline_outputs=[
            "Portfolio exposure rollups by lead time",
            "Probable claims-surge watchlist (non-binding)",
            "Hindcast validation packs for model committees",
        ],
        api_hooks=["portfolio_overlay", "ensemble_bands", "event_validation", "trigger_sandbox"],
        role_skin="analyst",
        compliance_notes=(
            "Research/situational tool — not a filed rating model or binding parametric trigger "
            "without actuarial certification and legal enablement."
        ),
        differentiator="Urban evidence fusion (sensors/cameras/311) on AI weather ensembles, not hazard grids alone.",
        adjacent_upsells=["real_estate", "lending_capital", "gov_planning"],
    ),
    SectorPackage(
        sector_id="transit_utilities",
        market_name="Transit, utilities & critical infrastructure",
        buyer="MTA/DOT ops, utilities, water/wastewater, telecom/power asset owners",
        pitch=(
            "Protect ridership-weighted stations, substations, and pump networks with "
            "failure priors from past storms and short-fuse prep watchlists."
        ),
        primary_modes=["learn", "prep"],
        featured_capabilities=[
            "Critical-asset & ridership exposure",
            "FailureSignature mining on entrances/pumps/substations",
            "PrepPrior watchlists tied to weather analogies",
            "Network-control interventions (closures, barriers)",
            "Power–flood coupling warnings (exploratory)",
        ],
        headline_outputs=[
            "Asset watchlist ranked by χ × ridership/criticality",
            "Pre-storm closure / barrier playbooks",
            "After-action asset performance cards",
        ],
        api_hooks=["asset_watchlist", "failure_signatures", "prep_priors", "network_controls"],
        role_skin="ops",
        compliance_notes="Operational decision support; integrate with existing SCADA/OT under agency policy.",
        differentiator="Learn↔Prep on the exact assets that stranded riders last time.",
        adjacent_upsells=["emergency_response", "gov_planning"],
    ),
    SectorPackage(
        sector_id="lending_capital",
        market_name="Banks, lenders & climate disclosure",
        buyer="CRE lenders, banks, asset managers, municipal finance",
        pitch=(
            "Attach event-conditional and counterfactual flood narratives to collateral "
            "and disclosure packs — with clear uncertainty, not false precision."
        ),
        primary_modes=["learn", "prep"],
        featured_capabilities=[
            "Collateral/portfolio geocode overlay",
            "Scenario stress (Ida-like / HENS tails)",
            "Uncertainty & validation disclosures",
            "Mitigation credit storytelling (intervention diffs)",
            "Exportable diligence appendices",
        ],
        headline_outputs=[
            "Loan/collateral flood narrative appendix",
            "Stress tables under named weather analogies",
            "Data lineage & limitation statements",
        ],
        api_hooks=["portfolio_overlay", "stress_table", "lineage_export", "scenario_diff"],
        role_skin="analyst",
        compliance_notes="Supports diligence/disclosure workflows — not a regulatory capital model by itself.",
        differentiator="Explainable urban factors + named Earth-2 storylines instead of opaque scores.",
        adjacent_upsells=["real_estate", "insurance"],
    ),
)


def get_package(sector_id: SectorId) -> SectorPackage:
    for package in SECTOR_PACKAGES:
        if package.sector_id == sector_id:
            return package
    raise KeyError(f"Unknown sector_id {sector_id!r}")


def pitch_sheet() -> list[dict[str, str]]:
    """Compact advertisable summary for decks / canvas."""
    return [
        {
            "sector": package.market_name,
            "pitch": package.pitch,
            "differentiator": package.differentiator,
        }
        for package in SECTOR_PACKAGES
    ]


def shared_spine_capabilities() -> list[str]:
    return [
        "Earth-2 forecast ladder (StormScope → FCN3/SFNO → CorrDiff)",
        "Explainable susceptibility factor stack",
        "Learn ↔ Prep product mode",
        "Map ⇄ digital twin SceneState",
        "Intervention re-sim loop",
        "311 triage + FloodNet/Cosmos evidence",
        "Agentic OpsBrief with citations",
        "Role skins + guided stories",
        "Multi-sector package skins",
    ]


PACKAGING_EXTRAS: tuple[dict[str, str], ...] = (
    {
        "id": "white_label_story",
        "title": "White-label story player",
        "unlocks": "Agency or REIT brand on guided Ida/future-storm tours.",
    },
    {
        "id": "portfolio_ingest",
        "title": "Portfolio CSV / API ingest",
        "unlocks": "Drop policy or property IDs; return watchlists and dossiers.",
    },
    {
        "id": "lineage_pdf",
        "title": "Audit / lineage PDF",
        "unlocks": "Every χ and triage score cites inputs for model committees.",
    },
    {
        "id": "sla_tiers",
        "title": "SLA tiers",
        "unlocks": "Research replay vs near-real-time prep (nowcast latency, retention).",
    },
    {
        "id": "partner_channels",
        "title": "Partner channels",
        "unlocks": "NVIDIA ecosystem, brokers, systems integrators for EOC GIS.",
    },
    {
        "id": "ar_field_kit",
        "title": "AR field kit add-on",
        "unlocks": "Phone AR street overlay for OEM/field and community meetings.",
    },
    {
        "id": "xr_drill_pack",
        "title": "XR drill pack",
        "unlocks": "Tabletop/evacuation rehearsal scenes for EOC training.",
    },
)


__all__ = [
    "PACKAGING_EXTRAS",
    "SECTOR_PACKAGES",
    "SectorId",
    "SectorPackage",
    "get_package",
    "pitch_sheet",
    "shared_spine_capabilities",
]
