import pytest
from src.benchmark import run_benchmark, wilson_ci_95
from src.policy import load_policy


def test_wilson_ci_bounds_valid():
    lo, hi = wilson_ci_95(95, 100)
    assert 0.88 < lo < 0.95 < hi < 0.99


@pytest.mark.asyncio
async def test_end_to_end_benchmark_meets_scale_and_drift_invariants():
    policy = load_policy()
    report = await run_benchmark(policy=policy, total_calls=1000, num_workers=8, seed=7)

    assert report.total_calls == 1000
    assert report.projected_daily_capacity >= 100_000
    assert report.precision >= 0.98
    assert report.recall >= 0.98
    assert len(report.drift_alerts) == 1
    assert report.drift_alerts[0].agent_version == "v2.1-canary"