from __future__ import annotations

import json
from contextlib import asynccontextmanager
from typing import Annotated

import uvicorn
from fastapi import FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware

from .database import initialize_database
from .policy import build_public_policy
from .schemas import ClaimDetail, ClaimMetadataInput, ClaimSummary, FixtureRunResponse, ReviewQueueItem, ReviewStatusUpdate
from .services.claims import ClaimService
from .services.extraction import StructuredExtractionError


claim_service = ClaimService()


@asynccontextmanager
async def lifespan(_: FastAPI):
    initialize_database()
    yield


app = FastAPI(title="OPD Claim Adjudication Agent", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/policy")
def get_policy() -> dict:
    return build_public_policy()


@app.post("/api/claims", response_model=ClaimDetail)
async def create_claim(
    metadata: Annotated[str, Form(...)],
    files: Annotated[list[UploadFile], File(default_factory=list)],
) -> ClaimDetail:
    try:
        parsed_metadata = ClaimMetadataInput.model_validate(json.loads(metadata))
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Invalid metadata payload: {exc}") from exc
    try:
        return await claim_service.create_claim(parsed_metadata, files)
    except StructuredExtractionError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.get("/api/claims", response_model=list[ClaimSummary])
def list_claims(
    decision: str | None = Query(default=None),
    review_status: str | None = Query(default=None),
    search: str | None = Query(default=None),
) -> list[ClaimSummary]:
    return claim_service.list_claims(decision=decision, review_status=review_status, search=search)


@app.get("/api/claims/{claim_id}", response_model=ClaimDetail)
def get_claim(claim_id: str) -> ClaimDetail:
    try:
        return claim_service.get_claim_detail(claim_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Claim not found") from exc


@app.get("/api/review-queue", response_model=list[ReviewQueueItem])
def review_queue() -> list[ReviewQueueItem]:
    return claim_service.list_review_queue()


@app.patch("/api/claims/{claim_id}/review-status", response_model=ClaimDetail)
def patch_review_status(claim_id: str, payload: ReviewStatusUpdate) -> ClaimDetail:
    try:
        return claim_service.set_review_status(claim_id, payload.review_status)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Claim not found") from exc


@app.post("/api/test-cases/run", response_model=FixtureRunResponse)
def run_test_cases() -> FixtureRunResponse:
    return claim_service.run_fixture_cases()


def main() -> None:
    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=True)
