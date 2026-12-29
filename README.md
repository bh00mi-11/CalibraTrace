# CalibraTrace

**An evidence-linked, resumable agentic AI calibration impact investigation system.**

CalibraTrace helps manufacturing quality teams reconstruct the potential historical impact of a weighing instrument's calibration failure across recorded measurements, daily verification checks, and production batches—while keeping all numerical calculations deterministic and all product-release decisions strictly with human quality officers.

---

## Key Features

- **Controlled Certificate Ingestion & Human Confirmation Gate:** Parses structured JSON or `key: value` calibration certificates, preserves original text, flags missing fields without inventing values, and blocks investigation creation until a human confirms the extracted values.
- **Deterministic Screening Engine:** Normalizes `g` and `kg` units, applies documented Error ($E = \text{Measured} - \text{Reference}$) or Correction ($C = \text{Reference} - \text{Measured}$) conventions, handles expanded and standard uncertainty (requiring a justified coverage factor $k$), and classifies measurements into `within_available_margin`, `could_flip`, or `not_enough_data`.
- **Tool-Driven Persistent Agent Orchestrator:** Executes a persisted state machine (`RETRIEVING_EVIDENCE` $\rightarrow$ `DETECTING_GAPS` $\rightarrow$ `ASSESSING_MEASUREMENTS` $\rightarrow$ `TRACING_BATCHES` $\rightarrow$ `DRAFTING_REPORT` $\rightarrow$ `AWAITING_HUMAN_REVIEW`) with per-measurement SQLite checkpoints.
- **Interruption & Process-Restart Recovery:** Supports interrupting mid-assessment, surviving a backend process restart, and resuming idempotently without duplicating assessment results or batch associations.
- **Separated Quality Alerts & Missing Evidence:** Missing daily verifications create evidence gaps; documented failed daily checks create separate quality alerts that remain visible even when numeric verdicts are `within_available_margin`.
- **Industrial Quality UI:** React + Vite + Tailwind CSS interface connected to the FastAPI backend.

---

## Architecture & Tech Stack

- **Backend:** Python 3.11+, FastAPI, SQLAlchemy, SQLite (`PRAGMA foreign_keys=ON`), Pydantic, Pytest
- **Frontend:** React, Vite, Tailwind CSS, Lucide Icons

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the full system diagram, database relationships, and calculation methodology.

---

## Setup & Startup

### 1. Backend
```bash
cd backend
pip install -r requirements.txt
python -m uvicorn app.main:app --reload --port 8000
```
On startup, the backend initializes `calibratrace.db` and idempotently seeds the synthetic `BAL-001` demonstration dataset.

### 2. Frontend
```bash
cd frontend
cp .env.example .env
npm install
npm run dev
```
Open the URL printed by Vite (typically `http://localhost:5173`).

### 3. Run Automated Tests
```bash
cd backend
python -m pytest -v
```

---

## Synthetic Demonstration Dataset (`BAL-001`)

The repository includes a reproducible synthetic dataset for demonstration and testing:
- **1 Instrument:** `BAL-001` (Mettler Toledo Industrial Balance #1)
- **3 Production Batches:** `BATCH-2026-101`, `BATCH-2026-102`, `BATCH-2026-103` ($L_{\min} = 500.0\text{ g}$)
- **2 Daily Verifications:** Day 1 (`pass`), Day 2 (**missing** $\rightarrow$ evidence gap), Day 3 (`fail` $\rightarrow$ quality alert)
- **6 Measurements:** Normal, boundary (`503.0 g`), `kg` unit (`0.503 kg`), missing `batch_id`, Day 3 measurement, and unsupported unit (`pcs`).

---

## Responsible AI & Limitations

- **Synthetic Data Only:** All included records are synthetic demonstration data. This does not constitute industrial validation or regulatory compliance.
- **Screening Heuristic Only:** Applying a later calibration result to historical measurements is a screening heuristic and does not establish the actual historical instrument error at the time of measurement.
- **No Safety Certification:** Screening verdicts (`within_available_margin`, `could_flip`, `not_enough_data`) and draft reports are **not** product safety approvals or release authorizations. Human quality-officer review is mandatory.
- **Controlled Certificate Format:** The current prototype supports structured JSON and `key: value` text certificates (not arbitrary PDF/image OCR).
