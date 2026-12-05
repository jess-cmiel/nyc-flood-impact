import numpy as np
import pytest

from nyc_flash_flood_case_study.agent_ops import (
    AGENT_TOOLS,
    EvidenceRef,
    Recommendation,
    build_ops_brief,
    example_tactical_brief,
)
from nyc_flash_flood_case_study.reports_311 import (
    Report311,
    TriageContext,
    build_triage_queue,
    triage_report,
)
from nyc_flash_flood_case_study.innovation_backlog import (
    INNOVATION_BACKLOG,
    new_research_ideas,
)
from nyc_flash_flood_case_study.nvidia_stack_extensions import (
    NVIDIA_CAPABILITIES,
    SECTOR_BRANCHES,
    branch_pitch_sheet,
    capabilities_for_sector,
)
from nyc_flash_flood_case_study.underused_nvidia import (
    NEXT_PROJECT_CANDIDATES,
    UNDERUSED_MODELS,
    recommended_next,
)
from nyc_flash_flood_case_study.sector_packages import (
    PACKAGING_EXTRAS,
    SECTOR_PACKAGES,
    get_package,
    pitch_sheet,
    shared_spine_capabilities,
)
from nyc_flash_flood_case_study.ux_engagement import (
    DEFAULT_ROLE_WORKSPACES,
    DEFAULT_VISUAL_PRESETS,
    catalog_ux_innovations,
    example_ida_replay_story,
)
from nyc_flash_flood_case_study.digital_twin import SceneState, pivot_product_mode, pivot_to_map, pivot_to_twin
from nyc_flash_flood_case_study.earth2_horizons import (
    EARTH2_FORECAST_LADDER,
    FailureSignature,
    pivot_mode,
    short_term_prep_plan,
    signatures_to_priors,
)
from nyc_flash_flood_case_study.interventions import (
    Intervention,
    InterventionSet,
    ScenarioMetrics,
    apply_intervention_factor_adjustments,
    catalog,
    diff_scenarios,
)
from nyc_flash_flood_case_study.perception_cosmos import (
    CameraObservation,
    classify_sim_agreement,
    digest_observations,
    infer_jeopardy,
    is_water_positive,
)


def test_map_twin_pivot_preserves_scenario_context():
    state = SceneState.from_dict(
        {
            "view": "map",
            "product_mode": "learn",
            "pose": {"lon": -73.82, "lat": 40.66, "zoom": 12},
            "lead_hours": 18,
            "ensemble_id": "member_3",
            "intervention_set_id": "iset_demo",
            "layers": ["precip", "susceptibility", "cosmos"],
            "active_prior_ids": ["prior_a"],
        }
    )
    twin = pivot_to_twin(state, lon=-73.81, lat=40.665, focus_asset_id="road_42")
    assert twin.view == "twin"
    assert twin.product_mode == "learn"
    assert twin.lead_hours == 18
    assert twin.ensemble_id == "member_3"
    assert twin.intervention_set_id == "iset_demo"
    assert twin.focus_asset_id == "road_42"
    assert twin.active_prior_ids == ["prior_a"]
    back = pivot_to_map(twin)
    assert back.view == "map"
    assert back.ensemble_id == "member_3"
    prep = pivot_product_mode(back, "prep")
    assert prep.product_mode == "prep"
    assert prep.forecast_horizon == short_term_prep_plan().primary_horizon


def test_earth2_ladder_and_failure_to_prep_priors():
    assert any(component.component_id == "stormscope_nowcast" for component in EARTH2_FORECAST_LADDER)
    assert pivot_mode("prep").mode == "prep"
    assert pivot_mode("learn").mode == "learn"
    signature = FailureSignature(
        signature_id="sig_ida_station",
        event_id="ida_2021",
        asset_id="subway_entrance_42",
        asset_type="subway_entrance",
        lon=-73.82,
        lat=40.66,
        failure_mode="ponding",
        evidence=["311-1", "floodnet-9"],
        chi_at_failure=0.88,
        lead_hours_when_detectable=6.0,
    )
    priors = signatures_to_priors([signature], analogy="Ida-like +12 h intense pulse")
    assert len(priors) == 1
    assert priors[0].watch_score >= 0.8
    assert "Ida-like" in priors[0].weather_analogy


def test_intervention_diff_and_factor_hooks():
    before = ScenarioMetrics(mean_susceptibility=0.62, hotspot_cell_count=40, disrupted_road_km=12.0)
    after = ScenarioMetrics(
        mean_susceptibility=0.51,
        hotspot_cell_count=28,
        disrupted_road_km=9.5,
        sim_tier="factor_stack",
    )
    diff = diff_scenarios(before, after, before_set_id="baseline", after_set_id="iset_pumps")
    assert diff.delta_mean_susceptibility == pytest.approx(-0.11)
    assert diff.delta_hotspot_cell_count == -12

    factors = {"runoff": np.array([0.8, 0.8]), "drainage_deficit": np.array([0.6, 0.6])}
    bundle = InterventionSet.create(
        "Pumps + cleaning",
        [
            Intervention(kind="temporary_pump", name="Pump A", lon=-73.82, lat=40.66, parameters={"local_relief": 0.2}),
            Intervention(kind="drainage_ops", name="Clean basins", lon=-73.82, lat=40.66, parameters={"drainage_improvement": 0.5}),
        ],
    )
    adjusted = apply_intervention_factor_adjustments(factors, bundle)
    assert float(np.mean(adjusted["runoff"])) < 0.8
    assert float(np.mean(adjusted["drainage_deficit"])) < 0.6
    assert len(catalog()) == 6


def test_cosmos_observation_digest_and_agreement():
    assert classify_sim_agreement(water_positive=True, local_susceptibility=0.85) == "supports"
    assert classify_sim_agreement(water_positive=True, local_susceptibility=0.1) == "conflicts"
    assert is_water_positive(["standing_water"])
    assert infer_jeopardy(["person_in_water", "stalled_vehicle"]) == "both"

    obs = CameraObservation(
        observation_id="obs1",
        camera_id="bus_1",
        platform="bus",
        timestamp_utc="2021-09-01T21:05:00Z",
        lon=-73.82,
        lat=40.66,
        labels=["standing_water", "stalled_vehicle"],
        confidence=0.91,
        jeopardy="infrastructure",
        sim_agreement="supports",
        local_susceptibility=0.8,
        caption="Standing water across travel lane; stalled vehicle.",
    )
    digest = digest_observations("South Queens corridor", [obs])
    assert digest.n_water_positive == 1
    assert digest.n_infrastructure_jeopardy == 1


def test_ops_brief_requires_citations_and_human_ack():
    with pytest.raises(ValueError, match="cite"):
        Recommendation(
            action="Do something",
            where="here",
            when="now",
            why="because",
            citations=[],
        ).validate()

    brief = example_tactical_brief()
    assert brief.requires_human_ack is True
    assert len(brief.recommendations) >= 1
    assert {tool["name"] for tool in AGENT_TOOLS} >= {
        "run_intervention_scenario",
        "list_jeopardy",
        "triage_311_report",
        "rank_311_inbox",
    }

    built = build_ops_brief(
        situation_summary="test",
        evidence=[EvidenceRef(kind="scene", ref_id="s1", summary="scene")],
        recommendations=brief.recommendations,
    )
    assert built.to_dict()["requires_human_ack"] is True


def test_311_triage_ranks_life_safety_and_model_context():
    quiet = triage_report(
        Report311(
            unique_key="1",
            created_date="2021-09-01T20:00:00",
            lon=-73.82,
            lat=40.66,
            descriptor="Catch Basin Clogged/Flooding (Use Comments) (SC)",
        ),
        TriageContext(local_susceptibility=0.2),
    )
    hot = triage_report(
        Report311(
            unique_key="2",
            created_date="2021-09-01T20:05:00",
            lon=-73.81,
            lat=40.665,
            descriptor="Street Flooding (SJ)",
        ),
        TriageContext(
            local_susceptibility=0.9,
            in_hotspot=True,
            near_critical_asset=True,
            critical_asset_label="subway_entrance",
            nearby_report_count_1h=4,
            cosmos_water_positive=True,
            floodnet_depth_in=14.0,
        ),
    )
    trapped = triage_report(
        Report311(
            unique_key="3",
            created_date="2021-09-01T20:06:00",
            lon=-73.815,
            lat=40.662,
            descriptor="Street Flooding (SJ)",
        ),
        TriageContext(mentions_person_trapped=True, local_susceptibility=0.5),
    )
    assert hot.score > quiet.score
    assert hot.priority in {"high", "critical"}
    assert trapped.priority == "critical"
    queue = build_triage_queue(
        [quiet, hot, trapped],
        generated_at_utc="2021-09-01T20:10:00Z",
        area_label="South Queens",
    )
    assert queue.items[0].unique_key in {"2", "3"}
    assert queue.n_critical >= 1


def test_ux_engagement_story_and_role_catalogs():
    story = example_ida_replay_story()
    assert len(story.bookmarks) >= 4
    assert story.bookmarks[-1].twin_dive is True
    assert {preset.preset_id for preset in DEFAULT_VISUAL_PRESETS} >= {"overview", "triage", "my_block"}
    roles = {workspace.role for workspace in DEFAULT_ROLE_WORKSPACES}
    assert roles >= {"public", "ops", "field"}
    assert len(catalog_ux_innovations()) >= 10


def test_sector_packages_cover_core_verticals():
    ids = {package.sector_id for package in SECTOR_PACKAGES}
    assert ids >= {"gov_planning", "emergency_response", "real_estate", "insurance"}
    insurance = get_package("insurance")
    assert "Portfolio" in insurance.headline_outputs[0] or "portfolio" in insurance.pitch.lower()
    assert "not" in insurance.compliance_notes.lower() or "Research" in insurance.compliance_notes
    assert len(pitch_sheet()) == len(SECTOR_PACKAGES)
    assert "Learn ↔ Prep" in " ".join(shared_spine_capabilities()) or any(
        "Learn" in item for item in shared_spine_capabilities()
    )
    assert {extra["id"] for extra in PACKAGING_EXTRAS} >= {"white_label_story", "ar_field_kit"}


def test_innovation_backlog_includes_new_research():
    assert len(INNOVATION_BACKLOG) >= 10
    new_ids = {idea.idea_id for idea in new_research_ideas()}
    assert new_ids >= {"ar_street_overlay", "compound_flood", "community_codesign", "sar_water_extent"}


def test_underused_nvidia_recommends_pulse():
    assert any(item.model_id == "stormcast" for item in UNDERUSED_MODELS)
    assert any(item.model_id == "alpamayo" for item in UNDERUSED_MODELS)
    assert recommended_next().project_id == "pulse"
    assert {item.project_id for item in NEXT_PROJECT_CANDIDATES} >= {"pulse", "conduit", "capture", "archive"}


def test_nvidia_extensions_and_sector_branches():
    assert any(item.capability_id == "metropolis_vss" for item in NVIDIA_CAPABILITIES)
    assert any(item.capability_id == "omniverse_smart_city" for item in NVIDIA_CAPABILITIES)
    names = {branch.product_name for branch in SECTOR_BRANCHES}
    assert names >= {"FloodOps EOC", "ParcelStory", "PortfolioRisk Weather", "CityOS Flood Module"}
    assert len(capabilities_for_sector("insurance")) >= 2
    assert len(branch_pitch_sheet()) == len(SECTOR_BRANCHES)
