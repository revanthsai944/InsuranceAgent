from app.schemas import ClaimMetadataInput, ExtractedClaimData, LineItem
from app.services.adjudication import Adjudicator


def _metadata(member_name: str, claim_amount: float) -> ClaimMetadataInput:
    return ClaimMetadataInput.model_validate(
        {
            "member_id": "MBR-EDGE",
            "member_name": member_name,
            "treatment_date": "2024-11-10",
            "claim_amount": claim_amount,
        }
    )


def _extracted(member_name: str, bill_patients: list[str], billed_items: list[LineItem]) -> ExtractedClaimData:
    return ExtractedClaimData.model_validate(
        {
            "patient_name": member_name,
            "doctor_name": "Dr. Edge",
            "doctor_reg": "KA/45678/2015",
            "diagnosis": "Viral fever",
            "bill_patients": bill_patients,
            "billed_items": [item.model_dump(mode="python") for item in billed_items],
            "document_dates": ["2024-11-10"],
            "legible": True,
            "complete": True,
            "llm_confidence": 0.9,
        }
    )


def test_family_bill_with_ambiguous_item_routes_to_manual_review():
    adjudicator = Adjudicator()
    decision = adjudicator.adjudicate(
        claim_id="EDGE001",
        metadata=_metadata("Asha Verma", 1800),
        extracted=_extracted(
            "Asha Verma",
            ["Asha Verma", "Rohan Verma"],
            [LineItem(label="Consultation Fee", category="consultation", amount=1800)],
        ),
        document_count=2,
        prior_approved_total=0,
    )

    assert decision.decision.value == "MANUAL_REVIEW"
    assert "Family bill requires patient-level review" in decision.flags


def test_partial_payment_only_reimburses_paid_amount():
    adjudicator = Adjudicator()
    decision = adjudicator.adjudicate(
        claim_id="EDGE002",
        metadata=_metadata("Arjun Malhotra", 3000),
        extracted=_extracted(
            "Arjun Malhotra",
            ["Arjun Malhotra"],
            [
                LineItem(label="Consultation Fee", category="consultation", amount=1000, paid_amount=1000),
                LineItem(label="Medicines", category="pharmacy", amount=2000, paid_amount=500, status="partial_paid"),
            ],
        ),
        document_count=2,
        prior_approved_total=0,
    )

    assert decision.decision.value == "PARTIAL"
    assert decision.approved_amount == 1350
    assert "Medicines - unpaid balance excluded" in decision.rejected_items


def test_cancelled_item_is_excluded_from_approval():
    adjudicator = Adjudicator()
    decision = adjudicator.adjudicate(
        claim_id="EDGE003",
        metadata=_metadata("Isha Rao", 5000),
        extracted=_extracted(
            "Isha Rao",
            ["Isha Rao"],
            [
                LineItem(label="Consultation Fee", category="consultation", amount=1000),
                LineItem(label="MRI Scan", category="diagnostic_tests", amount=4000, status="cancelled"),
            ],
        ),
        document_count=2,
        prior_approved_total=0,
    )

    assert decision.decision.value == "PARTIAL"
    assert decision.approved_amount == 900
    assert "MRI Scan - cancelled item excluded" in decision.rejected_items


def test_refund_reduces_payable_amount():
    adjudicator = Adjudicator()
    decision = adjudicator.adjudicate(
        claim_id="EDGE004",
        metadata=_metadata("Kiran Das", 2500),
        extracted=_extracted(
            "Kiran Das",
            ["Kiran Das"],
            [
                LineItem(
                    label="Medicines",
                    category="pharmacy",
                    amount=1500,
                    paid_amount=1500,
                    refund_amount=600,
                    status="refunded",
                ),
                LineItem(label="Follow-up Consultation", category="consultation", amount=1000, paid_amount=1000),
            ],
        ),
        document_count=2,
        prior_approved_total=0,
    )

    assert decision.decision.value == "PARTIAL"
    assert decision.approved_amount == 1710
    assert "Medicines - refund amount excluded" in decision.rejected_items


def test_mixed_package_deal_routes_to_manual_review():
    adjudicator = Adjudicator()
    decision = adjudicator.adjudicate(
        claim_id="EDGE005",
        metadata=_metadata("Sana Ahmed", 3000),
        extracted=_extracted(
            "Sana Ahmed",
            ["Sana Ahmed"],
            [
                LineItem(
                    label="Respiratory Wellness Package",
                    category="other",
                    amount=3000,
                    status="package",
                    package_id="PKG-100",
                    package_name="Respiratory Wellness Package",
                    package_components=["Consultation", "CBC", "Teeth whitening"],
                )
            ],
        ),
        document_count=2,
        prior_approved_total=0,
    )

    assert decision.decision.value == "MANUAL_REVIEW"
    assert "Package deal requires manual review" in decision.flags
