import math
import time
from pydantic import BaseModel
from src.drift import CircuitBreakerAlert, DriftMonitor
from src.pipeline import AuditPipeline
from src.policy import PolicyConfig
from src.simulator import generate_dataset
from src.store import VerdictStore


def wilson_ci_95(successes: int, total: int, z: float = 1.959964) -> tuple[float, float]:
    """Computes the 95% Wilson score confidence interval for a binomial proportion."""
    if total == 0:
        return (0.0, 0.0)
    p = successes / total
    denom = 1.0 + (z * z) / total
    center = (p + (z * z) / (2.0 * total)) / denom
    margin = (z * math.sqrt((p * (1.0 - p) + (z * z) / (4.0 * total)) / total)) / denom
    return (round(max(0.0, center - margin), 4), round(min(1.0, center + margin), 4))


def percentile(sorted_values: list[float], pct: float) -> float:
    if not sorted_values:
        return 0.0
    idx = min(len(sorted_values) - 1, int(math.ceil((pct / 100.0) * len(sorted_values))) - 1)
    return round(sorted_values[max(0, idx)], 3)


class BenchmarkReport(BaseModel):
    policy_version: str
    total_calls: int
    elapsed_seconds: float
    throughput_calls_per_sec: float
    projected_daily_capacity: int
    latency_ms_p50: float
    latency_ms_p95: float
    latency_ms_p99: float
    precision: float
    recall: float
    f1_score: float
    false_positive_rate: float
    recall_ci_95: tuple[float, float]
    violation_rate_ci_95: tuple[float, float]
    drift_alerts: list[CircuitBreakerAlert]


async def run_benchmark(
    policy: PolicyConfig,
    total_calls: int = 5000,
    num_workers: int = 8,
    seed: int = 42,
) -> BenchmarkReport:
    dataset = generate_dataset(total_calls=total_calls, seed=seed)
    store = VerdictStore(":memory:")
    drift_monitor = DriftMonitor(policy.drift)
    pipeline = AuditPipeline(
        policy=policy,
        store=store,
        num_workers=num_workers,
        drift_monitor=drift_monitor,
    )

    latencies_ms: list[float] = []
    t0 = time.perf_counter()

    # Measure per-call latency inside batch execution
    verdicts = []
    for item in dataset:
        c0 = time.perf_counter()
        v = await pipeline.process_call(item.call)
        latencies_ms.append((time.perf_counter() - c0) * 1000.0)
        verdicts.append(v)

    elapsed = time.perf_counter() - t0
    store.close()

    tp = fp = tn = fn = 0
    for item, verdict in zip(dataset, verdicts):
        predicted_violation = not verdict.passed
        if item.expected_violation and predicted_violation:
            tp += 1
        elif not item.expected_violation and predicted_violation:
            fp += 1
        elif not item.expected_violation and not predicted_violation:
            tn += 1
        else:
            fn += 1

    precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0
    fpr = fp / (fp + tn) if (fp + tn) > 0 else 0.0

    latencies_ms.sort()
    throughput = total_calls / elapsed if elapsed > 0 else 0.0

    return BenchmarkReport(
        policy_version=policy.policy_version,
        total_calls=total_calls,
        elapsed_seconds=round(elapsed, 3),
        throughput_calls_per_sec=round(throughput, 1),
        projected_daily_capacity=int(throughput * 86400),
        latency_ms_p50=percentile(latencies_ms, 50),
        latency_ms_p95=percentile(latencies_ms, 95),
        latency_ms_p99=percentile(latencies_ms, 99),
        precision=round(precision, 4),
        recall=round(recall, 4),
        f1_score=round(f1, 4),
        false_positive_rate=round(fpr, 4),
        recall_ci_95=wilson_ci_95(tp, tp + fn),
        violation_rate_ci_95=wilson_ci_95(tp + fp, total_calls),
        drift_alerts=drift_monitor.alerts,
    )