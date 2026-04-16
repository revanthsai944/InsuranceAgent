from __future__ import annotations

from datetime import date, datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class Decision(str, Enum):
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    PARTIAL = "PARTIAL"
    MANUAL_REVIEW = "MANUAL_REVIEW"


class ReviewStatus(str, Enum):
    PENDING_REVIEW = "PENDING_REVIEW"
    IN_REVIEW = "IN_REVIEW"
    RESOLVED = "RESOLVED"


class LineItem(BaseModel):
    model_config = ConfigDict(extra="ignore")

    label: str
    category: str
    amount: float
    patient_name: str | None = None
    patient_relation: str | None = None
    status: str | None = None
    gross_amount: float | None = None
    paid_amount: float | None = None
    net_amount: float | None = None
    refund_amount: float | None = None
    package_id: str | None = None
    package_name: str | None = None
    package_components: list[str] = Field(default_factory=list)
    service_date: str | None = None
    covered: bool | None = None
    notes: str | None = None


class ClaimMetadataInput(BaseModel):
    model_config = ConfigDict(extra="ignore")

    member_id: str
    member_name: str
    member_join_date: date | None = None
    treatment_date: date
    claim_amount: float | None = None
    hospital: str | None = None
    cashless_request: bool = False
    previous_claims_same_day: int = 0
    pre_authorized: bool = False
    submission_date: date | None = None


class DocumentRecord(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: int | None = None
    filename: str
    content_type: str | None = None
    document_type: str
    file_path: str | None = None
    extracted_text: str = ""
    raw_payload: dict[str, Any] | None = None


class ExtractedClaimData(BaseModel):
    model_config = ConfigDict(extra="ignore")

    patient_name: str | None = None
    patient_age: str | None = None
    doctor_name: str | None = None
    doctor_reg: str | None = None
    diagnosis: str | None = None
    treatment: str | None = None
    hospital_name: str | None = None
    bill_patients: list[str] = Field(default_factory=list)
    medicines_prescribed: list[str] = Field(default_factory=list)
    tests_prescribed: list[str] = Field(default_factory=list)
    procedures: list[str] = Field(default_factory=list)
    billed_items: list[LineItem] = Field(default_factory=list)
    document_dates: list[str] = Field(default_factory=list)
    legible: bool = True
    complete: bool = True
    missing_fields: list[str] = Field(default_factory=list)
    fraud_indicators: list[str] = Field(default_factory=list)
    llm_confidence: float = 0.75
    raw_extraction: dict[str, Any] = Field(default_factory=dict)


class RuleTrace(BaseModel):
    model_config = ConfigDict(extra="ignore")

    stage: str
    status: str
    message: str
    details: dict[str, Any] = Field(default_factory=dict)


class AdjudicationDecision(BaseModel):
    model_config = ConfigDict(extra="ignore")

    claim_id: str
    decision: Decision
    approved_amount: float
    deductions: dict[str, float] = Field(default_factory=dict)
    rejection_reasons: list[str] = Field(default_factory=list)
    rejected_items: list[str] = Field(default_factory=list)
    flags: list[str] = Field(default_factory=list)
    confidence_score: float
    notes: str
    next_steps: str
    review_status: ReviewStatus
    trace: list[RuleTrace] = Field(default_factory=list)


class ClaimSummary(BaseModel):
    model_config = ConfigDict(extra="ignore")

    claim_id: str
    member_id: str
    member_name: str
    treatment_date: date
    claim_amount: float
    decision: Decision
    approved_amount: float
    confidence_score: float
    review_status: ReviewStatus
    created_at: datetime


class ClaimDetail(ClaimSummary):
    metadata: ClaimMetadataInput
    extracted_data: ExtractedClaimData
    decision_payload: AdjudicationDecision
    documents: list[DocumentRecord] = Field(default_factory=list)


class ReviewQueueItem(BaseModel):
    model_config = ConfigDict(extra="ignore")

    claim_id: str
    member_name: str
    treatment_date: date
    claim_amount: float
    confidence_score: float
    review_status: ReviewStatus
    flags: list[str] = Field(default_factory=list)
    notes: str
    created_at: datetime


class ReviewStatusUpdate(BaseModel):
    review_status: ReviewStatus


class FixtureRunResult(BaseModel):
    case_id: str
    case_name: str
    passed: bool
    expected_decision: str
    actual_decision: str
    actual_payload: AdjudicationDecision
    mismatches: list[str] = Field(default_factory=list)


class FixtureRunResponse(BaseModel):
    results: list[FixtureRunResult]
