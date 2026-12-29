"""End-to-end smoke tests: one short simulated run per controller (a few seconds each)."""
import pytest

import run_experiments as R


def job(controller, scenario="single", seed=1):
    return {"exp": "test", "scenario": scenario, "demand": "medium", "controller": controller, "seed": seed}


@pytest.fixture(scope="module")
def single_runs():
    return {c: R.run_one(job(c)) for c in ("B0", "B1", "P")}


def test_ambulance_completes_under_every_controller(single_runs):
    for c, res in single_runs.items():
        assert res["emergency_completion"] == 1.0, c


def test_corridor_beats_fixed_time(single_runs):
    assert single_runs["P"]["emergency_mean_s"] < single_runs["B0"]["emergency_mean_s"]
    assert single_runs["B1"]["emergency_mean_s"] < single_runs["B0"]["emergency_mean_s"]


def test_proposed_is_safe_and_audited(single_runs):
    p = single_runs["P"]
    assert p["safety_violations"] == 0
    assert p["false_preemptions"] == 0
    assert p["perception"]["audit_ok"] is True


def test_runs_are_deterministic():
    a, b = R.run_one(job("P", seed=3)), R.run_one(job("P", seed=3))
    for k in ("emergency_time_s", "ordinary_delay_s", "preemptions", "safety_violations"):
        assert a[k] == b[k], k


def test_expired_mission_gets_no_priority_under_p():
    res = R.run_one(job("P", scenario="expired"))
    assert res["false_preemptions"] == 0 and res["priority_s"] == 0


def test_blocked_road_p_reroutes():
    res = R.run_one(job("P", scenario="blocked"))
    assert res["emergency_completion"] == 1.0
