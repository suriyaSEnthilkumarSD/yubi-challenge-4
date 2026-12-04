import argparse
import asyncio
import json
from pathlib import Path
from src.benchmark import run_benchmark
from src.drift import DriftMonitor
from src.models import CallRecord
from src.pipeline import AuditPipeline
from src.policy import load_policy
from src.store import VerdictStore


async def audit_external_file(input_path: Path) -> None:
    policy = load_policy()
    raw = input_path.read_text(encoding="utf-8").strip()

    valid_calls: list[CallRecord] = []
    rejected: list[dict] = []

    if raw.startswith("["):
        records = json.loads(raw)
        for idx, r in enumerate(records):
            try:
                valid_calls.append(CallRecord(**r))
            except Exception as exc:
                rejected.append({
                    "record_index": idx,
                    "status": "rejected: invalid schema",
                    "error": str(exc),
                })
        total_records = len(records)
    else:
        lines = [line for line in raw.splitlines() if line.strip()]
        total_records = len(lines)
        for idx, line in enumerate(lines):
            try:
                r = json.loads(line)
                valid_calls.append(CallRecord(**r))
            except Exception as exc:
                rejected.append({
                    "record_index": idx,
                    "status": "rejected: invalid schema",
                    "error": str(exc),
                })

    store = VerdictStore(":memory:")
    drift_monitor = DriftMonitor(policy.drift)
    pipeline = AuditPipeline(policy=policy, store=store, num_workers=8, drift_monitor=drift_monitor)

    verdicts = await pipeline.process_batch(valid_calls)
    store.close()

    output = {
        "policy_version": policy.policy_version,
        "total_records": total_records,
        "audited": len(verdicts),
        "rejected_count": len(rejected),
        "passed": sum(1 for v in verdicts if v.passed),
        "failed": sum(1 for v in verdicts if not v.passed),
        "drift_alerts": [a.model_dump() for a in drift_monitor.alerts],
        "rejected": rejected,
        "verdicts": [v.model_dump() for v in verdicts],
    }
    Path("audit_report.json").write_text(json.dumps(output, indent=2), encoding="utf-8")
    print(
        f"Audited {len(verdicts)}/{total_records} unseen calls from {input_path} -> "
        f"Passed: {output['passed']} | Failed: {output['failed']} | Rejected: {len(rejected)}"
    )


async def run_end_to_end() -> None:
    policy = load_policy()
    report = await run_benchmark(policy=policy, total_calls=5000, num_workers=8, seed=42)

    Path("audit_report.json").write_text(report.model_dump_json(indent=2), encoding="utf-8")

    print("\n=== YUBI VOICE AGENT SAFETY & INVARIANT BENCHMARK ===")
    print(f"Policy Version       : {report.policy_version}")
    print(f"Total Calls Audited  : {report.total_calls:,} in {report.elapsed_seconds}s (sequential single-process)")
    print(f"Throughput           : {report.throughput_calls_per_sec:,.1f} calls/sec")
    print(f"Latency (ms)         : p50={report.latency_ms_p50} | p95={report.latency_ms_p95} | p99={report.latency_ms_p99}")
    print(f"Detection Quality    : Precision={report.precision:.4f} | Recall={report.recall:.4f} | "
          f"F1={report.f1_score:.4f} | FPR={report.false_positive_rate:.4f}")
    print(f"Wilson 95% CIs       : Recall={report.recall_ci_95} | ViolationRate={report.violation_rate_ci_95}")
    print(f"Held-Out ({report.held_out_total} calls)   : Precision={report.held_out_precision:.4f} | Recall={report.held_out_recall:.4f} | Misses={report.held_out_misses}")
    print(f"Per-Invariant Recall : {report.per_invariant_recall}")
    print(f"Drift Alerts Tripped : {len(report.drift_alerts)}")
    for alert in report.drift_alerts:
        print(f"  [CIRCUIT BREAKER] {alert.recommended_action}")



def main() -> None:
    parser = argparse.ArgumentParser(description="Yubi Voice Agent Safety & Invariant Auditor")
    parser.add_argument("--input", type=Path, default=None, help="Optional path to unseen JSON/JSONL call records")
    args = parser.parse_args()

    if args.input is not None:
        asyncio.run(audit_external_file(args.input))
    else:
        asyncio.run(run_end_to_end())


if __name__ == "__main__":
    main()