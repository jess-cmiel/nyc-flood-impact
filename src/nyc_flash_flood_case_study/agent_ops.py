"""Agentic operations contracts: recommendations with citations.

The ops agent proposes interventions, staging, and routing. Humans acknowledge
safety-critical actions. LLM / NIM wiring is roadmap; this module owns the brief.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Literal


Priority = Literal["low", "medium", "high", "critical"]


@dataclass
class EvidenceRef:
    """Pointer to a model artifact or observation the agent relied on."""

    kind: Literal[
        "susceptibility",
        "factor",
        "mrms",
        "cosmos",
        "three11",
        "floodnet",
        "swmm",
        "scenario_diff",
        "scene",
        "equity",
    ]
    ref_id: str
    summary: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class Recommendation:
    action: str
    where: str
    when: str
    why: str
    priority: Priority = "medium"
    expected_effect: str = ""
    intervention_kind: str | None = None
    citations: list[EvidenceRef] = field(default_factory=list)

    def validate(self) -> None:
        if not self.citations:
            raise ValueError("Every recommendation must cite at least one EvidenceRef.")
        if self.priority not in {"low", "medium", "high", "critical"}:
            raise ValueError(f"Unsupported priority {self.priority!r}")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class OpsBrief:
    """Human-facing agent output for the map/twin glass."""

    situation_summary: str
    evidence: list[EvidenceRef] = field(default_factory=list)
    recommendations: list[Recommendation] = field(default_factory=list)
    uncertainties: list[str] = field(default_factory=list)
    requires_human_ack: bool = True
    scene_intervention_set_id: str = "baseline"

    def validate(self) -> None:
        if not self.requires_human_ack:
            raise ValueError("Research modes must keep requires_human_ack=True.")
        for rec in self.recommendations:
            rec.validate()

    def to_dict(self) -> dict[str, Any]:
        self.validate()
        return asdict(self)


# Declared tool surface for an LLM/NIM agent bound to this product.
AGENT_TOOLS: tuple[dict[str, str], ...] = (
    {"name": "get_scene_state", "purpose": "Read map/twin SceneState (pose, lead, layers, interventions, learn/prep mode)."},
    {"name": "set_product_mode", "purpose": "Pivot SceneState between learn (past failures) and prep (future weather)."},
    {"name": "list_earth2_horizons", "purpose": "Show Earth-2 nowcast/short-range/ensemble ladder for the active mode."},
    {"name": "run_short_term_forecast", "purpose": "Trigger StormScope/FCN3/SFNO+CorrDiff blend for 0–24 h forcing."},
    {"name": "query_susceptibility", "purpose": "χ and factor breakdown for an AOI or asset."},
    {"name": "list_hotspots", "purpose": "Ranked susceptibility × precip hotspot cells."},
    {"name": "list_jeopardy", "purpose": "Cosmos people/infrastructure jeopardy pins."},
    {"name": "list_311_reports", "purpose": "Fetch flood-related 311 reports in an AOI / time window."},
    {"name": "triage_311_report", "purpose": "Score one 311 complaint with χ, sensors, Cosmos, equity context."},
    {"name": "rank_311_inbox", "purpose": "Return TriageQueue ranked by priority for human review."},
    {"name": "mine_failure_signatures", "purpose": "In learn mode, extract infrastructure FailureSignatures from a past event."},
    {"name": "apply_prep_priors", "purpose": "In prep mode, elevate assets with priors learned from past failures."},
    {"name": "propose_interventions", "purpose": "Filter intervention catalog by lead time and cost."},
    {"name": "run_intervention_scenario", "purpose": "Apply InterventionSet, re-sim, return ScenarioDiff."},
    {"name": "optimize_staging", "purpose": "cuOpt routing/staging given flooded-edge constraints."},
    {"name": "draft_ops_brief", "purpose": "Compose OpsBrief with citations for human review."},
)


def build_ops_brief(
    *,
    situation_summary: str,
    evidence: list[EvidenceRef],
    recommendations: list[Recommendation],
    uncertainties: list[str] | None = None,
    scene_intervention_set_id: str = "baseline",
) -> OpsBrief:
    brief = OpsBrief(
        situation_summary=situation_summary,
        evidence=list(evidence),
        recommendations=list(recommendations),
        uncertainties=list(uncertainties or []),
        requires_human_ack=True,
        scene_intervention_set_id=scene_intervention_set_id,
    )
    brief.validate()
    return brief


def example_tactical_brief() -> OpsBrief:
    """Illustrative brief for docs/tests — not live model output."""
    evidence = [
        EvidenceRef(
            kind="susceptibility",
            ref_id="chi_p90_lead12",
            summary="P90 susceptibility elevated over Jamaica corridor arterials at +12 h.",
        ),
        EvidenceRef(
            kind="cosmos",
            ref_id="bus_cam_Q53_20210901T2105Z",
            summary="Bus camera standing_water + stalled_vehicle; agrees with local χ.",
        ),
        EvidenceRef(
            kind="three11",
            ref_id="311-52103412",
            summary="Street Flooding (SJ) cluster; triage score 81 (critical) near subway entrance.",
        ),
    ]
    recommendations = [
        Recommendation(
            action="Prioritize field check on top-ranked 311 cluster",
            where="South Queens arterial; unique_key 311-52103412 and neighbors",
            when="Immediate human review of TriageQueue critical tier",
            why="High χ + street flooding descriptor + critical asset proximity + Cosmos water.",
            priority="critical",
            expected_effect="Collapse duplicate complaints into one verified incident for staging.",
            intervention_kind="drainage_ops",
            citations=[evidence[0], evidence[2]],
        ),
        Recommendation(
            action="Stage two trailer pumps and clean catch basins",
            where="South Queens arterial segment near focus hotspot",
            when="Before +6 to +12 h lead window",
            why="High runoff + drainage deficit factors; Cosmos confirms standing water.",
            priority="high",
            expected_effect="Lower local χ and reduce disrupted road-km in factor-stack re-sim.",
            intervention_kind="temporary_pump",
            citations=evidence[:2],
        ),
        Recommendation(
            action="Reroute local bus away from impassable segment",
            where="Same corridor; exposure_control",
            when="Immediate once human-acked",
            why="Cosmos jeopardy labels include stalled_vehicle / impassable.",
            priority="critical",
            expected_effect="Reduce people-jeopardy exposure pending hydraulic relief.",
            intervention_kind="exposure_control",
            citations=[evidence[1]],
        ),
    ]
    return build_ops_brief(
        situation_summary=(
            "Tactical window: Earth-2 precip peak near +12 h with high χ along lowland "
            "arterials. 311 inbox shows a critical Street Flooding cluster; Cosmos bus-cam "
            "corroborates standing water."
        ),
        evidence=evidence,
        recommendations=recommendations,
        uncertainties=[
            "Ensemble spread still wide west of the bay.",
            "Factor-stack re-sim only; SWMM tier not yet run for this AOI.",
            "311 underreporting possible in adjacent high-χ tracts with few complaints.",
        ],
    )


__all__ = [
    "AGENT_TOOLS",
    "EvidenceRef",
    "OpsBrief",
    "Priority",
    "Recommendation",
    "build_ops_brief",
    "example_tactical_brief",
]
