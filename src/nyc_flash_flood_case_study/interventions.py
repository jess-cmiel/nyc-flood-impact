"""Intervention catalog and closed-loop re-simulation contracts.

Interventions mutate an editable city state; re-sim produces before/after diffs.
Full SWMM / PhysicsNeMo wiring is roadmap — this module owns the scenario API.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Literal
import uuid


InterventionKind = Literal[
    "green_storage",
    "drainage_ops",
    "temporary_pump",
    "conveyance",
    "network_control",
    "exposure_control",
]

SimTier = Literal["factor_stack", "surrogate", "swmm_full"]


@dataclass(frozen=True)
class Intervention:
    """One editable action in the city scenario."""

    kind: InterventionKind
    name: str
    lon: float
    lat: float
    radius_m: float = 150.0
    parameters: dict[str, float] = field(default_factory=dict)
    lead_time_hours: float = 6.0
    cost_class: Literal["low", "medium", "high"] = "medium"
    notes: str = ""

    def validate(self) -> None:
        if self.kind not in {
            "green_storage",
            "drainage_ops",
            "temporary_pump",
            "conveyance",
            "network_control",
            "exposure_control",
        }:
            raise ValueError(f"Unknown intervention kind {self.kind!r}")
        if self.radius_m <= 0:
            raise ValueError("radius_m must be positive")
        if self.lead_time_hours < 0:
            raise ValueError("lead_time_hours must be non-negative")


@dataclass
class InterventionSet:
    """Named bundle of interventions applied on top of baseline city state."""

    set_id: str
    label: str
    items: list[Intervention] = field(default_factory=list)
    baseline_set_id: str = "baseline"

    @classmethod
    def baseline(cls) -> "InterventionSet":
        return cls(set_id="baseline", label="As-built / no interventions", items=[])

    @classmethod
    def create(cls, label: str, items: list[Intervention] | None = None) -> "InterventionSet":
        bundle = cls(set_id=f"iset_{uuid.uuid4().hex[:10]}", label=label, items=list(items or []))
        for item in bundle.items:
            item.validate()
        return bundle

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ScenarioMetrics:
    mean_susceptibility: float
    hotspot_cell_count: int
    disrupted_road_km: float
    jeopardy_people_count: int = 0
    sim_tier: SimTier = "factor_stack"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ScenarioDiff:
    """Before/after comparison after an intervention re-sim."""

    before_set_id: str
    after_set_id: str
    before: ScenarioMetrics
    after: ScenarioMetrics
    delta_mean_susceptibility: float
    delta_hotspot_cell_count: int
    delta_disrupted_road_km: float
    delta_jeopardy_people_count: int
    sim_tier: SimTier
    interpretation: str = (
        "Scenario experiment only — not certified engineering design until calibrated."
    )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


# Default parameter hooks into the susceptibility / hydraulics stack.
KIND_MODEL_HOOKS: dict[InterventionKind, dict[str, str]] = {
    "green_storage": {
        "targets": "runoff,antecedent",
        "effect": "Reduce effective impervious / add local storage capacity.",
    },
    "drainage_ops": {
        "targets": "drainage_deficit",
        "effect": "Increase local drainage density (e.g. cleaned catch basins).",
    },
    "temporary_pump": {
        "targets": "swmm_outfall_capacity,local_sink",
        "effect": "Add temporary extraction capacity near staging point.",
    },
    "conveyance": {
        "targets": "swmm_conduit_capacity",
        "effect": "Increase conveyance in network model.",
    },
    "network_control": {
        "targets": "disruption_graph,exposure",
        "effect": "Close or protect network edges / entrances.",
    },
    "exposure_control": {
        "targets": "jeopardy_layer,cuopt_constraints",
        "effect": "Reduce people/asset exposure (reroute, dismiss, shelter).",
    },
}


def apply_intervention_factor_adjustments(
    factors: dict[str, Any],
    intervention_set: InterventionSet,
    *,
    cell_lon: float | None = None,
    cell_lat: float | None = None,
) -> dict[str, Any]:
    """Heuristic local factor adjustments for the fast re-sim tier.

    When cell coordinates are omitted, adjustments are applied globally as a
    conservative demo of catalog effects. Production code should mask by radius.
    """
    adjusted = {key: value for key, value in factors.items()}
    if not intervention_set.items:
        return adjusted

    # Import numpy lazily so contract imports stay light for schema-only consumers.
    import numpy as np

    for item in intervention_set.items:
        item.validate()
        scale = 1.0
        if cell_lon is not None and cell_lat is not None:
            # Presence-only gate for single-cell queries; rasters use full masks later.
            dist2 = (item.lon - cell_lon) ** 2 + (item.lat - cell_lat) ** 2
            radius_deg = max(item.radius_m, 1.0) / 111_320.0
            if dist2 > radius_deg**2:
                continue
            scale = 1.0

        if item.kind == "green_storage":
            reduction = float(item.parameters.get("impervious_reduction", 0.15)) * scale
            if "runoff" in adjusted:
                adjusted["runoff"] = np.clip(np.asarray(adjusted["runoff"]) * (1.0 - reduction), 0, 1)
        elif item.kind == "drainage_ops":
            improvement = float(item.parameters.get("drainage_improvement", 0.25)) * scale
            if "drainage_deficit" in adjusted:
                adjusted["drainage_deficit"] = np.clip(
                    np.asarray(adjusted["drainage_deficit"]) * (1.0 - improvement), 0, 1
                )
        elif item.kind == "temporary_pump":
            relief = float(item.parameters.get("local_relief", 0.1)) * scale
            if "runoff" in adjusted:
                adjusted["runoff"] = np.clip(np.asarray(adjusted["runoff"]) - relief, 0, 1)
    return adjusted


def diff_scenarios(before: ScenarioMetrics, after: ScenarioMetrics, *, before_set_id: str, after_set_id: str) -> ScenarioDiff:
    return ScenarioDiff(
        before_set_id=before_set_id,
        after_set_id=after_set_id,
        before=before,
        after=after,
        delta_mean_susceptibility=after.mean_susceptibility - before.mean_susceptibility,
        delta_hotspot_cell_count=after.hotspot_cell_count - before.hotspot_cell_count,
        delta_disrupted_road_km=after.disrupted_road_km - before.disrupted_road_km,
        delta_jeopardy_people_count=after.jeopardy_people_count - before.jeopardy_people_count,
        sim_tier=after.sim_tier,
    )


def catalog() -> list[dict[str, Any]]:
    """Human-facing intervention catalog with model hooks."""
    rows = []
    examples = {
        "green_storage": "Bioswale or temporary storage bladder",
        "drainage_ops": "Catch-basin cleaning surge",
        "temporary_pump": "Trailer-mounted pump staging",
        "conveyance": "Culvert / sewer capacity upgrade scenario",
        "network_control": "Road closure or subway entrance barrier",
        "exposure_control": "Bus reroute / early dismiss",
    }
    for kind, title in examples.items():
        rows.append(
            {
                "kind": kind,
                "example": title,
                **KIND_MODEL_HOOKS[kind],  # type: ignore[index]
            }
        )
    return rows


__all__ = [
    "KIND_MODEL_HOOKS",
    "Intervention",
    "InterventionKind",
    "InterventionSet",
    "ScenarioDiff",
    "ScenarioMetrics",
    "SimTier",
    "apply_intervention_factor_adjustments",
    "catalog",
    "diff_scenarios",
]
