from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from ..policy import load_policy_terms
from ..schemas import (
    AdjudicationDecision,
    ClaimMetadataInput,
    Decision,
    ExtractedClaimData,
    LineItem,
    ReviewStatus,
    RuleTrace,
)


class Adjudicator:
    def __init__(self) -> None:
        self.policy = load_policy_terms()
        self.coverage = self.policy["coverage_details"]
        self.requirements = self.policy["claim_requirements"]

    def adjudicate(
        self,
        *,
        claim_id: str,
        metadata: ClaimMetadataInput,
        extracted: ExtractedClaimData,
        document_count: int,
        prior_approved_total: float,
    ) -> AdjudicationDecision:
        trace: list[RuleTrace] = []
        rejection_reasons: list[str] = []
        rejected_items: list[str] = []
        flags: list[str] = []
        deductions: dict[str, float] = {}
        notes: list[str] = []

        claim_amount = float(metadata.claim_amount or sum(item.amount for item in extracted.billed_items) or 0)
        approved_amount = claim_amount
        partial = False

        def add_trace(stage: str, status: str, message: str, details: dict[str, Any] | None = None) -> None:
            trace.append(RuleTrace(stage=stage, status=status, message=message, details=details or {}))

        effective_date = date.fromisoformat(self.policy["effective_date"])
        if metadata.treatment_date < effective_date:
            rejection_reasons.append("POLICY_INACTIVE")
            notes.append("Treatment predates the policy effective date.")
            add_trace("eligibility", "failed", "Policy inactive on treatment date")
        else:
            add_trace("eligibility", "passed", "Policy active on treatment date")

        waiting_period_days, waiting_reason = self._waiting_period_days(extracted)
        if metadata.member_join_date and waiting_period_days:
            elapsed_days = (metadata.treatment_date - metadata.member_join_date).days
            if elapsed_days < waiting_period_days:
                rejection_reasons.append("WAITING_PERIOD")
                eligible_date = metadata.member_join_date + timedelta(days=waiting_period_days)
                notes.append(f"{waiting_reason} waiting period active. Eligible from {eligible_date.isoformat()}.")
                add_trace(
                    "eligibility",
                    "failed",
                    "Waiting period not satisfied",
                    {"required_days": waiting_period_days, "elapsed_days": elapsed_days},
                )

        if claim_amount < float(self.requirements["minimum_claim_amount"]):
            rejection_reasons.append("BELOW_MIN_AMOUNT")
            notes.append("Claim amount is below the minimum reimbursable threshold.")
            add_trace("limits", "failed", "Claim amount below minimum threshold")

        if metadata.submission_date:
            deadline = metadata.treatment_date + timedelta(days=int(self.requirements["submission_timeline_days"]))
            if metadata.submission_date > deadline:
                rejection_reasons.append("LATE_SUBMISSION")
                notes.append("Claim was submitted after the allowable filing window.")
                add_trace("eligibility", "failed", "Late claim submission", {"deadline": deadline.isoformat()})

        if not document_count:
            rejection_reasons.append("MISSING_DOCUMENTS")
            notes.append("At least one supporting document is required.")
            add_trace("documents", "failed", "No supporting documents provided")

        if document_count and not extracted.legible:
            rejection_reasons.append("ILLEGIBLE_DOCUMENTS")
            notes.append("Uploaded documents could not be read reliably.")
            add_trace("documents", "failed", "Documents are illegible")

        has_prescription = bool(extracted.doctor_name or extracted.doctor_reg or extracted.diagnosis)
        if document_count and not has_prescription:
            rejection_reasons.append("MISSING_DOCUMENTS")
            notes.append("Prescription from a registered doctor is required.")
            add_trace("documents", "failed", "Prescription document missing")

        if document_count and has_prescription and not extracted.doctor_reg:
            rejection_reasons.append("DOCTOR_REG_INVALID")
            notes.append("Doctor registration number was not detected.")
            add_trace("documents", "failed", "Doctor registration number missing")

        if extracted.document_dates:
            normalized_dates = {self._normalize_date_string(value) for value in extracted.document_dates}
            normalized_dates.discard(None)
            if len(normalized_dates) > 1 or (
                normalized_dates and metadata.treatment_date.isoformat() not in normalized_dates
            ):
                rejection_reasons.append("DATE_MISMATCH")
                notes.append("Document dates do not align with the treatment date.")
                add_trace("documents", "failed", "Document dates do not match treatment date")

        if extracted.patient_name and not self._names_match(metadata.member_name, extracted.patient_name):
            rejection_reasons.append("PATIENT_MISMATCH")
            notes.append("Patient name in the documents does not match the claim member.")
            add_trace("documents", "failed", "Patient details mismatch")

        covered_amount = 0.0
        category_totals: dict[str, float] = {}
        family_review_needed = False
        package_review_needed = False
        for item in extracted.billed_items or [LineItem(label="Claim amount", category="other", amount=claim_amount)]:
            patient_match = self._line_item_patient_match(item, metadata, extracted)
            if patient_match is False:
                partial = True
                rejected_items.append(
                    f"{item.label} - billed for another patient"
                    + (f" ({item.patient_name})" if item.patient_name else "")
                )
                continue
            if patient_match is None:
                family_review_needed = True
                flags.append("Family bill requires patient-level review")
                add_trace(
                    "documents",
                    "warning",
                    "Multiple patients found in bill with ambiguous item ownership",
                    {"item_label": item.label},
                )
                continue

            if self._package_requires_manual_review(item):
                package_review_needed = True
                flags.append("Package deal requires manual review")
                add_trace(
                    "coverage",
                    "warning",
                    "Package line contains mixed or unclear coverage components",
                    {"item_label": item.label},
                )
                continue

            payable_amount, payable_reason = self._line_item_payable_amount(item)
            if payable_reason:
                partial = True
                rejected_items.append(f"{item.label} - {payable_reason}")
                add_trace(
                    "coverage",
                    "info",
                    "Adjusted payable amount for bill line",
                    {"item_label": item.label, "reason": payable_reason, "payable_amount": payable_amount},
                )
                if payable_amount <= 0:
                    continue

            outcome = self._evaluate_line_item(item, extracted)
            if outcome["covered"]:
                covered_amount += payable_amount
                category_totals[item.category] = category_totals.get(item.category, 0.0) + payable_amount
            else:
                partial = True
                rejected_items.append(outcome["message"])

        if family_review_needed:
            notes.append("Family bill contains items that could not be attributed confidently to the claimant.")
        if package_review_needed:
            notes.append("Package deal needs manual review because covered and excluded components could not be split safely.")

        service_rejection = self._service_level_rejection(extracted)
        if service_rejection:
            rejection_reasons.append(service_rejection)
            notes.append("Treatment or condition is excluded under the policy.")
            add_trace("coverage", "failed", "Excluded treatment or condition detected", {"reason": service_rejection})

        if any(test in " ".join(extracted.tests_prescribed).lower() for test in ["mri", "ct scan"]) and not metadata.pre_authorized:
            rejection_reasons.append("PRE_AUTH_MISSING")
            notes.append("MRI/CT claims require pre-authorization.")
            add_trace("coverage", "failed", "Pre-authorization missing for advanced diagnostic test")

        if (
            claim_amount > float(self.coverage["per_claim_limit"])
            and not rejected_items
            and "PRE_AUTH_MISSING" not in rejection_reasons
            and "SERVICE_NOT_COVERED" not in rejection_reasons
        ):
            rejection_reasons.append("PER_CLAIM_EXCEEDED")
            notes.append(f"Claim amount exceeds per-claim limit of INR {self.coverage['per_claim_limit']}.")
            add_trace("limits", "failed", "Per-claim limit exceeded", {"claim_amount": claim_amount})

        for category, total in category_totals.items():
            sublimit = self._get_sublimit(category)
            if sublimit and total > sublimit:
                partial = True
                covered_amount -= total - sublimit
                rejected_items.append(f"{category.replace('_', ' ').title()} capped at INR {int(sublimit)}")

        remaining_annual_limit = max(float(self.coverage["annual_limit"]) - prior_approved_total, 0)
        if remaining_annual_limit <= 0:
            rejection_reasons.append("ANNUAL_LIMIT_EXCEEDED")
            notes.append("Annual OPD limit has already been exhausted.")
        elif covered_amount > remaining_annual_limit:
            partial = True
            covered_amount = remaining_annual_limit
            rejected_items.append(f"Annual limit balance available only up to INR {int(remaining_annual_limit)}")

        if not extracted.diagnosis and not extracted.treatment and document_count and "MISSING_DOCUMENTS" not in rejection_reasons:
            rejection_reasons.append("NOT_MEDICALLY_NECESSARY")
            notes.append("Diagnosis could not be established from the submitted documents.")
            add_trace("medical_necessity", "failed", "Diagnosis not established")

        if metadata.previous_claims_same_day >= 3:
            flags.extend(["Multiple claims same day", "Unusual pattern detected"])
        if claim_amount > 25000:
            flags.append("High-value claim")
        if extracted.llm_confidence < 0.7:
            flags.append("Low extraction confidence")
        flags.extend(extracted.fraud_indicators)

        approved_amount = min(covered_amount or claim_amount, claim_amount)
        approved_amount = max(approved_amount, 0)

        if metadata.cashless_request and metadata.hospital in self.policy["network_hospitals"]:
            discount = round(approved_amount * (self.coverage["consultation_fees"]["network_discount"] / 100), 2)
            if discount:
                deductions["network_discount"] = discount
                approved_amount = round(max(approved_amount - discount, 0), 2)
        elif (
            approved_amount > 0
            and any(item.category == "consultation" for item in extracted.billed_items)
            and not any(item.category == "alternative_medicine" for item in extracted.billed_items)
        ):
            copay = round(approved_amount * (self.coverage["consultation_fees"]["copay_percentage"] / 100), 2)
            if copay:
                deductions["copay"] = copay
                approved_amount = round(max(approved_amount - copay, 0), 2)

        unique_rejections = self._unique(rejection_reasons)
        unique_flags = self._unique(flags)
        unique_rejected_items = self._unique(rejected_items)
        hard_rejection = bool(unique_rejections)
        manual_review = bool(unique_flags) and not hard_rejection

        if hard_rejection:
            decision = Decision.REJECTED
            review_status = ReviewStatus.RESOLVED
            approved_amount = 0.0
        elif manual_review:
            decision = Decision.MANUAL_REVIEW
            review_status = ReviewStatus.PENDING_REVIEW
            approved_amount = 0.0
            notes.append("Claim routed to manual review due to risk or confidence triggers.")
        elif unique_rejected_items or partial:
            decision = Decision.PARTIAL
            review_status = ReviewStatus.RESOLVED
            notes.append("Only the covered portion of the claim is approved.")
        else:
            decision = Decision.APPROVED
            review_status = ReviewStatus.RESOLVED
            notes.append("Claim satisfies eligibility, coverage, and limit checks.")

        return AdjudicationDecision(
            claim_id=claim_id,
            decision=decision,
            approved_amount=round(approved_amount, 2),
            deductions=deductions,
            rejection_reasons=unique_rejections,
            rejected_items=unique_rejected_items,
            flags=unique_flags,
            confidence_score=self._confidence_score(extracted.llm_confidence, decision, hard_rejection, manual_review),
            notes=" ".join(self._unique(notes)) or "Claim processed.",
            next_steps=self._next_steps(decision),
            review_status=review_status,
            trace=trace,
        )

    def _waiting_period_days(self, extracted: ExtractedClaimData) -> tuple[int, str]:
        diagnosis = (extracted.diagnosis or "").lower()
        waiting = int(self.policy["waiting_periods"]["initial_waiting"])
        reason = "Initial"
        for condition, days in self.policy["waiting_periods"]["specific_ailments"].items():
            if condition.replace("_", " ") in diagnosis or condition in diagnosis:
                waiting = max(waiting, int(days))
                reason = condition.replace("_", " ").title()
        return waiting, reason

    def _line_item_patient_match(
        self,
        item: LineItem,
        metadata: ClaimMetadataInput,
        extracted: ExtractedClaimData,
    ) -> bool | None:
        if item.patient_name:
            if self._names_match(metadata.member_name, item.patient_name):
                return True
            if extracted.patient_name and self._names_match(extracted.patient_name, item.patient_name):
                return True
            return False
        if len(extracted.bill_patients) > 1:
            return None
        return True

    @staticmethod
    def _line_item_amount_basis(item: LineItem) -> float:
        if item.net_amount is not None:
            return max(float(item.net_amount), 0.0)
        if item.gross_amount is not None:
            return max(float(item.gross_amount), 0.0)
        return max(float(item.amount), 0.0)

    def _line_item_payable_amount(self, item: LineItem) -> tuple[float, str | None]:
        base_amount = self._line_item_amount_basis(item)
        status = (item.status or "").lower()

        if status == "cancelled":
            return 0.0, "cancelled item excluded"

        refund_amount = max(float(item.refund_amount or 0), 0.0)
        if status == "refunded" and item.amount < 0 and not refund_amount:
            refund_amount = abs(float(item.amount))
        if status == "refunded" and not refund_amount:
            refund_amount = base_amount

        payable_amount = max(base_amount - refund_amount, 0.0)
        reason: str | None = None

        if item.paid_amount is not None:
            paid_amount = max(float(item.paid_amount), 0.0)
            if paid_amount < payable_amount:
                payable_amount = paid_amount
                reason = "unpaid balance excluded"

        if refund_amount:
            if payable_amount <= 0:
                return 0.0, "refunded item excluded"
            reason = "refund amount excluded"

        return payable_amount, reason

    @staticmethod
    def _item_text(item: LineItem) -> str:
        return " ".join(
            value
            for value in [
                item.label,
                item.package_name or "",
                " ".join(item.package_components),
                item.notes or "",
            ]
            if value
        ).lower()

    def _package_requires_manual_review(self, item: LineItem) -> bool:
        is_package = bool(
            (item.status or "").lower() == "package"
            or item.package_id
            or item.package_name
            or item.package_components
            or "package" in item.label.lower()
        )
        if not is_package:
            return False

        package_text = self._item_text(item)
        if not item.package_components:
            return True

        covered_markers = ["consultation", "cbc", "x-ray", "ultrasound", "medicine", "pharmacy", "therapy"]
        excluded_markers = ["whitening", "cosmetic", "diet plan", "weight loss", "bariatric", "lasik"]
        has_covered = any(marker in package_text for marker in covered_markers)
        has_excluded = any(marker in package_text for marker in excluded_markers)
        return has_covered and has_excluded

    def _evaluate_line_item(self, item: LineItem, extracted: ExtractedClaimData) -> dict[str, Any]:
        label = self._item_text(item)
        diagnosis = (extracted.diagnosis or "").lower()
        treatment = (extracted.treatment or "").lower()
        if any(keyword in label or keyword in diagnosis or keyword in treatment for keyword in ["weight loss", "diet plan", "bariatric"]):
            return {"covered": False, "message": f"{item.label} - weight loss treatment excluded"}
        if "whitening" in label:
            return {"covered": False, "message": f"{item.label} - cosmetic procedure"}
        if "lasik" in label:
            return {"covered": False, "message": f"{item.label} - LASIK not covered"}
        if item.category == "alternative_medicine":
            allowed = [value.lower() for value in self.coverage["alternative_medicine"]["covered_treatments"]]
            if any(keyword in treatment or keyword in diagnosis or keyword in label for keyword in allowed + ["panchakarma"]):
                return {"covered": True, "message": ""}
            return {"covered": False, "message": f"{item.label} - alternative treatment not covered"}
        return {"covered": True, "message": ""}

    def _service_level_rejection(self, extracted: ExtractedClaimData) -> str | None:
        haystack = " ".join([extracted.diagnosis or "", extracted.treatment or "", " ".join(extracted.procedures)]).lower()
        if any(keyword in haystack for keyword in ["weight loss", "bariatric", "diet plan", "obesity"]):
            return "SERVICE_NOT_COVERED"
        if any(keyword in haystack for keyword in ["cosmetic", "aesthetic"]):
            return "COSMETIC_PROCEDURE"
        if "experimental" in haystack:
            return "EXPERIMENTAL_TREATMENT"
        return None

    def _get_sublimit(self, category: str) -> float | None:
        category_details = self.coverage.get(category)
        if isinstance(category_details, dict) and "sub_limit" in category_details:
            return float(category_details["sub_limit"])
        return None

    @staticmethod
    def _normalize_date_string(value: str) -> str | None:
        if not value:
            return None
        if "-" in value and len(value) == 10:
            return value
        if "/" in value:
            day, month, year = value.split("/")
            return f"{year}-{month}-{day}"
        return None

    @staticmethod
    def _names_match(expected: str, actual: str) -> bool:
        normalized_expected = "".join(ch.lower() for ch in expected if ch.isalnum())
        normalized_actual = "".join(ch.lower() for ch in actual if ch.isalnum())
        return normalized_expected in normalized_actual or normalized_actual in normalized_expected

    @staticmethod
    def _confidence_score(extracted_confidence: float, decision: Decision, hard_rejection: bool, manual_review: bool) -> float:
        if hard_rejection:
            return round(min(max(extracted_confidence + 0.18, 0.85), 1.0), 2)
        if manual_review:
            return round(min(extracted_confidence, 0.69), 2)
        if decision == Decision.PARTIAL:
            return round(min(extracted_confidence + 0.08, 0.95), 2)
        return round(min(extracted_confidence + 0.15, 0.99), 2)

    @staticmethod
    def _next_steps(decision: Decision) -> str:
        if decision == Decision.MANUAL_REVIEW:
            return "Claims operations should review the flagged submission."
        if decision == Decision.REJECTED:
            return "Resubmit with corrected documents or appeal the decision if applicable."
        if decision == Decision.PARTIAL:
            return "Approved amount will be reimbursed for covered items only."
        return "Approved amount can proceed to reimbursement."

    @staticmethod
    def _unique(values: list[str]) -> list[str]:
        ordered: list[str] = []
        for value in values:
            if value and value not in ordered:
                ordered.append(value)
        return ordered
