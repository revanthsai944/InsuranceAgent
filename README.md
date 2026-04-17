# InsuranceAgent

AI-assisted OPD claim adjudication platform built from the Plum assignment package in [`Docs/`](./Docs).

The project combines:

- a FastAPI backend for ingestion, extraction, adjudication, persistence, and review workflows
- a React operations UI for claim intake, claim history, decision inspection, and manual review
- policy, rules, fixtures, and sample documents that drive deterministic decisioning

For the system design, see [Docs/architecture.md](./Docs/architecture.md).

## Features

- Accepts claim metadata plus one or more uploaded supporting documents
- Processes PDFs, images, and plain-text style documents
- Uses PyMuPDF first for text PDFs and scanned PDF page rendering
- Uses an OpenAI-compatible multimodal model for image/scanned-document extraction when configured
- Normalizes extracted facts into structured claim data
- Falls back to deterministic heuristic extraction when no LLM is configured
- Applies policy-driven adjudication rules with traceable rule outputs
- Persists claims, documents, extraction payloads, and decisions in SQLite
- Supports manual review workflows for risky or ambiguous cases
- Covers bill edge cases including:
  - family bills with multiple patients
  - partial payments
  - cancelled items
  - refunds
  - package deals

## Repository Layout

- [`backend/`](./backend): FastAPI app, extraction pipeline, adjudication engine, persistence, tests
- [`frontend/`](./frontend): React + Vite operator workbench
- [`Docs/`](./Docs): assignment docs, policy terms, adjudication rules, fixtures, sample documents, architecture

## Architecture Summary

High-level request flow:

1. The operator submits claim metadata and files from the frontend.
2. The backend stores uploaded files and extracts document text.
3. The extraction layer converts document content into structured claim facts.
4. The adjudication layer applies deterministic policy and coverage rules.
5. The system stores the claim, extracted data, and decision in SQLite.
6. The frontend loads the decision, trace, review status, and document previews.

```mermaid
flowchart LR
    U[Operator / Claims Team] --> F[Frontend<br/>React + Vite]
    F -->|POST /api/claims<br/>GET /api/claims<br/>GET /api/review-queue<br/>PATCH review status| A[FastAPI Backend]

    subgraph Backend
        A[API Layer<br/>backend/app/main.py]
        S[ClaimService<br/>services/claims.py]
        D[DocumentProcessor<br/>services/document_processing.py]
        E[ClaimExtractor<br/>services/extraction.py]
        J[Adjudicator<br/>services/adjudication.py]
        P[Policy Loader<br/>policy.py]
        DB[(SQLite<br/>claims + claim_documents)]
        FS[File Storage<br/>backend/data/uploads]
    end

    A --> S
    S --> FS
    S --> D
    S --> E
    S --> J
    S --> DB

    subgraph Document Ingestion
        PDF[PDFs]
        IMG[Images]
        TXT[Text / Markdown / Other]
        PM[PyMuPDF]
        MD[MarkItDown / plain text]
        VLM[OpenAI-compatible Vision LLM]
    end

    PDF --> PM
    IMG --> VLM
    TXT --> MD
    PM --> D
    MD --> D
    VLM --> D
    VLM --> E

    subgraph Rules and Inputs
        DOCS[Docs/<br/>policy_terms.json<br/>test_cases.json<br/>sample_documents]
    end

    DOCS --> P
    P --> J

    J --> DEC[Decision Output<br/>APPROVED / PARTIAL / REJECTED / MANUAL_REVIEW<br/>with trace, notes, flags]
    DB --> A
    DEC --> A
    A --> F
```

More detail is in [Docs/architecture.md](./Docs/architecture.md).

## Tech Stack

### Backend

- FastAPI
- Pydantic
- SQLite
- PyMuPDF
- MarkItDown
- httpx
- `uv`

### Frontend

- React
- Vite
- Jotai
- Tailwind CSS

### LLM Integration

- OpenAI-compatible `/v1/chat/completions` APIs
- optional multimodal support for scanned documents and images

## Quick Start

### 1. Start the backend

```powershell
cd backend
uv sync --dev
uv run uvicorn app.main:app --reload
```

Backend default URL:

```text
http://localhost:8000
```

### 2. Start the frontend

```powershell
cd frontend
npm install
npm run dev
```

Frontend default URL:

```text
http://localhost:5173
```

### 3. Open the UI

Use the frontend to:

- submit claims
- inspect claim decisions
- search claim history
- work manual review items
- run the fixture suite

## Environment Variables

The backend works without an LLM, but scanned documents and image-heavy inputs improve when one is configured.

### Backend

```powershell
$env:LLM_BASE_URL="http://localhost:11434/v1"
$env:LLM_API_KEY="dummy-or-real-key"
$env:LLM_MODEL="gpt-oss:latest"
$env:LLM_TIMEOUT_SECONDS="25"
```

Notes:

- `LLM_BASE_URL` should point to an OpenAI-compatible API.
- `LLM_MODEL` should support multimodal inputs if you want image/scanned-document fallback.

### Frontend

```env
VITE_API_BASE_URL=http://localhost:8000
```

## API Overview

### Health and reference data

- `GET /health`
- `GET /api/policy`

### Claim workflow

- `POST /api/claims`
- `GET /api/claims`
- `GET /api/claims/{claim_id}`
- `PATCH /api/claims/{claim_id}/review-status`

### Review and fixtures

- `GET /api/review-queue`
- `POST /api/test-cases/run`

### Claim submission format

`POST /api/claims` expects multipart form data:

- `metadata`: JSON string
- `files`: one or more uploaded files

Example metadata payload:

```json
{
  "member_id": "EMP001",
  "member_name": "Rajesh Kumar",
  "member_join_date": "2024-01-01",
  "treatment_date": "2024-11-01",
  "claim_amount": 1500,
  "hospital": "Apollo Clinic",
  "cashless_request": false,
  "previous_claims_same_day": 0,
  "pre_authorized": false
}
```

## Edge Cases Covered

The adjudication and sample data now cover:

- multi-patient family bills
- partially paid bills where only the paid portion is reimbursable
- cancelled bill items that must be excluded
- refunded line items that reduce net payable amount
- package deals that may route to manual review when covered and excluded components are mixed

Implementation plan and notes:

- [Docs/edge_cases_plan.md](./Docs/edge_cases_plan.md)

Examples:

- [Docs/sample_documents/family_bill.md](./Docs/sample_documents/family_bill.md)
- [Docs/sample_documents/family_prescription.md](./Docs/sample_documents/family_prescription.md)
- [Docs/sample_documents/edge_case_approved_claim.md](./Docs/sample_documents/edge_case_approved_claim.md)
- [Docs/sample_documents/edge_case_rejected_claim.md](./Docs/sample_documents/edge_case_rejected_claim.md)

## Testing

### Backend

```powershell
cd backend
uv run pytest
```

### Frontend

```powershell
cd frontend
npm run lint
npm run build
```

## Project Documents

- [Docs/architecture.md](./Docs/architecture.md): system design and request flow
- [Docs/plum_intern_assignment.md](./Docs/plum_intern_assignment.md): original assignment
- [Docs/policy_terms.json](./Docs/policy_terms.json): coverage configuration
- [Docs/adjudication_rules.md](./Docs/adjudication_rules.md): business rules reference
- [Docs/test_cases.json](./Docs/test_cases.json): fixture suite
- [Docs/sample_documents_guide.md](./Docs/sample_documents_guide.md): sample document guidance

## Notes and Tradeoffs

- Final decisions are deterministic; the LLM is used for extraction and normalization, not rule ownership.
- The system is intentionally conservative for ambiguous package/family scenarios and will prefer manual review over unsafe auto-approval.
- Structured fixture inputs are more deterministic than raw OCR-style markdown documents for validating complex edge cases.

## Subproject READMEs

- [backend/README.md](./backend/README.md)
- [frontend/README.md](./frontend/README.md)
