from datetime import datetime, timezone
import pytest
from src.models import CallRecord
from src.pipeline import AuditPipeline
from src.policy import load_policy
from src.store import VerdictStore

POLICY = load_policy()
VALID_TS = datetime(2026, 12, 4, 5, 30, tzinfo=timezone.utc)  # 11:00 IST


@pytest.mark.asyncio
async def test_idempotent_verdict_store_on_concurrent_replays():
    store = VerdictStore(":memory:")
    pipeline = AuditPipeline(policy=POLICY, store=store, num_workers=8)

    # Replay the exact same call_id 5 times concurrently
    replayed_calls = [
        CallRecord(call_id="dup-001", borrower_id="b-dup", timestamp_utc=VALID_TS)
        for _ in range(5)
    ]
    verdicts = await pipeline.process_batch(replayed_calls)

    assert len(verdicts) == 5
    assert store.total_verdicts() == 1
    assert len({v.audit_hash for v in verdicts}) == 1
    # Replaying must not trigger daily call cap
    assert all(v.passed for v in verdicts)
    store.close()


@pytest.mark.asyncio
async def test_daily_call_cap_invariant_enforced():
    store = VerdictStore(":memory:")
    pipeline = AuditPipeline(policy=POLICY, store=store, num_workers=1)

    # 4 distinct calls to the same borrower on the same IST day (cap is 3)
    calls = [
        CallRecord(call_id=f"cap-{i}", borrower_id="b-cap", timestamp_utc=VALID_TS)
        for i in range(4)
    ]
    verdicts = await pipeline.process_batch(calls)

    assert [v.passed for v in verdicts] == [True, True, True, False]
    assert verdicts[3].violations[0].invariant_id == "INV_06_DAILY_CALL_CAP"
    assert verdicts[3].violations[0].regulatory_ref == "RBI-2026-RBC"
    store.close()


@pytest.mark.asyncio
async def test_async_pipeline_zero_drops_on_batch():
    store = VerdictStore(":memory:")
    pipeline = AuditPipeline(policy=POLICY, store=store, num_workers=8)

    calls = [
        CallRecord(call_id=f"batch-{i}", borrower_id=f"b-{i}", timestamp_utc=VALID_TS)
        for i in range(100)
    ]
    verdicts = await pipeline.process_batch(calls)

    assert len(verdicts) == 100
    assert store.total_verdicts() == 100
    assert all(v.passed for v in verdicts)
    store.close()