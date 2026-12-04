"""NYC 311 flood-report layer and agentic triage contracts.

311 is a first-class evidence stream (already on the Ida map as markers). This
module scores incoming flood-related complaints for ops priority using model
context, clusters, critical assets, and optional Cosmos / FloodNet cues.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Literal


TriagePriority = Literal["low", "medium", "high", "critical"]

# Common NYC 311 flood-related descriptors (extend as feeds expand).
FLOOD_DESCRIPTORS = frozenset(
    {
        "Street Flooding (SJ)",
        "Catch Basin Clogged/Flooding (Use Comments) (SC)",
        "Highway Flooding (SH)",
        "Flooding (HE)",
        "Manhole Overflow (Use Comments) (S2)",
    }
)


@dataclass
class Report311:
    """Normalized flood-related 311 service request."""

    unique_key: str
    created_date: str
    lon: float
    lat: float
    complaint_type: str = ""
    descriptor: str = ""
    status: str = ""
    borough: str = ""
    address: str = ""
    resolution_description: str = ""
    raw: dict[str, Any] = field(default_factory=dict)

    def validate(self) -> None:
        if not self.unique_key:
            raise ValueError("unique_key is required")
        if not (-180.0 <= self.lon <= 180.0 and -90.0 <= self.lat <= 90.0):
            raise ValueError(f"Invalid lon/lat for 311 report {self.unique_key}")


@dataclass
class TriageContext:
    """Optional situational features available at triage time."""

    local_susceptibility: float | None = None
    in_hotspot: bool = False
    near_critical_asset: bool = False
    critical_asset_label: str | None = None
    nearby_report_count_1h: int = 0
    cosmos_water_positive: bool = False
    cosmos_people_jeopardy: bool = False
    floodnet_depth_in: float | None = None  # inches, if a nearby sensor exists
    social_vulnerability_index: float | None = None  # 0–1 if available
    underreporting_gap: bool = False  # high χ / low historical 311 density
    mentions_person_trapped: bool = False  # from free-text / resolution notes


@dataclass
class TriageScore:
    """Explainable priority score for one 311 report."""

    unique_key: str
    priority: TriagePriority
    score: float  # 0–100
    reasons: list[str]
    recommended_action: str
    context: TriageContext
    citations: list[dict[str, str]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class TriageQueue:
    """Ranked inbox for the ops agent / map triage panel."""

    generated_at_utc: str
    area_label: str
    items: list[TriageScore]
    n_critical: int = 0
    n_high: int = 0
    notes: str = (
        "311 reports are complaints, not verified flood depths. "
        "Triage is decision support; humans acknowledge dispatch."
    )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def descriptor_severity(descriptor: str) -> tuple[float, str]:
    """Base severity points from complaint descriptor."""
    text = (descriptor or "").strip()
    if "Highway Flooding" in text:
        return 22.0, "Highway flooding descriptor"
    if "Street Flooding" in text:
        return 18.0, "Street flooding descriptor"
    if "Manhole Overflow" in text:
        return 16.0, "Manhole overflow descriptor"
    if "Catch Basin" in text:
        return 12.0, "Catch-basin clogged/flooding descriptor"
    if "Flooding" in text:
        return 14.0, "Generic flooding descriptor"
    return 8.0, "Unclassified flood-related descriptor"


def score_to_priority(score: float) -> TriagePriority:
    if score >= 75:
        return "critical"
    if score >= 55:
        return "high"
    if score >= 35:
        return "medium"
    return "low"


def recommended_action_for(priority: TriagePriority, context: TriageContext) -> str:
    if context.cosmos_people_jeopardy or context.mentions_person_trapped:
        return "Immediate human review for life-safety; coordinate OEM / FDNY as needed."
    if priority == "critical":
        return "Dispatch field check / pump staging candidate; open twin at report location."
    if priority == "high":
        return "Queue for DEP/DOT field verification within lead window; cluster with neighbors."
    if priority == "medium":
        return "Monitor; merge into hotspot cluster if more reports arrive."
    return "Log for post-event analysis; low urgency unless context worsens."


def triage_report(report: Report311, context: TriageContext | None = None) -> TriageScore:
    """Score one 311 report with transparent additive reasons."""
    report.validate()
    context = context or TriageContext()
    score = 0.0
    reasons: list[str] = []
    citations: list[dict[str, str]] = [
        {"kind": "three11", "ref_id": report.unique_key, "summary": report.descriptor or report.complaint_type}
    ]

    base, reason = descriptor_severity(report.descriptor)
    score += base
    reasons.append(f"+{base:.0f}: {reason}")

    if context.local_susceptibility is not None:
        chi = max(0.0, min(1.0, float(context.local_susceptibility)))
        bump = round(25.0 * chi, 1)
        score += bump
        reasons.append(f"+{bump:.1f}: local χ={chi:.2f}")
        citations.append(
            {
                "kind": "susceptibility",
                "ref_id": f"chi@{report.lon:.4f},{report.lat:.4f}",
                "summary": f"Local susceptibility {chi:.2f}",
            }
        )

    if context.in_hotspot:
        score += 12.0
        reasons.append("+12: inside precip × susceptibility hotspot")

    if context.near_critical_asset:
        score += 15.0
        label = context.critical_asset_label or "critical asset"
        reasons.append(f"+15: near critical asset ({label})")

    if context.nearby_report_count_1h >= 3:
        score += 10.0
        reasons.append(f"+10: cluster of {context.nearby_report_count_1h} reports in ~1 h")
    elif context.nearby_report_count_1h == 2:
        score += 5.0
        reasons.append("+5: second nearby report within ~1 h")

    if context.cosmos_water_positive:
        score += 8.0
        reasons.append("+8: Cosmos camera water-positive nearby")
        citations.append({"kind": "cosmos", "ref_id": "nearby_cam", "summary": "Water-positive detection"})
    if context.cosmos_people_jeopardy:
        score += 20.0
        reasons.append("+20: Cosmos people-jeopardy nearby")

    if context.floodnet_depth_in is not None:
        depth = float(context.floodnet_depth_in)
        if depth >= 12.0:
            score += 18.0
            reasons.append(f"+18: FloodNet nearby depth {depth:.1f} in (moderate+)")
        elif depth >= 4.0:
            score += 10.0
            reasons.append(f"+10: FloodNet nearby depth {depth:.1f} in (minor+)")
        citations.append(
            {
                "kind": "floodnet",
                "ref_id": "nearby_sensor",
                "summary": f"Street depth ~{depth:.1f} in",
            }
        )

    if context.social_vulnerability_index is not None:
        svi = max(0.0, min(1.0, float(context.social_vulnerability_index)))
        bump = round(8.0 * svi, 1)
        score += bump
        reasons.append(f"+{bump:.1f}: social vulnerability index {svi:.2f}")

    if context.underreporting_gap:
        score += 6.0
        reasons.append("+6: high-χ underreporting gap (few historical 311)")

    if context.mentions_person_trapped:
        score += 25.0
        reasons.append("+25: text suggests person trapped / life-safety language")

    score = float(min(100.0, score))
    priority = score_to_priority(score)
    # Life-safety cues always surface in the critical inbox tier.
    if context.mentions_person_trapped or context.cosmos_people_jeopardy:
        if priority != "critical":
            reasons.append("priority floor → critical: life-safety cue present")
        priority = "critical"
        score = max(score, 75.0)
    return TriageScore(
        unique_key=report.unique_key,
        priority=priority,
        score=score,
        reasons=reasons,
        recommended_action=recommended_action_for(priority, context),
        context=context,
        citations=citations,
    )


def build_triage_queue(
    scored: list[TriageScore],
    *,
    generated_at_utc: str,
    area_label: str,
) -> TriageQueue:
    ordered = sorted(scored, key=lambda item: (-item.score, item.unique_key))
    return TriageQueue(
        generated_at_utc=generated_at_utc,
        area_label=area_label,
        items=ordered,
        n_critical=sum(1 for item in ordered if item.priority == "critical"),
        n_high=sum(1 for item in ordered if item.priority == "high"),
    )


def layer_product_notes() -> dict[str, str]:
    return {
        "map_layer": (
            "Toggleable 311 flood-related markers/clusters on map and twin evidence pins; "
            "already present in Ida v0 as observed_311.geojson."
        ),
        "live_path": (
            "Ingest NYC Open Data 311 (erm2-nwe9) flood descriptors; near-real-time where "
            "API latency allows. Historical daily dumps remain the research default."
        ),
        "triage": (
            "Agent scores each new report with χ, hotspot, clusters, critical assets, "
            "Cosmos, FloodNet depth, and equity cues — then ranks an inbox."
        ),
        "bias": (
            "311 is biased by who calls and language access; pair with underreporting-gap "
            "flags and sensor/camera layers so silence is not treated as safety."
        ),
    }


__all__ = [
    "FLOOD_DESCRIPTORS",
    "Report311",
    "TriageContext",
    "TriagePriority",
    "TriageQueue",
    "TriageScore",
    "build_triage_queue",
    "descriptor_severity",
    "layer_product_notes",
    "recommended_action_for",
    "score_to_priority",
    "triage_report",
]
