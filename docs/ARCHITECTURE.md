# CalibraTrace Architecture

## System Overview

```mermaid
flowchart LR
    UI["React + Vite + Tailwind UI"] -->|REST JSON| API["FastAPI Backend"]
    API --> ORCH["Persistent Agent Orchestrator"]
    ORCH -->|Callable Tools| TOOLS["SQLite / Python Tools"]
    TOOLS -->|Math & Verdicts| ENG["Deterministic Assessment Engine"]
    ORCH -->|Checkpoints & Events| DB[("SQLite + SQLAlchemy")]
```

## Agent Orchestration Lifecycle

1. `CERTIFICATE_PENDING_CONFIRMATION` (blocks investigation creation until `confirmed_by_human == True`)
2. `RETRIEVING_EVIDENCE` (`retrieve_measurements`, `retrieve_daily_verifications`)
3. `DETECTING_GAPS` (`detect_evidence_gaps` — separates `missing_evidence` from `quality_alerts`)
4. `ASSESSING_MEASUREMENTS` (`assess_measurement_tool` — per-measurement transactional checkpointing)
5. `TRACING_BATCHES` (`trace_affected_batches` — links flagged measurements to actual `batch_id`s)
6. `DRAFTING_REPORT` (`draft_report` — generates evidence-linked Markdown draft)
7. `AWAITING_HUMAN_REVIEW` (persists human quality-officer review)

## Interruption & Recovery

- `assessment_results` enforces `UniqueConstraint(investigation_id, measurement_id)`.
- Each measurement assessment is committed in its own transaction.
- On `resume`, already-committed `measurement_id`s are skipped, already-completed steps are bypassed, and duplicate `resume` calls are idempotent.
- Concurrent `run`/`resume` calls while `status == "running"` are rejected with `409 Conflict`.

## Deterministic Assessment Methodology

- **Units:** `g` and `kg` normalized to grams; missing or unsupported units (e.g. `pcs`) return `not_enough_data`.
- **Error ($E = \text{Measured} - \text{Reference}$):** $\text{Corrected} = \text{Recorded} - E$.
- **Correction ($C = \text{Reference} - \text{Measured}$):** $\text{Corrected} = \text{Recorded} + C$.
- **Uncertainty:** `expanded` requires documented $k > 0$; `standard` converts via $U = k \times u$ only when $k > 0$ is documented (never assumes $k = 2$).
- **Screening Interval:** $[\text{Corrected} - U,\; \text{Corrected} + U]$ compared against $L_{\min}$.
