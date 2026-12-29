# CalibraTrace Demonstration Script

## 3-Minute Demo Flow

1. **Overview & Instrument (`BAL-001`):** Show the dashboard metrics and `BAL-001` synthetic record.
2. **Certificate Upload & Human Confirmation Gate:** Upload the sample JSON certificate, inspect extracted fields, and confirm values.
3. **Create & Interrupt Investigation:** Create an investigation for `BAL-001` (Dec 1–3, 2026) and click **Run & Interrupt (2)** to pause after 2 of 6 assessments.
4. **Resume Without Duplication:** Click **Resume** (or restart the backend process and resume). Show that the remaining 4 measurements complete cleanly with 6 total results and 0 duplicates.
5. **Inspect Workspace:** Highlight:
   - Separate **Quality Alerts** (Day 3 failed daily verification) and **Missing Evidence** (Day 2 missing daily check, missing `batch_id`, unsupported `pcs` unit).
   - Measurement-level verdicts (`within_available_margin`, `could_flip`, `not_enough_data`).
   - Affected batches (`BATCH-2026-101`, `BATCH-2026-102`, `BATCH-2026-103`).
   - Persisted tool execution timeline.
6. **Draft Report & Human Review:** Open the generated report, note the non-certification disclaimer, and record human review.

## Technical Differentiators

- **Deterministic Math:** Zero LLM arithmetic; all verdicts come from unit-tested Python.
- **Process-Restart Recovery:** Per-measurement SQLite checkpoints survive server restarts.
- **Honest Uncertainty & Gap Handling:** Never fabricates missing records or assumes $k=2$.

## Known Limitations

- Controlled JSON/`key: value` certificate format only (no PDF/image OCR).
- Synthetic dataset only; not validated for real-world regulatory use.
