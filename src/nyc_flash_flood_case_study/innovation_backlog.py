"""Structured innovation backlog beyond the v0–v4 committed spine.

Ideas are architecture-ready: status reflects whether they already appear in
PRODUCT_ARCHITECTURE.md as roadmap items vs newly researched additions.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Literal


Priority = Literal["high", "medium", "exploratory"]
Status = Literal["in_architecture", "new_research"]


@dataclass(frozen=True)
class InnovationIdea:
    idea_id: str
    title: str
    priority: Priority
    status: Status
    sectors: tuple[str, ...]
    summary: str
    nvidia_or_tech: str
    architecture_hook: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


INNOVATION_BACKLOG: tuple[InnovationIdea, ...] = (
    InnovationIdea(
        idea_id="floodnet_iot",
        title="FloodNet street-depth IoT layer",
        priority="high",
        status="in_architecture",
        sectors=("emergency_response", "gov_planning", "insurance"),
        summary="Minute-scale street inches for corroboration, triage, and surrogate labels.",
        nvidia_or_tech="RAPIDS ETL + map/twin pins",
        architecture_hook="§10.1",
    ),
    InnovationIdea(
        idea_id="multi_agent",
        title="Multi-agent specialization",
        priority="high",
        status="in_architecture",
        sectors=("emergency_response", "gov_planning"),
        summary="Triage / perception / scenario / staging agents under a coordinator.",
        nvidia_or_tech="NIM LLM tool-calling",
        architecture_hook="§10.2",
    ),
    InnovationIdea(
        idea_id="equity_silence",
        title="Equity & underreporting silence map",
        priority="high",
        status="in_architecture",
        sectors=("gov_planning", "emergency_response", "lending_capital"),
        summary="High χ + low 311 history elevates attention instead of mistaking silence for safety.",
        nvidia_or_tech="χ + demographic overlays",
        architecture_hook="§10.3",
    ),
    InnovationIdea(
        idea_id="ar_street_overlay",
        title="Phone AR street overlay",
        priority="high",
        status="new_research",
        sectors=("emergency_response", "real_estate", "gov_planning"),
        summary=(
            "Field crews and community meetings point a phone at the canyon and see χ / "
            "predicted ponding / PrepPriors as AR ghosts — JaxTwin-style living-shoreline AR "
            "adapted to flash-flood streets."
        ),
        nvidia_or_tech="Omniverse / mobile AR; optional Cosmos depth cues",
        architecture_hook="§10.11",
    ),
    InnovationIdea(
        idea_id="xr_drill_evac",
        title="XR tabletop & evacuation rehearsal",
        priority="medium",
        status="new_research",
        sectors=("emergency_response", "gov_planning", "transit_utilities"),
        summary=(
            "Immersive EOC drills and public VR walkthroughs of Ida-like pulses with "
            "agent-based evacuation flows (RIVERS / RESIST-style), tied to our twin SceneState."
        ),
        nvidia_or_tech="Omniverse XR + optional MATSim/ABM coupling",
        architecture_hook="§10.12",
    ),
    InnovationIdea(
        idea_id="community_codesign",
        title="Community co-design values layer",
        priority="high",
        status="new_research",
        sectors=("gov_planning", "real_estate"),
        summary=(
            "Residents mark what to protect (schools, gardens, basement homes) and rank "
            "intervention preferences — CHORUS-style, notably relevant to Jamaica Bay partners."
        ),
        nvidia_or_tech="Web twin + agent facilitation",
        architecture_hook="§10.13",
    ),
    InnovationIdea(
        idea_id="compound_flood",
        title="Compound flood modes (rain + tide + surge)",
        priority="high",
        status="new_research",
        sectors=("gov_planning", "insurance", "emergency_response"),
        summary=(
            "Extend forcing beyond pluvial χ to coincident tide/surge/backwater so coastal "
            "Queens events are not rain-only."
        ),
        nvidia_or_tech="Earth-2 atmospheres + coastal boundary conditions → SWMM/2D",
        architecture_hook="§10.14",
    ),
    InnovationIdea(
        idea_id="sar_water_extent",
        title="Sentinel-1 / SAR water-extent corroboration",
        priority="medium",
        status="new_research",
        sectors=("insurance", "gov_planning", "emergency_response"),
        summary=(
            "Post-event and cloudy-weather water footprints from SAR to validate χ hotspots "
            "and parametric research layers alongside MRMS/FloodNet."
        ),
        nvidia_or_tech="GPU SAR processing / RAPIDS; optional Earth-2 data IO",
        architecture_hook="§10.15",
    ),
    InnovationIdea(
        idea_id="continuous_scorecard",
        title="Continuous after-action scorecard",
        priority="medium",
        status="new_research",
        sectors=("gov_planning", "emergency_response", "insurance"),
        summary=(
            "Automated Learn-mode report each storm: predicted vs FloodNet/311/Cosmos, "
            "intervention Δ, equity gaps — feeds model trust and sales lineage PDFs."
        ),
        nvidia_or_tech="Agent draft + validation.py extensions",
        architecture_hook="§10.16",
    ),
    InnovationIdea(
        idea_id="federated_cities",
        title="Federated multi-city recipe packs",
        priority="exploratory",
        status="new_research",
        sectors=("gov_planning", "insurance", "lending_capital"),
        summary=(
            "Swap NYC recipes for other cities (DEM, 311-like feeds, StormScope domain) "
            "without forking the spine — white-label municipal expansion."
        ),
        nvidia_or_tech="Earth2Studio + CorrDiff domain packs",
        architecture_hook="§10.17",
    ),
    InnovationIdea(
        idea_id="nature_based_ar",
        title="Nature-based solution design sandbox",
        priority="medium",
        status="new_research",
        sectors=("gov_planning", "real_estate"),
        summary=(
            "Place wetlands, bioswales, living edges in twin/AR and compare cost, χ reduction, "
            "and co-benefits (heat, carbon proxies) — JaxTwin park-scale pattern."
        ),
        nvidia_or_tech="Omniverse gizmos + intervention re-sim",
        architecture_hook="§10.18",
    ),
    InnovationIdea(
        idea_id="parametric_partner_api",
        title="Parametric partner trigger research API",
        priority="medium",
        status="in_architecture",
        sectors=("insurance", "gov_planning"),
        summary="Non-binding area/depth/χ threshold sandbox for carriers; we stay data/UX.",
        nvidia_or_tech="Ensemble bands + FloodNet",
        architecture_hook="§15.2 / §15.5",
    ),
)


def ideas_by_priority(priority: Priority | None = None) -> list[InnovationIdea]:
    if priority is None:
        return list(INNOVATION_BACKLOG)
    return [idea for idea in INNOVATION_BACKLOG if idea.priority == priority]


def new_research_ideas() -> list[InnovationIdea]:
    return [idea for idea in INNOVATION_BACKLOG if idea.status == "new_research"]


def backlog_summary() -> list[dict[str, str]]:
    return [
        {
            "id": idea.idea_id,
            "title": idea.title,
            "priority": idea.priority,
            "status": idea.status,
            "hook": idea.architecture_hook,
        }
        for idea in INNOVATION_BACKLOG
    ]


__all__ = [
    "INNOVATION_BACKLOG",
    "InnovationIdea",
    "Priority",
    "Status",
    "backlog_summary",
    "ideas_by_priority",
    "new_research_ideas",
]
