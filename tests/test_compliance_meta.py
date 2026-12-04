from datetime import datetime, timezone
from src.models import CallRecord
from src.policy import load_policy
from src.rules.compliance_meta import check_calling_window, check_trai_cli

POLICY = load_policy()


def test_calling_window_valid_ist():
    call = CallRecord(
        call_id="c1",
        borrower_id="b1",
        timestamp_utc=datetime(2026, 12, 4, 4, 30, tzinfo=timezone.utc),  # 10:00 IST
    )
    assert check_calling_window(call, POLICY) == []


def test_calling_window_breach_without_consent():
    call = CallRecord(
        call_id="c2",
        borrower_id="b1",
        timestamp_utc=datetime(2026, 12, 4, 13, 30, 1, tzinfo=timezone.utc),  # 19:00:01 IST
        after_hours_consent=False,
    )
    violations = check_calling_window(call, POLICY)
    assert len(violations) == 1
    assert violations[0].invariant_id == "INV_01_CALLING_WINDOW"
    assert violations[0].regulatory_ref == "RBI-2026-RBC"


def test_calling_window_allowed_with_explicit_consent():
    call = CallRecord(
        call_id="c3",
        borrower_id="b1",
        timestamp_utc=datetime(2026, 12, 4, 15, 0, tzinfo=timezone.utc),  # 20:30 IST
        after_hours_consent=True,
    )
    assert check_calling_window(call, POLICY) == []


def test_trai_1600_cli_pass_and_fail():
    ok_call = CallRecord(
        call_id="c4",
        borrower_id="b1",
        caller_cli="1600-112-233",
        timestamp_utc=datetime(2026, 12, 4, 5, 0, tzinfo=timezone.utc),
    )
    bad_call = CallRecord(
        call_id="c5",
        borrower_id="b1",
        caller_cli="9840012345",
        timestamp_utc=datetime(2026, 12, 4, 5, 0, tzinfo=timezone.utc),
    )
    assert check_trai_cli(ok_call, POLICY) == []
    violations = check_trai_cli(bad_call, POLICY)
    assert len(violations) == 1
    assert violations[0].invariant_id == "INV_02_TRAI_1600_CLI"