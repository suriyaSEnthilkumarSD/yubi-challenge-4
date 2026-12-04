**Submission Header:** Problem 4 – AI Voice Agent Safety & Invariant Verification
**Candidate Name:** Suriya senthilkumar 
**Institution & Roll Identifier:** [college of engineering Guindy |2023103083]
**GitHub Repository Link:** [Your GitHub Repo URL]
**Target Commit Hash:** See frozen HEAD SHA in submission email

## 1. Problem Definition
Autonomous AI voice agents operating at 100,000 calls/day in Indian fintech face severe regulatory and reputational risk from hallucinations, harsh recovery language, PII leaks, and compliance breaches. Auditing every call via LLM-as-a-Judge is prohibitively slow, costly, and non-deterministic. The challenge is engineering a high-throughput, deterministic verification framework that enforces hard regulatory and safety invariants continuously while detecting fleet-wide behavioral drift.

## 2. Solution Approach with Use Case
A compliance team configures regulatory thresholds in `policies.yaml` (Policy-as-Code). As calls complete:
1. Transcripts pass through an ASR normaliser that collapses spoken digits and spaced/hyphenated obfuscation.
2. Stateless Tier 1 and Tier 2 validators evaluate 8 compliance and safety invariants, returning structured evidence (`invariant_id`, `regulatory_ref`, `turn_index`, `matched_span`).
3. An atomic persistence layer enforces idempotency (exactly one verdict per `call_id`), checks cross-call daily frequency caps per `borrower_id`, and stamps each verdict with a SHA-256 `audit_hash`.
4. A sliding-window drift monitor tracks violation rates per `agent_version` and emits a `CIRCUIT_BREAKER` rollback alert on canary regressions.

**Key Trade-Off:** We prioritized deterministic, zero-network CPU verification over external LLM judges. This guarantees sub-millisecond latency, 100% offline reproducibility, and zero API rate-limit failures, while bounding semantic recall to explicitly defined pattern classes.

## 3. User Interface Design
For a backend 100k-calls/day auditing engine, a heavy web UI adds unnecessary container bloat. Instead, `make run` outputs a structured executive summary to stdout (throughput, p50/p95/p99 latency, Wilson 95% CIs, and circuit-breaker alerts) and exports machine-readable `audit_report.json`. Evaluators can also audit unseen external datasets directly via `python -m src.main --input <calls.json|jsonl>`.

## 4. System Architecture & Technical Approach
The system uses a 3-tier `asyncio` pipeline in Python 3.11 with Pydantic v2 schemas and embedded SQLite (WAL mode):
* **Anti-Obfuscation Normaliser:** Converts spoken digits and collapses single-character runs before regex evaluation.
* **Tier 1 (Deterministic):** State machines for opening AI/recording disclosure (`INV_03`) and instant opt-out honoring (`INV_04`); timezone-aware IST calling window (`INV_01`, 08:00–19:00 IST with explicit consent override); TRAI `1600`-series CLI check (`INV_02`, normalized for `+91`/`0` prefixes); and Luhn/Verhoeff checksum-validated PII detection (`INV_05`) to prevent false positives on random order IDs.
* **Tier 2 (Grounding & Safety):** Extracts numeric financial claims (due amounts, waivers, yields) against `grounding_context` (`INV_07`) and flags RBI-banned harsh tactics and caller prompt injections (`INV_08`).
* **Tier 3 (Stateful & Drift):** SQLite `PRIMARY KEY` enforces idempotent verdicts and indexed `(borrower_id, call_date_ist)` lookups enforce the daily call cap (`INV_06`). A per-version sliding window (`deque`) triggers rollback alerts on spikes.

## 5. Invariants, Concurrency & Edge Conditions
Non-negotiable invariants proven in `tests/` (17 automated tests):
* **Exactly-once verdict per `call_id`:** Concurrent 5x replays produce 1 DB row, identical `audit_hash`, and zero double-counting against daily caps.
* **Zero-drop async batching:** Bounded worker pool verified on concurrent batches with `asyncio.Lock` guarding atomic check-and-write.
* **Adversarial & unseen edge cases:** Hardened against spaced PANs, spoken-digit Luhn cards, invalid-checksum decoy IDs, `+91` CLI prefixes, naive UTC timestamps, consent overrides, and mid-stream canary drift. Known limit: novel paraphrased coercion outside defined regex classes requires an async Tier 3 LLM audit sample in production.

## 6. Empirical Benchmarks & Performance Metrics
Executed inside Docker (`python:3.11-slim`, single container, CPU-only, 5,000 procedurally generated calls with `seed=42`, 10% baseline breach rate, 35% canary spike on final 400 calls):
* **Throughput:** 3,075.2 calls/sec (projected **265M+ calls/day**, >2,600x the 100k/day target) in 1.626s.
* **Latency:** p50 = 0.285 ms | p95 = 0.473 ms | p99 = 0.688 ms.
* **Detection Quality (defined obfuscation classes):** Precision = 1.0000 | Recall = 1.0000 | F1 = 1.0000 | FPR = 0.0000.
* **Wilson 95% CIs:** Recall = `(0.9936, 1.0)` | Violation Rate = `(0.1101, 0.1281)`.
* **Drift Detection:** Tripped 1 circuit-breaker alert (`ROLLBACK v2.1-canary; 34.0% > 15.0%`).

## 7. Trade-Off Analysis & Scalability Limits
Embedded SQLite with an in-process `asyncio.Lock` delivers deterministic single-container execution but serializes writes on a single node. At **10x+ distributed scale** (1M+ calls/day across multiple regions), the bottleneck shifts to write lock contention and cross-node daily-cap state. **Remediation:** Decouple ingestion via Kafka partitioned by `borrower_id`, run stateless horizontal validator pods, and swap `VerdictStore` for Redis (atomic daily-cap counters) backed by sharded PostgreSQL/MongoDB with 6-month TTL retention.

## 8. AI Assistance Audit Log
**Tools Used:** Gemini (architecture design, code generation, and test scaffolding).
**Documented AI Defect & Fix:** The initial AI-generated `Dockerfile` and `pyproject.toml` used `ZoneInfo("Asia/Kolkata")` on `python:3.11-slim` without pinning `tzdata`, and omitted `asyncio_default_fixture_loop_scope` in pytest config. Because slim Debian images exclude OS timezone tables, `ZoneInfo` fails at runtime in clean containers. We diagnosed this during container-first verification, pinned `tzdata==2024.2`, configured `asyncio_default_fixture_loop_scope = "function"`, and validated zero-warning execution inside Docker.