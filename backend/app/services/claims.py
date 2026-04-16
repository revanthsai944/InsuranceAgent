from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from uuid import uuid4

from fastapi import UploadFile

from ..config import get_settings
from ..database import (
    get_approved_total_for_member,
    get_claim_row,
    get_document_rows,
    insert_claim,
    list_claim_rows,
    update_claim_review_status,
)
from ..policy import load_test_cases
from ..schemas import (
    ClaimDetail,
    ClaimMetadataInput,
    ClaimSummary,
    DocumentRecord,
    ExtractedClaimData,
    FixtureRunResponse,
    FixtureRunResult,
    ReviewQueueItem,
    ReviewStatus,
)
from .adjudication import Adjudicator
from .document_processing import DocumentProcessor
from .extraction import ClaimExtractor


class ClaimService:
    def __init__(self) -> None:
        self._settings = get_settings()
        self._document_processor = DocumentProcessor()
        self._extractor = ClaimExtractor()
        self._adjudicator = Adjudicator()

    async def create_claim(self, metadata: ClaimMetadataInput, files: list[UploadFile]) -> ClaimDetail:
        claim_id = f"CLM_{datetime.utcnow():%Y%m%d}_{uuid4().hex[:8].upper()}"
        documents = await self._save_and_process_files(claim_id, files)
        extracted = self._extractor.extract(metadata, documents)
        claim_amount = metadata.claim_amount or sum(item.amount for item in extracted.billed_items)
        if not metadata.claim_amount and claim_amount:
            metadata = metadata.model_copy(update={"claim_amount": claim_amount})

        prior_approved_total = get_approved_total_for_member(metadata.member_id, metadata.treatment_date.year)
        decision = self._adjudicator.adjudicate(
            claim_id=claim_id,
            metadata=metadata,
            extracted=extracted,
            document_count=len(documents),
            prior_approved_total=prior_approved_total,
        )
        insert_claim(
            claim_id=claim_id,
            member_id=metadata.member_id,
            member_name=metadata.member_name,
            treatment_date=metadata.treatment_date.isoformat(),
            claim_amount=float(metadata.claim_amount or 0),
            decision=decision.decision.value,
            approved_amount=decision.approved_amount,
            confidence_score=decision.confidence_score,
            review_status=decision.review_status.value,
            metadata_json=metadata.model_dump(mode="json"),
            extracted_json=extracted.model_dump(mode="json"),
            decision_json=decision.model_dump(mode="json"),
            documents=[document.model_dump(mode="json") for document in documents],
        )
        return self.get_claim_detail(claim_id)

    def list_claims(
        self,
        *,
        decision: str | None = None,
        review_status: str | None = None,
        search: str | None = None,
    ) -> list[ClaimSummary]:
        rows = list_claim_rows(decision=decision, review_status=review_status, search=search)
        return [self._row_to_summary(row) for row in rows]

    def get_claim_detail(self, claim_id: str) -> ClaimDetail:
        row = get_claim_row(claim_id)
        if row is None:
            raise KeyError(claim_id)

        metadata = ClaimMetadataInput.model_validate(json.loads(row["metadata_json"]))
        extracted = ExtractedClaimData.model_validate(json.loads(row["extracted_json"]))
        decision_payload = json.loads(row["decision_json"])
        decision_payload["review_status"] = row["review_status"]
        documents = [
            DocumentRecord.model_validate(
                {
                    "id": document_row["id"],
                    "filename": document_row["filename"],
                    "content_type": document_row["content_type"],
                    "document_type": document_row["document_type"],
                    "file_path": document_row["file_path"],
                    "extracted_text": document_row["extracted_text"],
                    "raw_payload": json.loads(document_row["raw_payload"] or "{}"),
                }
            )
            for document_row in get_document_rows(claim_id)
        ]
        summary = self._row_to_summary(row)
        return ClaimDetail(
            **summary.model_dump(mode="python"),
            metadata=metadata,
            extracted_data=extracted,
            decision_payload=decision_payload,
            documents=documents,
        )

    def list_review_queue(self) -> list[ReviewQueueItem]:
        claims = self.list_claims(decision="MANUAL_REVIEW")
        queue_items: list[ReviewQueueItem] = []
        for claim in claims:
            detail = self.get_claim_detail(claim.claim_id)
            queue_items.append(
                ReviewQueueItem(
                    claim_id=detail.claim_id,
                    member_name=detail.member_name,
                    treatment_date=detail.treatment_date,
                    claim_amount=detail.claim_amount,
                    confidence_score=detail.confidence_score,
                    review_status=detail.review_status,
                    flags=detail.decision_payload.flags,
                    notes=detail.decision_payload.notes,
                    created_at=detail.created_at,
                )
            )
        return queue_items

    def set_review_status(self, claim_id: str, review_status: ReviewStatus) -> ClaimDetail:
        if get_claim_row(claim_id) is None:
            raise KeyError(claim_id)
        update_claim_review_status(claim_id, review_status.value)
        detail = self.get_claim_detail(claim_id)
        decision_payload = detail.decision_payload.model_copy(update={"review_status": review_status})
        return detail.model_copy(update={"review_status": review_status, "decision_payload": decision_payload})

    def run_fixture_cases(self) -> FixtureRunResponse:
        results: list[FixtureRunResult] = []
        for case in load_test_cases()["test_cases"]:
            input_data = case["input_data"]
            metadata = ClaimMetadataInput.model_validate(
                {
                    "member_id": input_data["member_id"],
                    "member_name": input_data["member_name"],
                    "member_join_date": input_data.get("member_join_date"),
                    "treatment_date": input_data["treatment_date"],
                    "claim_amount": input_data.get("claim_amount"),
                    "hospital": input_data.get("hospital"),
                    "cashless_request": input_data.get("cashless_request", False),
                    "previous_claims_same_day": input_data.get("previous_claims_same_day", 0),
                    "pre_authorized": input_data.get("pre_authorized", False),
                }
            )
            extracted, documents = self._extractor.extract_from_fixture(metadata, input_data.get("documents", {}))
            decision = self._adjudicator.adjudicate(
                claim_id=case["case_id"],
                metadata=metadata,
                extracted=extracted,
                document_count=len(documents),
                prior_approved_total=0,
            )
            expected = case["expected_output"]
            mismatches: list[str] = []
            if decision.decision.value != expected["decision"]:
                mismatches.append(f"Expected decision {expected['decision']}, got {decision.decision.value}")
            expected_amount = expected.get("approved_amount")
            if expected_amount is not None and round(decision.approved_amount, 2) != round(float(expected_amount), 2):
                mismatches.append(f"Expected approved amount {expected_amount}, got {decision.approved_amount}")
            expected_reasons = expected.get("rejection_reasons")
            if expected_reasons and decision.rejection_reasons != expected_reasons:
                mismatches.append(
                    f"Expected rejection reasons {expected_reasons}, got {decision.rejection_reasons}"
                )
            results.append(
                FixtureRunResult(
                    case_id=case["case_id"],
                    case_name=case["case_name"],
                    passed=not mismatches,
                    expected_decision=expected["decision"],
                    actual_decision=decision.decision.value,
                    actual_payload=decision,
                    mismatches=mismatches,
                )
            )
        return FixtureRunResponse(results=results)

    async def _save_and_process_files(self, claim_id: str, files: list[UploadFile]) -> list[DocumentRecord]:
        documents: list[DocumentRecord] = []
        claim_dir = self._settings.uploads_dir / claim_id
        claim_dir.mkdir(parents=True, exist_ok=True)

        for upload in files:
            safe_name = Path(upload.filename or "document.bin").name
            file_path = claim_dir / safe_name
            file_path.write_bytes(await upload.read())
            processed = self._document_processor.process(file_path)
            documents.append(
                DocumentRecord(
                    filename=safe_name,
                    content_type=upload.content_type,
                    document_type=self._document_processor.detect_document_type(safe_name, processed.text),
                    file_path=str(file_path),
                    extracted_text=processed.text,
                    raw_payload=processed.metadata,
                )
            )
        return documents

    @staticmethod
    def _row_to_summary(row: dict) -> ClaimSummary:
        return ClaimSummary.model_validate(
            {
                "claim_id": row["claim_id"],
                "member_id": row["member_id"],
                "member_name": row["member_name"],
                "treatment_date": row["treatment_date"],
                "claim_amount": row["claim_amount"],
                "decision": row["decision"],
                "approved_amount": row["approved_amount"],
                "confidence_score": row["confidence_score"],
                "review_status": row["review_status"],
                "created_at": row["created_at"],
            }
        )
