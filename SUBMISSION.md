**Submission Header:** Problem 4 – AI Voice Agent Safety & Invariant Verification
**Candidate Name:** Suriya Senthilkumar 
**Institution & Roll Identifier:** [college of engineering Guindy| 2023103083]
**GitHub Repository Link:** https://github.com/suriyaSEnthilkumarSD/yubi-challenge-4
**Target Commit Hash:** See submission email (final commit SHA)

## 1. Problem Definition
AI voice agents making 100,000 calls/day in Indian fintech risk hallucinations, harsh recovery language, PII leaks and compliance breaches. Auditing every call with an LLM judge is slow, costly and non-deterministic. The task: a high-throughput, deterministic framework that enforces hard regulatory and safety invariants continuously and detects fleet-wide behavioral drift.

## 2. Solution Approach with Use Case
A compliance team configures regulatory thresholds in `policies.yaml` (Policy-as-Code). As calls complete:
1. Transcripts pass through an ASR normaliser that collapses spoken digits and spaced/hyphenated obfuscation.
2. Stateless Tier 1 and Tier 2 validators evaluate 8 compliance and safety invariants, returning structured evidence (`invariant_id`, `regulatory_ref`, `turn_index`, `matched_span`).
3. An atomic persistence layer enforces idempotency (exactly one verdict per `call_id`), checks cross-call daily frequency caps per `borrower_id`, and stamps each verdict with a SHA-256 `audit_hash`.
4. A sliding-window drift monitor tracks violation rates per `agent_version` and emits a `CIRCUIT_BREAKER` rollback alert on canary regressions.

**Key Trade-Off:** Deterministic, zero-network CPU verification instead of LLM judges: sub-millisecond latency and full offline reproducibility, at the cost of semantic recall limited to defined pattern classes.

## 3. User Interface Design
A backend auditor needs no web UI. `make run` prints throughput, latency percentiles, per-invariant recall, held-out results, Wilson CIs and circuit-breaker alerts, and writes `audit_report.json`. `python -m src.main --input <file>` audits external JSON/JSONL; malformed records are reported as `rejected: invalid schema` without aborting the batch.

## 4. System Architecture & Technical Approach
The system uses a 3-tier `asyncio` pipeline in pinned Python `3.11.9-slim` with Pydantic v2 schemas (including speaker alias normalisation for `customer`/`caller`/`bot`) and embedded SQLite (WAL mode):
* **Anti-Obfuscation Normaliser:** Converts spoken digits and collapses single-character runs before regex evaluation.
* **Tier 1 (Deterministic):** Opening AI/recording disclosure (`INV_03`); strict 1-turn post-opt-out handoff (`INV_04`, intentionally capped at one closing turn to prevent lingering persuasion); IST calling window (`INV_01`, 08:00–19:00 with consent override); TRAI `1600`-series CLI check (`INV_02`, normalized for `+91`/`0`); and Luhn/Verhoeff checksum-validated PII detection (`INV_05`), which cuts false positives on random 12/16-digit numeric IDs by ~90%.
* **Tier 2 (Grounding & Safety):** Checks numeric financial claims against `grounding_context` (`INV_07`) and flags RBI-banned coercive tactics and prompt injections (`INV_08`).
* **Tier 3 (Stateful & Drift):** SQLite `PRIMARY KEY` enforces idempotency; indexed `(borrower_id, call_date_ist)` lookups enforce the daily cap (`INV_06`). A per-version sliding window (`deque`) triggers rollback alerts on spikes.

## 5. Invariants, Concurrency & Edge Conditions
Verified across 18 automated tests (`pytest`) and a 20-call hand-written held-out set:
* **Exactly-once verdict per `call_id`:** Concurrent 5x replays produce 1 DB row, identical `audit_hash`, and zero double-counting.
* **Zero-drop async batching:** Bounded worker pool guarded by `asyncio.Lock` for atomic check-and-write.
* **Held-out & edge cases:** spaced PANs, spoken-digit cards, speaker aliases, `+91` prefixes, naive timestamps, malformed records. Known limit: novel paraphrased coercion needs an async LLM audit sample in production.

## 6. Empirical Benchmarks & Performance Metrics
Executed inside Docker (`python:3.11.9-slim`, CPU-only, sequential single-process benchmark, 5,000 calls, `seed=42`, 35% canary spike on final 400 calls):
* **Throughput:** 3,142.9 calls/sec in 1.591s (sequential, in-memory) ≈ 2,700× the average 100k/day rate (1.16 calls/s) and ≈ 300× a 10 calls/s peak.
* **Latency:** p50 = 0.288 ms | p95 = 0.449 ms | p99 = 0.732 ms.
* **Synthetic (5,000 calls):** Precision = 1.0000 | Recall = 1.0000 (1.0 across all 8 invariants) | FPR = 0.0000 | Wilson 95% Recall CI = `(0.9936, 1.0)`.
* **Held-Out (20 hand-written calls):** Precision = 1.0000 | Recall = 0.8571 (12/14 breaches caught; missed 2 subtle paraphrased coercion calls: `ho-inv08-paraphrase-hr`, `ho-inv08-paraphrase-social`).
* **Drift Detection:** 1 circuit-breaker alert (`ROLLBACK v2.1-canary; 34.0% > 15.0%`).

## 7. Trade-Off Analysis & Scalability Limits
Embedded SQLite with an in-process `asyncio.Lock` serializes writes within a single process, and `INV_06` daily-cap verdicts depend on call arrival order. At **10x+ scale** (1M+ calls/day), write-lock contention and cross-node state become the bottlenecks. **Remediation:** partition ingestion in Kafka by `borrower_id`, scale stateless validator pods horizontally, and swap `VerdictStore` for Redis atomic counters over sharded PostgreSQL.

## 8. AI Assistance Audit Log
**Tools Used:** Gemini (architecture, code, and test scaffolding).
**Documented AI Defects & Fixes:**
1. **Logic defect (`INV_03`):** AI-generated disclosure regexes only matched template phrases (`"AI assistant"`, `"call is recorded"`), falsely flagging natural openings like `"I'm an AI. This call may be recorded."` We broadened both patterns and added unit/held-out tests.
2. **Container defect:** Initial `Dockerfile` used `ZoneInfo("Asia/Kolkata")` on `python:3.11-slim` without `tzdata`. We pinned `python:3.11.9-slim` and `tzdata==2024.2`, verified clean inside Docker.
