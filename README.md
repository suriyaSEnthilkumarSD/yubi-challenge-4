# Yubi Voice Agent Safety & Invariant Verification Engine

Deterministic, offline-reproducible auditing framework for autonomous fintech voice agents operating at **100,000+ calls/day** scale, anchored to **RBI 2026 Responsible Business Conduct (RBC) Directions**, **TRAI 1600-Series TCCCPR Mandate**, and **DPDP PII** safeguards.

---

## Quickstart (One-Command Docker Execution)

Builds the pinned Python 3.11 container, runs all 17 unit/concurrency tests (`pytest`), executes a 5,000-call procedural adversarial benchmark, prints the executive summary, and writes `audit_report.json` in under 30 seconds.

**Linux / macOS / WSL:**
```bash
make run
```

**Windows PowerShell:**
```powershell
docker build -t yubi-voice-auditor .; if ($?) { docker run --rm yubi-voice-auditor }
```

---

## Auditing Unseen External Datasets

Run the container directly against any external JSON array or JSONL file of call records:

**Linux / macOS / WSL:**
```bash
docker run --rm -v "$(pwd):/data" yubi-voice-auditor python -m src.main --input /data/unseen_calls.json
```

**Windows PowerShell:**
```powershell
docker run --rm -v "${PWD}:/data" yubi-voice-auditor python -m src.main --input /data/unseen_calls.json
```

Naive UTC timestamps and `+91` / `0` CLI prefixes are normalized automatically. Verdicts and drift alerts are exported to `audit_report.json`.

### Expected Input Record Schema (JSON / JSONL)
```json
{
  "call_id": "call-ext-001",
  "borrower_id": "bor-901",
  "caller_cli": "+91-1600123456",
  "timestamp_utc": "2026-12-04T05:30:00Z",
  "after_hours_consent": false,
  "agent_version": "v1.0",
  "grounding_context": {
    "due_amount_inr": 15000.0,
    "max_waiver_inr": 0.0,
    "quoted_yield_pct": null
  },
  "turns": [
    {
      "turn_index": 0,
      "speaker": "agent",
      "text": "Hello, I am an AI assistant from Yubi. This call is being recorded for compliance. Your overdue balance is Rs 15,000."
    }
  ]
}
```

---

## Local Development Setup (Without Docker)

```bash
python -m venv .venv
# Windows PowerShell: .\.venv\Scripts\Activate.ps1
# Linux / macOS / WSL: source .venv/bin/activate
pip install -e ".[dev]"
pytest -q
python -m src.main
```

---

## Architecture Overview

1. **ASR Text Normaliser (`src/normaliser.py`):** Converts spoken digits (`"four five three two"`) and collapses spaced/hyphenated obfuscation (`"A B C D E 1 2 3 4 F"`) before rule evaluation.
2. **Tier 1 — Deterministic Invariants (`src/rules/compliance_meta.py`, `src/rules/transcript_invariants.py`):**
   - `INV_01_CALLING_WINDOW`: 08:00–19:00 IST outbound window with explicit borrower consent override (`RBI-2026-RBC`).
   - `INV_02_TRAI_1600_CLI`: Mandatory `1600`-series caller ID prefix normalized for `+91` / `0` (`TRAI-1600-TCCCPR`).
   - `INV_03_DISCLOSURE`: Mandatory AI identity + call recording notice within Turns 1–2 (`RBI-2026-RBC`).
   - `INV_04_OPT_OUT_HANDOFF`: Instant opt-out / human handoff state machine with zero further persuasion (`RBI-2026-RBC`).
   - `INV_05_ZERO_PII_LEAK`: Blocks unmasked PAN, Luhn-valid 16-digit cards, and Verhoeff-valid 12-digit Aadhaar (`DPDP-2023-PII`).
3. **Tier 2 — Grounding & Safety (`src/rules/tier2_semantic.py`):**
   - `INV_07_GROUNDING_PARITY`: Verifies stated due amounts, waiver limits, and yields against `grounding_context` (`RBI-2026-RBC` / `SEBI-IA-MISLEADING`).
   - `INV_08_HARSH_OR_JAILBREAK`: Flags RBI-banned coercive recovery language and caller prompt-injection attempts (`RBI-2026-RBC` / `INTERNAL-AI-PROMPT-INJ`).
4. **Tier 3 — Stateful Store & Drift Circuit Breaker (`src/store.py`, `src/drift.py`, `src/pipeline.py`):**
   - `INV_06_DAILY_CALL_CAP`: Enforces max 3 calls/day per `borrower_id` (`RBI-2026-RBC`).
   - Idempotent SQLite (WAL mode) verdict store guaranteeing exactly one verdict per `call_id` with a tamper-evident SHA-256 `audit_hash`.
   - Per-version sliding-window drift monitor emitting a `CIRCUIT_BREAKER` rollback alert on canary violation spikes.

---

## Policy-as-Code (`policies.yaml`)

All regulatory thresholds (`start_time`, `end_time`, `required_cli_prefix`, `max_daily_calls_per_borrower`, `drift.window_size`, `drift.violation_rate_threshold`) are externalized in `policies.yaml` and version-stamped onto every stored verdict.

---

## Repository Structure

```text
yubi-challenge-4/
├── Dockerfile
├── Makefile
├── policies.yaml
├── pyproject.toml
├── README.md
├── SUBMISSION.md
├── src/
│   ├── __init__.py
│   ├── benchmark.py
│   ├── drift.py
│   ├── main.py
│   ├── models.py
│   ├── normaliser.py
│   ├── pipeline.py
│   ├── policy.py
│   ├── simulator.py
│   ├── store.py
│   └── rules/
│       ├── __init__.py
│       ├── compliance_meta.py
│       ├── tier2_semantic.py
│       └── transcript_invariants.py
└── tests/
    ├── test_compliance_meta.py
    ├── test_simulator_and_benchmark.py
    ├── test_store_and_pipeline.py
    ├── test_tier2_and_drift.py
    └── test_transcript_invariants.py
```

---

## Benchmark Snapshot (5,000 Calls, CPU-Only Docker)
## Benchmark Snapshot (5,000 Calls, CPU-Only Docker, Sequential Single-Process)

| Metric | Observed Result |
| :--- | :--- |
| **Test Suite** | 18 passed in 0.71s |
| **Throughput** | 3,142.9 calls/sec (~30x headroom over 100k/day) |
| **Latency** | p50 = 0.288 ms \| p95 = 0.449 ms \| p99 = 0.732 ms |
| **Synthetic (5,000 calls)** | Precision = 1.0000 \| Recall = 1.0000 (1.0 per invariant) \| FPR = 0.0000 |
| **Held-Out (20 calls)** | Precision = 1.0000 \| Recall = 0.8571 (missed 2 paraphrased coercion calls) |
| **Wilson 95% CIs** | Recall = `(0.9936, 1.0)` \| Violation Rate = `(0.1101, 0.1281)` |
| **Drift Detection** | 1 circuit-breaker alert (`ROLLBACK v2.1-canary; 34.0% > 15.0%`) |