"""Map ⇄ digital twin shared scene contracts.

Runtime Omniverse wiring is roadmap; these types define the pivot API so the
bird's-eye map and street-canyon twin stay one SceneState.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Literal  # Any used by _copy_scenario_fields overrides


ViewMode = Literal["map", "twin"]
ProductMode = Literal["learn", "prep"]


@dataclass
class GeoPose:
    """Shared geospatial camera / map pose."""

    lon: float
    lat: float
    heading_deg: float = 0.0
    elevation_m: float = 50.0
    zoom: float | None = None  # map-only convenience

    def validate(self) -> None:
        if not (-180.0 <= self.lon <= 180.0 and -90.0 <= self.lat <= 90.0):
            raise ValueError(f"Invalid lon/lat: ({self.lon}, {self.lat})")


@dataclass
class SceneState:
    """Single source of truth for map and twin views."""

    view: ViewMode = "map"
    product_mode: ProductMode = "prep"
    pose: GeoPose = field(default_factory=lambda: GeoPose(lon=-73.82, lat=40.66, zoom=12.0))
    lead_hours: float = 12.0
    ensemble_id: str = "mean"
    forecast_horizon: str = "short_range"  # nowcast | short_range | ...
    layers: list[str] = field(
        default_factory=lambda: ["precip", "susceptibility", "hotspots", "311"]
    )
    intervention_set_id: str = "baseline"
    focus_asset_id: str | None = None
    active_prior_ids: list[str] = field(default_factory=list)
    notes: str = ""

    def validate(self) -> None:
        if self.view not in {"map", "twin"}:
            raise ValueError(f"Unsupported view {self.view!r}")
        if self.product_mode not in {"learn", "prep"}:
            raise ValueError(f"Unsupported product_mode {self.product_mode!r}")
        if self.lead_hours < 0:
            raise ValueError("lead_hours must be non-negative")
        self.pose.validate()

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "SceneState":
        pose_payload = dict(payload.get("pose") or {})
        pose = GeoPose(**pose_payload) if pose_payload else GeoPose(lon=-73.82, lat=40.66)
        state = cls(
            view=payload.get("view", "map"),
            product_mode=payload.get("product_mode", "prep"),
            pose=pose,
            lead_hours=float(payload.get("lead_hours", 12.0)),
            ensemble_id=str(payload.get("ensemble_id", "mean")),
            forecast_horizon=str(payload.get("forecast_horizon", "short_range")),
            layers=list(payload.get("layers") or ["precip", "susceptibility", "hotspots", "311"]),
            intervention_set_id=str(payload.get("intervention_set_id", "baseline")),
            focus_asset_id=payload.get("focus_asset_id"),
            active_prior_ids=list(payload.get("active_prior_ids") or []),
            notes=str(payload.get("notes") or ""),
        )
        state.validate()
        return state


def _copy_scenario_fields(state: SceneState, **overrides: Any) -> SceneState:
    payload = {
        "view": state.view,
        "product_mode": state.product_mode,
        "pose": state.pose,
        "lead_hours": state.lead_hours,
        "ensemble_id": state.ensemble_id,
        "forecast_horizon": state.forecast_horizon,
        "layers": list(state.layers),
        "intervention_set_id": state.intervention_set_id,
        "focus_asset_id": state.focus_asset_id,
        "active_prior_ids": list(state.active_prior_ids),
        "notes": state.notes,
    }
    payload.update(overrides)
    next_state = SceneState(**payload)
    next_state.validate()
    return next_state


def pivot_to_twin(
    state: SceneState,
    *,
    lon: float | None = None,
    lat: float | None = None,
    focus_asset_id: str | None = None,
    elevation_m: float = 12.0,
) -> SceneState:
    """Enter street twin while preserving lead/ensemble/interventions/layers."""
    state.validate()
    pose = GeoPose(
        lon=state.pose.lon if lon is None else lon,
        lat=state.pose.lat if lat is None else lat,
        heading_deg=state.pose.heading_deg,
        elevation_m=elevation_m,
        zoom=None,
    )
    return _copy_scenario_fields(
        state,
        view="twin",
        pose=pose,
        focus_asset_id=focus_asset_id if focus_asset_id is not None else state.focus_asset_id,
    )


def pivot_to_map(state: SceneState, *, zoom: float = 14.0) -> SceneState:
    """Return to bird's-eye map from twin with the same scenario context."""
    state.validate()
    pose = GeoPose(
        lon=state.pose.lon,
        lat=state.pose.lat,
        heading_deg=state.pose.heading_deg,
        elevation_m=state.pose.elevation_m,
        zoom=zoom,
    )
    return _copy_scenario_fields(state, view="map", pose=pose)


def pivot_product_mode(state: SceneState, mode: ProductMode) -> SceneState:
    """Flip Learn ↔ Prep while keeping geospatial/scenario context."""
    from .earth2_horizons import pivot_mode

    plan = pivot_mode(mode)
    return _copy_scenario_fields(
        state,
        product_mode=mode,
        forecast_horizon=plan.primary_horizon,
        notes=(state.notes + f" | mode→{mode}").strip(" |"),
    )


__all__ = [
    "GeoPose",
    "ProductMode",
    "SceneState",
    "ViewMode",
    "pivot_product_mode",
    "pivot_to_map",
    "pivot_to_twin",
]
