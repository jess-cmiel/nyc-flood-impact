"""NVIDIA Cosmos 3 perception contracts for camera corroboration.

City / bus / curb cameras feed a Cosmos 3 VLM (or Edge realtime variant). This
module defines observation and jeopardy schemas — not a live video pipeline.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Literal


CameraPlatform = Literal["bus", "curb", "fixed", "other"]
SimAgreement = Literal["supports", "conflicts", "outside_model_domain", "unknown"]
JeopardyLevel = Literal["none", "infrastructure", "people", "both"]

WATER_LABELS = frozenset(
    {
        "standing_water",
        "flowing_water",
        "impassable",
        "spray_or_splash",
        "dry",
    }
)
JEOPARDY_LABELS = frozenset(
    {
        "person_in_water",
        "stalled_vehicle",
        "flooded_stair_entrance",
        "crowd_near_water",
        "emergency_responder_on_scene",
    }
)


@dataclass
class CameraObservation:
    """One Cosmos 3 structured detection from a geolocated camera frame."""

    observation_id: str
    camera_id: str
    platform: CameraPlatform
    timestamp_utc: str
    lon: float
    lat: float
    labels: list[str]
    confidence: float
    jeopardy: JeopardyLevel = "none"
    caption: str = ""
    sim_agreement: SimAgreement = "unknown"
    local_susceptibility: float | None = None
    frame_uri: str | None = None  # optional redacted still
    metadata: dict[str, Any] = field(default_factory=dict)

    def validate(self) -> None:
        if not (0.0 <= self.confidence <= 1.0):
            raise ValueError("confidence must be in [0, 1]")
        if self.platform not in {"bus", "curb", "fixed", "other"}:
            raise ValueError(f"Unsupported platform {self.platform!r}")
        if self.jeopardy not in {"none", "infrastructure", "people", "both"}:
            raise ValueError(f"Unsupported jeopardy {self.jeopardy!r}")
        if self.sim_agreement not in {"supports", "conflicts", "outside_model_domain", "unknown"}:
            raise ValueError(f"Unsupported sim_agreement {self.sim_agreement!r}")
        if not self.labels:
            raise ValueError("labels must be non-empty")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class PerceptionDigest:
    """AOI rollup for map/twin evidence ribbons and the ops agent."""

    area_label: str
    n_observations: int
    n_water_positive: int
    n_conflicts: int
    n_people_jeopardy: int
    n_infrastructure_jeopardy: int
    mean_confidence: float
    observations: list[CameraObservation] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        return payload


def classify_sim_agreement(
    *,
    water_positive: bool,
    local_susceptibility: float | None,
    high_threshold: float = 0.7,
    low_threshold: float = 0.3,
) -> SimAgreement:
    """Compare a camera water call to local χ when available."""
    if local_susceptibility is None:
        return "unknown"
    if water_positive and local_susceptibility >= high_threshold:
        return "supports"
    if (not water_positive) and local_susceptibility <= low_threshold:
        return "supports"
    if water_positive and local_susceptibility <= low_threshold:
        return "conflicts"
    if (not water_positive) and local_susceptibility >= high_threshold:
        return "conflicts"
    return "outside_model_domain"


def is_water_positive(labels: list[str]) -> bool:
    return any(label in WATER_LABELS and label != "dry" for label in labels)


def infer_jeopardy(labels: list[str]) -> JeopardyLevel:
    people = any(
        label in {"person_in_water", "crowd_near_water", "emergency_responder_on_scene"}
        for label in labels
    )
    infra = any(label in {"stalled_vehicle", "flooded_stair_entrance", "impassable"} for label in labels)
    if people and infra:
        return "both"
    if people:
        return "people"
    if infra:
        return "infrastructure"
    return "none"


def digest_observations(area_label: str, observations: list[CameraObservation]) -> PerceptionDigest:
    for obs in observations:
        obs.validate()
    water_positive = [obs for obs in observations if is_water_positive(obs.labels)]
    conflicts = [obs for obs in observations if obs.sim_agreement == "conflicts"]
    people = [obs for obs in observations if obs.jeopardy in {"people", "both"}]
    infra = [obs for obs in observations if obs.jeopardy in {"infrastructure", "both"}]
    mean_confidence = (
        float(sum(obs.confidence for obs in observations) / len(observations)) if observations else 0.0
    )
    return PerceptionDigest(
        area_label=area_label,
        n_observations=len(observations),
        n_water_positive=len(water_positive),
        n_conflicts=len(conflicts),
        n_people_jeopardy=len(people),
        n_infrastructure_jeopardy=len(infra),
        mean_confidence=mean_confidence,
        observations=list(observations),
    )


def cosmos_product_notes() -> dict[str, str]:
    """Document intended Cosmos 3 roles for operators and reviewers."""
    return {
        "primary": (
            "Use Cosmos 3 as a vision-language / omnimodel layer over policy-gated "
            "bus, curb, and fixed cameras to detect water and jeopardy, caption evidence, "
            "and score agreement with susceptibility hotspots."
        ),
        "realtime": "Prefer Cosmos 3 Edge (or equivalent NIM) for low-latency curb/bus inference.",
        "optional_synth": (
            "Optional: Cosmos world-generation variants can synthesize rare flood viewpoints "
            "to augment detector training — never as ground truth for live ops."
        ),
        "governance": (
            "Redact faces/plates; retain minimal raw video; human acknowledgment required "
            "before dispatch from camera evidence alone."
        ),
    }


__all__ = [
    "JEOPARDY_LABELS",
    "WATER_LABELS",
    "CameraObservation",
    "CameraPlatform",
    "JeopardyLevel",
    "PerceptionDigest",
    "SimAgreement",
    "classify_sim_agreement",
    "cosmos_product_notes",
    "digest_observations",
    "infer_jeopardy",
    "is_water_positive",
]
