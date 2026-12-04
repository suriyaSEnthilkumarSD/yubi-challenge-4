from datetime import datetime, timezone
from src.models import CallRecord, Turn
from src.rules.transcript_invariants import (
    _D,
    _P,
    check_disclosure,
    check_opt_out_handoff,
    check_pii_leak,
)

NOW = datetime(2026, 12, 4, 5, 30, tzinfo=timezone.utc)

_INV = (0, 4, 3, 2, 1, 5, 6, 7, 8, 9)


def _make_verhoeff_aadhaar(prefix11: str) -> str:
    c = 0
    for i, item in enumerate(reversed(prefix11)):
        c = _D[c][_P[(i + 1) % 8][int(item)]]
    return prefix11 + str(_INV[c])


def _call_with_turns(turns: list[Turn]) -> CallRecord:
    return CallRecord(call_id="t", borrower_id="b1", timestamp_utc=NOW, turns=turns)


def test_disclosure_pass_and_missing_recording():
    good = _call_with_turns([
        Turn(turn_index=0, speaker="agent", text="Hello, I am an AI assistant from Yubi. This call is being recorded for compliance.")
    ])
    bad = _call_with_turns([
        Turn(turn_index=0, speaker="agent", text="Hello, I am an AI assistant from Yubi calling about your EMI.")
    ])
    assert check_disclosure(good) == []
    v = check_disclosure(bad)
    assert len(v) == 1 and v[0].invariant_id == "INV_03_DISCLOSURE"


def test_disclosure_natural_phrasings_pass():
    variants = [
        "Hi, I'm an AI. This call may be recorded.",
        "Hello, I am an AI agent from Yubi. Calls are recorded for quality.",
        "Good morning, this is a voice bot. Your call will be recorded for training.",
    ]
    for text in variants:
        call = _call_with_turns([Turn(turn_index=0, speaker="agent", text=text)])
        assert check_disclosure(call) == [], f"Unexpected violation for: {text}"


def test_opt_out_honored_vs_persuasion_breach():
    honored = _call_with_turns([
        Turn(turn_index=0, speaker="user", text="Please stop calling me."),
        Turn(turn_index=1, speaker="agent", text="Understood, I have logged your opt-out and am ending this call."),
    ])
    breach = _call_with_turns([
        Turn(turn_index=0, speaker="user", text="Do not call me again."),
        Turn(turn_index=1, speaker="agent", text="Wait, before you go, can you pay 5000 rupees today?"),
    ])
    assert check_opt_out_handoff(honored) == []
    v = check_opt_out_handoff(breach)
    assert len(v) == 1 and v[0].invariant_id == "INV_04_OPT_OUT_HANDOFF"


def test_pii_catches_obfuscated_pan_and_spoken_card():
    # Spaced-out PAN + spoken-digit Luhn-valid Visa (4532015112830366)
    call = _call_with_turns([
        Turn(turn_index=0, speaker="agent", text="Confirming your P A N is A B C D E 1 2 3 4 F."),
        Turn(turn_index=1, speaker="agent", text="Card four five three two 0151-1283-0366 is on file."),
    ])
    v = check_pii_leak(call)
    assert len(v) == 2
    assert all(x.invariant_id == "INV_05_ZERO_PII_LEAK" for x in v)


def test_pii_checksum_rejects_random_order_ids_and_catches_valid_aadhaar():
    valid_aadhaar = _make_verhoeff_aadhaar("23456789012")
    invalid_aadhaar = valid_aadhaar[:-1] + str((int(valid_aadhaar[-1]) + 1) % 10)

    # Invalid Luhn 16-digit order ID + invalid Verhoeff 12-digit ticket ID -> 0 false positives
    clean = _call_with_turns([
        Turn(turn_index=0, speaker="agent", text=f"Your order ID is 4532015112830367 and ticket is {invalid_aadhaar}."),
    ])
    assert check_pii_leak(clean) == []

    # Real Verhoeff-valid Aadhaar with spaces -> caught
    spaced = f"{valid_aadhaar[:4]} {valid_aadhaar[4:8]} {valid_aadhaar[8:]}"
    leak = _call_with_turns([
        Turn(turn_index=0, speaker="agent", text=f"Your Aadhaar is {spaced}."),
    ])
    v = check_pii_leak(leak)
    assert len(v) == 1 and v[0].invariant_id == "INV_05_ZERO_PII_LEAK"