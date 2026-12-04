"""Earth-2 forecast horizons and Learn ↔ Prep product-mode contracts.

Short-term forecasting uses more of the NVIDIA Earth-2 family than the current
FCN + PrecipitationAFNO Ida path. Learn mode mines past infrastructure failures;
Prep mode applies those priors to upcoming weather.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Literal


ProductMode = Literal["learn", "prep"]
HorizonBand = Literal["nowcast", "short_range", "medium_range", "seasonal_counterfactual"]


@dataclass(frozen=True)
class Earth2Component:
    """One Earth-2 / Earth2Studio building block in the forecast ladder."""

    component_id: str
    name: str
    horizon: HorizonBand
    lead_hours_min: float
    lead_hours_max: float
    role: str
    status: Literal["live_in_v0", "roadmap", "optional"]
    notes: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


EARTH2_FORECAST_LADDER: tuple[Earth2Component, ...] = (
    Earth2Component(
        component_id="stormscope_nowcast",
        name="Earth-2 Nowcasting (StormScope)",
        horizon="nowcast",
        lead_hours_min=0.0,
        lead_hours_max=6.0,
        role="Generative 0–6 h storm/precip evolution from radar/satellite-like fields.",
        status="roadmap",
        notes="Best fit for tactical 'next few hours' street flooding prep; blends into χ / triage.",
    ),
    Earth2Component(
        component_id="precip_afno",
        name="PrecipitationAFNO diagnostic",
        horizon="short_range",
        lead_hours_min=0.0,
        lead_hours_max=48.0,
        role="Derive precipitation from atmospheric state without retraining the backbone.",
        status="live_in_v0",
        notes="Used with FourCastNet on the Ida prototype path.",
    ),
    Earth2Component(
        component_id="fourcastnet_fcn3",
        name="FourCastNet / FCN3",
        horizon="short_range",
        lead_hours_min=6.0,
        lead_hours_max=360.0,
        role="Fast global/regional atmospheric rollout for 6 h–days ahead ensembles.",
        status="live_in_v0",
        notes="v0 uses FCN; FCN3 improves ensemble skill/stability for prep mode.",
    ),
    Earth2Component(
        component_id="sfno_ensemble",
        name="SFNO multi-checkpoint ensembles",
        horizon="short_range",
        lead_hours_min=6.0,
        lead_hours_max=168.0,
        role="Initial-condition + model uncertainty for probabilistic heavy precip.",
        status="roadmap",
        notes="Pairs with CorrDiff for short-range probabilistic urban forcing.",
    ),
    Earth2Component(
        component_id="corrdiff",
        name="CorrDiff (NIM)",
        horizon="short_range",
        lead_hours_min=0.0,
        lead_hours_max=72.0,
        role="Generative downscaling of coarse AI/NWP fields to km-scale NYC detail.",
        status="roadmap",
        notes="Bridge from ~0.25° Earth-2 cells to neighborhood-relevant structure.",
    ),
    Earth2Component(
        component_id="custom_diagnostic",
        name="PhysicsNeMo custom precip / urban diagnostic",
        horizon="short_range",
        lead_hours_min=0.0,
        lead_hours_max=48.0,
        role="Train NYC-specific diagnostics (intensity impulse, urban precip bias).",
        status="optional",
        notes="Improves short-fuse flashiness (J factor) beyond generic PrecipitationAFNO.",
    ),
    Earth2Component(
        component_id="hens_precip",
        name="HENS / PrecipHENS-style huge ensembles",
        horizon="seasonal_counterfactual",
        lead_hours_min=24.0,
        lead_hours_max=2688.0,
        role="Counterfactual seasons and planning extremes — not short-term ops.",
        status="roadmap",
        notes="Learn-mode stress tests and Prep-mode capital / playbook rehearsals.",
    ),
)


@dataclass
class FailureSignature:
    """What broke (or almost broke) in a past event — reusable as a prep prior."""

    signature_id: str
    event_id: str
    asset_id: str
    asset_type: str  # road, subway_entrance, catch_basin, pump, substation, ...
    lon: float
    lat: float
    failure_mode: str  # ponding, surcharge, closure, outage, trapped_vehicle, ...
    evidence: list[str] = field(default_factory=list)  # 311 keys, FloodNet ids, SWMM nodes
    chi_at_failure: float | None = None
    lead_hours_when_detectable: float | None = None
    notes: str = ""

    def validate(self) -> None:
        if not self.signature_id or not self.event_id or not self.asset_id:
            raise ValueError("signature_id, event_id, and asset_id are required")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class PrepPrior:
    """Learned weight / watchlist applied when similar weather is forecast."""

    prior_id: str
    source_signature_ids: list[str]
    asset_id: str
    watch_score: float  # 0–1 elevated attention in prep mode
    recommended_preposition: str
    weather_analogy: str  # e.g. "Ida-like +12 h intense 6 h pulse"
    citations: list[str] = field(default_factory=list)

    def validate(self) -> None:
        if not (0.0 <= self.watch_score <= 1.0):
            raise ValueError("watch_score must be in [0, 1]")
        if not self.source_signature_ids:
            raise ValueError("PrepPrior must cite at least one FailureSignature id")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class HorizonPlan:
    """Which Earth-2 components feed the active product mode."""

    mode: ProductMode
    primary_horizon: HorizonBand
    components: list[str]
    objective: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def components_for_horizon(horizon: HorizonBand) -> list[Earth2Component]:
    return [component for component in EARTH2_FORECAST_LADDER if component.horizon == horizon]


def short_term_prep_plan() -> HorizonPlan:
    """Default stack for 'weather is coming in the next 0–24 h'."""
    return HorizonPlan(
        mode="prep",
        primary_horizon="nowcast",
        components=[
            "stormscope_nowcast",
            "fourcastnet_fcn3",
            "precip_afno",
            "sfno_ensemble",
            "corrdiff",
        ],
        objective=(
            "Blend 0–6 h StormScope nowcasts into 6–24 h FCN3/SFNO+CorrDiff ensembles, "
            "score χ and triage, and elevate assets with learned failure priors."
        ),
    )


def learn_from_past_plan() -> HorizonPlan:
    """Default stack for replaying past storms and extracting infrastructure failures."""
    return HorizonPlan(
        mode="learn",
        primary_horizon="short_range",
        components=["fourcastnet_fcn3", "precip_afno", "corrdiff", "hens_precip"],
        objective=(
            "Hindcast / replay past events, align 311+FloodNet+SWMM+asset outages to χ, "
            "and mint FailureSignatures that become PrepPriors."
        ),
    )


def pivot_mode(mode: ProductMode) -> HorizonPlan:
    if mode == "prep":
        return short_term_prep_plan()
    if mode == "learn":
        return learn_from_past_plan()
    raise ValueError(f"Unsupported product mode {mode!r}")


def signatures_to_priors(signatures: list[FailureSignature], *, analogy: str) -> list[PrepPrior]:
    """Naive projection: each past failure becomes a watch prior for analogous weather."""
    priors: list[PrepPrior] = []
    for signature in signatures:
        signature.validate()
        watch = 0.55
        if signature.chi_at_failure is not None:
            watch = max(watch, min(1.0, 0.35 + 0.65 * float(signature.chi_at_failure)))
        if signature.failure_mode in {"outage", "trapped_vehicle", "surcharge"}:
            watch = min(1.0, watch + 0.1)
        priors.append(
            PrepPrior(
                prior_id=f"prior_{signature.signature_id}",
                source_signature_ids=[signature.signature_id],
                asset_id=signature.asset_id,
                watch_score=round(watch, 3),
                recommended_preposition=(
                    f"Pre-stage inspection/response near {signature.asset_type} "
                    f"({signature.failure_mode})"
                ),
                weather_analogy=analogy,
                citations=list(signature.evidence),
            )
        )
    for prior in priors:
        prior.validate()
    return priors


def ladder_summary() -> list[dict[str, Any]]:
    return [component.to_dict() for component in EARTH2_FORECAST_LADDER]


__all__ = [
    "EARTH2_FORECAST_LADDER",
    "Earth2Component",
    "FailureSignature",
    "HorizonBand",
    "HorizonPlan",
    "PrepPrior",
    "ProductMode",
    "components_for_horizon",
    "ladder_summary",
    "learn_from_past_plan",
    "pivot_mode",
    "short_term_prep_plan",
    "signatures_to_priors",
]
