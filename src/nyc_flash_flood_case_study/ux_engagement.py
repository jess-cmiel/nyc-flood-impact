"""UX engagement contracts: stories, role skins, and progressive disclosure.

These shapes capture product UX innovations (guided narratives, uncertainty
presets, personalization) without prescribing a particular frontend framework.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Literal


RoleSkin = Literal["public", "analyst", "ops", "planner", "field"]
StoryTone = Literal["replay", "tactical", "planning", "intervene", "triage"]


@dataclass
class VisualPreset:
    """Named layer/camera recipe for a story beat or role."""

    preset_id: str
    label: str
    layers: list[str]
    show_uncertainty: bool = False
    show_triage_inbox: bool = False
    show_agent_glass: bool = False
    twin_preferred: bool = False
    notes: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class StoryBookmark:
    """One step in a guided geospatial story (camera + visual preset + copy)."""

    bookmark_id: str
    title: str
    narration: str
    tone: StoryTone
    lead_hours: float | None = None
    ensemble_id: str | None = None
    focus_lon: float | None = None
    focus_lat: float | None = None
    visual_preset_id: str = "overview"
    twin_dive: bool = False
    call_to_action: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class GuidedStory:
    """Playable narrative over the same SceneState as free exploration."""

    story_id: str
    title: str
    audience: RoleSkin
    bookmarks: list[StoryBookmark] = field(default_factory=list)
    allow_branch_explore: bool = True  # user can leave the rails, then resume

    def validate(self) -> None:
        if not self.bookmarks:
            raise ValueError("GuidedStory requires at least one bookmark")
        ids = [b.bookmark_id for b in self.bookmarks]
        if len(ids) != len(set(ids)):
            raise ValueError("Story bookmark ids must be unique")

    def to_dict(self) -> dict[str, Any]:
        self.validate()
        return asdict(self)


@dataclass
class RoleWorkspace:
    """Progressive disclosure profile — what each persona sees first."""

    role: RoleSkin
    default_preset_id: str
    primary_actions: list[str]
    hidden_by_default: list[str] = field(default_factory=list)
    ask_bar_prompts: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


DEFAULT_VISUAL_PRESETS: tuple[VisualPreset, ...] = (
    VisualPreset(
        preset_id="overview",
        label="Storm overview",
        layers=["precip", "susceptibility"],
        notes="Single composition: rain arriving over χ.",
    ),
    VisualPreset(
        preset_id="uncertainty",
        label="Confidence veil",
        layers=["susceptibility", "ensemble_spread"],
        show_uncertainty=True,
        notes="Dual-ended / sequential uncertainty — not grey spaghetti.",
    ),
    VisualPreset(
        preset_id="triage",
        label="311 triage pulse",
        layers=["susceptibility", "hotspots", "311"],
        show_triage_inbox=True,
        notes="Ranked inbox + priority-colored markers.",
    ),
    VisualPreset(
        preset_id="evidence",
        label="Ground truth ribbon",
        layers=["susceptibility", "311", "cosmos", "floodnet"],
        notes="Complaints, cameras, and street sensors together.",
    ),
    VisualPreset(
        preset_id="intervene",
        label="Before / after city",
        layers=["susceptibility", "hotspots", "interventions"],
        show_agent_glass=True,
        twin_preferred=True,
        notes="Diff χ after placing pumps / GI / closures.",
    ),
    VisualPreset(
        preset_id="my_block",
        label="My block",
        layers=["precip", "susceptibility", "311"],
        twin_preferred=True,
        notes="Address-centered dive with plain-language caption.",
    ),
)


DEFAULT_ROLE_WORKSPACES: tuple[RoleWorkspace, ...] = (
    RoleWorkspace(
        role="public",
        default_preset_id="my_block",
        primary_actions=["search_address", "play_ida_story", "enter_twin"],
        hidden_by_default=["ensemble_members", "swmm_nodes", "weight_editor"],
        ask_bar_prompts=["Will my block flood in the next 12 hours?", "Show me Ida on my street."],
    ),
    RoleWorkspace(
        role="ops",
        default_preset_id="triage",
        primary_actions=["open_triage_inbox", "ask_agent_stage", "enter_twin"],
        hidden_by_default=["hens_catalog", "weight_editor"],
        ask_bar_prompts=["Triage new 311s", "Where should we stage pumps next?"],
    ),
    RoleWorkspace(
        role="analyst",
        default_preset_id="uncertainty",
        primary_actions=["compare_mrms", "factor_inspect", "ensemble_scrub"],
        hidden_by_default=[],
        ask_bar_prompts=["Why is this hotspot red?", "Where do Earth-2 and MRMS disagree?"],
    ),
    RoleWorkspace(
        role="planner",
        default_preset_id="intervene",
        primary_actions=["place_intervention", "run_before_after", "hens_story"],
        hidden_by_default=["live_triage_toast"],
        ask_bar_prompts=["Compare GI package A vs B over a bad season."],
    ),
    RoleWorkspace(
        role="field",
        default_preset_id="evidence",
        primary_actions=["navigate_to_pin", "ack_dispatch", "snap_evidence"],
        hidden_by_default=["hens_catalog", "weight_editor", "corr_diff_morph"],
        ask_bar_prompts=["Next critical 311 near me"],
    ),
)


def example_ida_replay_story() -> GuidedStory:
    """Short guided Ida story for demos — bookmarks over existing SceneState."""
    story = GuidedStory(
        story_id="ida_replay_v0",
        title="Ida over South Queens — from forecast to street",
        audience="public",
        bookmarks=[
            StoryBookmark(
                bookmark_id="arrive",
                title="Rain arrives",
                narration="Earth-2 forecast precip builds over Jamaica Bay.",
                tone="replay",
                lead_hours=6,
                visual_preset_id="overview",
            ),
            StoryBookmark(
                bookmark_id="peak",
                title="Peak window",
                narration="Susceptibility lights up lowland corridors as intensity peaks.",
                tone="replay",
                lead_hours=12,
                visual_preset_id="overview",
            ),
            StoryBookmark(
                bookmark_id="people",
                title="What people reported",
                narration="311 flood complaints cluster where the model was already hot.",
                tone="triage",
                lead_hours=12,
                visual_preset_id="triage",
            ),
            StoryBookmark(
                bookmark_id="street",
                title="Into the street",
                narration="Dive into the digital twin to see the canyon-scale story.",
                tone="replay",
                lead_hours=12,
                visual_preset_id="my_block",
                twin_dive=True,
                call_to_action="Enter twin",
            ),
        ],
    )
    story.validate()
    return story


def catalog_ux_innovations() -> list[dict[str, str]]:
    """Human-facing catalog mirrored in PRODUCT_ARCHITECTURE §11.4."""
    return [
        {"id": "guided_stories", "title": "Guided story bookmarks", "ux_job": "Ease + engagement"},
        {"id": "role_skins", "title": "Role-based progressive disclosure", "ux_job": "Ease"},
        {"id": "ask_bar", "title": "Natural-language ask bar", "ux_job": "Ease + engagement"},
        {"id": "my_block", "title": "Address / ‘my block’ personalization", "ux_job": "Engagement"},
        {"id": "confidence_veil", "title": "Uncertainty as a first-class visual", "ux_job": "Trust"},
        {"id": "cinematic_replay", "title": "Cinematic storm replay", "ux_job": "Visuals"},
        {"id": "morph_compare", "title": "Morphing before/after & model compares", "ux_job": "Visuals"},
        {"id": "triage_pulse", "title": "Calm urgency triage pulse", "ux_job": "Engagement"},
        {"id": "field_mode", "title": "Field / mobile one-thumb mode", "ux_job": "Ease"},
        {"id": "shared_brief", "title": "Collaborative brief handoff", "ux_job": "Ease"},
        {"id": "plain_language", "title": "Plain-language & multilingual captions", "ux_job": "Ease + equity"},
        {"id": "landmark_anchors", "title": "Landmark-first orientation", "ux_job": "Ease"},
    ]


__all__ = [
    "DEFAULT_ROLE_WORKSPACES",
    "DEFAULT_VISUAL_PRESETS",
    "GuidedStory",
    "RoleSkin",
    "RoleWorkspace",
    "StoryBookmark",
    "StoryTone",
    "VisualPreset",
    "catalog_ux_innovations",
    "example_ida_replay_story",
]
