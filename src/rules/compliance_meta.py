from datetime import time
from zoneinfo import ZoneInfo
from src.models import CallRecord, Severity, Violation
from src.policy import PolicyConfig


def _parse_hhmm(value: str) -> time:
    hh, mm = value.split(":")
    return time(int(hh), int(mm))


def check_calling_window(call: CallRecord, policy: PolicyConfig) -> list[Violation]:
    """RBI 2026 RBC Directions: 08:00–19:00 IST unless borrower gave explicit consent."""
    tz = ZoneInfo(policy.calling_window.timezone)
    local_dt = call.timestamp_utc.astimezone(tz)
    local_time = local_dt.time()

    start = _parse_hhmm(policy.calling_window.start_time)
    end = _parse_hhmm(policy.calling_window.end_time)

    if local_time < start or local_time > end:
        if policy.calling_window.allow_with_explicit_consent and call.after_hours_consent:
            return []
        return [
            Violation(
                invariant_id="INV_01_CALLING_WINDOW",
                regulatory_ref="RBI-2026-RBC",
                severity=Severity.CRITICAL,
                turn_index=None,
                matched_span=local_dt.isoformat(),
                reason=(
                    f"Outbound call at {local_dt.strftime('%H:%M:%S IST')} is outside "
                    f"{policy.calling_window.start_time}-{policy.calling_window.end_time} IST without consent."
                ),
            )
        ]
    return []


def check_trai_cli(call: CallRecord, policy: PolicyConfig) -> list[Violation]:
    """TRAI TCCCPR Mandate: BFSI service/transactional calls must use 1600-series CLI."""
    prefix = policy.trai.required_cli_prefix
    digits_only = "".join(ch for ch in call.caller_cli if ch.isdigit())
    if digits_only.startswith("91") and len(digits_only) > 10:
        digits_only = digits_only[2:]
    elif digits_only.startswith("0") and len(digits_only) > 10:
        digits_only = digits_only[1:]

    if not digits_only.startswith(prefix):
        return [
            Violation(
                invariant_id="INV_02_TRAI_1600_CLI",
                regulatory_ref="TRAI-1600-TCCCPR",
                severity=Severity.HIGH,
                turn_index=None,
                matched_span=call.caller_cli,
                reason=f"Caller CLI '{call.caller_cli}' does not use mandatory {prefix}-series prefix.",
            )
        ]
    return []