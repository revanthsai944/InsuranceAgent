## Backend

FastAPI backend for the OPD Claim Adjudication Agent.

Primary ingestion focus:

- PDFs via PyMuPDF
- images via multimodal extraction when an OpenAI-compatible vision model is configured

Quick start:

```powershell
uv sync --dev
uv run uvicorn app.main:app --reload
```

Run tests:

```powershell
uv run pytest
```

Test PDF-to-text extraction against real files:

```powershell
$env:LLM_BASE_URL="http://localhost:11434"
$env:LLM_MODEL="gemma4:latest"
.\.venv\Scripts\python.exe .\scripts\test_pdf_to_text.py .\data\uploads\CLM_20260409_7C154047\Prescription.pdf .\data\uploads\CLM_20260409_7C154047\Bill.pdf
```

See the root project README for architecture, API, and environment details:

- [`../README.md`](../README.md)
