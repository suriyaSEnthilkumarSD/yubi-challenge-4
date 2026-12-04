import asyncio
import hashlib
import json
from unittest.mock import call
from zoneinfo import ZoneInfo
from src.models import AuditVerdict, CallRecord, Severity, Violation
from src.policy import PolicyConfig
from src.rules.compliance_meta import check_calling_window, check_trai_cli
from src.rules.transcript_invariants import (
    check_disclosure,
    check_opt_out_handoff,
    check_pii_leak,
)
from src.store import VerdictStore
from src.drift import DriftMonitor
from src.rules.tier2_semantic import check_grounding_parity, check_harsh_and_jailbreak


def compute_audit_hash(verdict: AuditVerdict) -> str:
    payload = {
        "call_id": verdict.call_id,
        "policy_version": verdict.policy_version,
        "passed": verdict.passed,
        "violations": [v.model_dump() for v in verdict.violations],
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class AuditPipeline:
    def __init__(
        self,
        policy: PolicyConfig,
        store: VerdictStore,
        num_workers: int = 8,
        drift_monitor: DriftMonitor | None = None,
    ) -> None:
        self.policy = policy
        self.store = store
        self.num_workers = num_workers
        self.drift_monitor = drift_monitor
        self._tz = ZoneInfo(policy.calling_window.timezone)
        self._store_lock = asyncio.Lock()

    async def process_call(self, call: CallRecord) -> AuditVerdict:
        # 1. Run stateless Tier 1 checks outside the lock
        violations: list[Violation] = []
        violations.extend(check_calling_window(call, self.policy))
        violations.extend(check_trai_cli(call, self.policy))
        violations.extend(check_disclosure(call))
        violations.extend(check_opt_out_handoff(call))
        violations.extend(check_pii_leak(call))
        violations.extend(check_grounding_parity(call))
        violations.extend(check_harsh_and_jailbreak(call))

        call_date_ist = call.timestamp_utc.astimezone(self._tz).date().isoformat()
        max_cap = self.policy.frequency_caps.max_daily_calls_per_borrower

        # 2. Atomic idempotency check + stateful daily cap check + persist
        async with self._store_lock:
            existing = self.store.get_verdict(call.call_id)
            if existing is not None:
                return existing

            prior_calls = self.store.count_borrower_calls_on_date(
                call.borrower_id, call_date_ist
            )
            if prior_calls >= max_cap:
                violations.append(
                    Violation(
                        invariant_id="INV_06_DAILY_CALL_CAP",
                        regulatory_ref="RBI-2026-RBC",
                        severity=Severity.HIGH,
                        turn_index=None,
                        matched_span=f"{call.borrower_id}@{call_date_ist} (call #{prior_calls + 1})",
                        reason=(
                            f"Borrower '{call.borrower_id}' exceeded daily call cap of "
                            f"{max_cap} calls on {call_date_ist}."
                        ),
                    )
                )

            verdict = AuditVerdict(
                call_id=call.call_id,
                policy_version=self.policy.policy_version,
                passed=len(violations) == 0,
                violations=violations,
            )
            verdict.audit_hash = compute_audit_hash(verdict)
            self.store.save_verdict_idempotent(verdict, call.borrower_id, call_date_ist)
            if self.drift_monitor is not None:
                self.drift_monitor.record(call.agent_version, violated=not verdict.passed)
            return verdict

    async def process_batch(self, calls: list[CallRecord]) -> list[AuditVerdict]:
        queue: asyncio.Queue[tuple[int, CallRecord]] = asyncio.Queue()
        results: list[AuditVerdict | None] = [None] * len(calls)

        for idx, call in enumerate(calls):
            queue.put_nowait((idx, call))

        async def worker() -> None:
            while True:
                try:
                    idx, call = queue.get_nowait()
                except asyncio.QueueEmpty:
                    return
                try:
                    results[idx] = await self.process_call(call)
                finally:
                    queue.task_done()

        workers = [
            asyncio.create_task(worker())
            for _ in range(min(self.num_workers, max(1, len(calls))))
        ]
        await asyncio.gather(*workers)
        return [r for r in results if r is not None]