import numpy as np
import pytest

from nyc_flash_flood_case_study.agent_ops import (
    AGENT_TOOLS,
    EvidenceRef,
    Recommendation,
    build_ops_brief,
    example_tactical_brief,
)
from nyc_flash_flood_case_study.digital_twin import SceneState, pivot_to_map, pivot_to_twin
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
            "pose": {"lon": -73.82, "lat": 40.66, "zoom": 12},
            "lead_hours": 18,
            "ensemble_id": "member_3",
            "intervention_set_id": "iset_demo",
            "layers": ["precip", "susceptibility", "cosmos"],
        }
    )
    twin = pivot_to_twin(state, lon=-73.81, lat=40.665, focus_asset_id="road_42")
    assert twin.view == "twin"
    assert twin.lead_hours == 18
    assert twin.ensemble_id == "member_3"
    assert twin.intervention_set_id == "iset_demo"
    assert twin.focus_asset_id == "road_42"
    back = pivot_to_map(twin)
    assert back.view == "map"
    assert back.ensemble_id == "member_3"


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
    assert {tool["name"] for tool in AGENT_TOOLS} >= {"run_intervention_scenario", "list_jeopardy"}

    built = build_ops_brief(
        situation_summary="test",
        evidence=[EvidenceRef(kind="scene", ref_id="s1", summary="scene")],
        recommendations=brief.recommendations,
    )
    assert built.to_dict()["requires_human_ack"] is True
