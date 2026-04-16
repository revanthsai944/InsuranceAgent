from __future__ import annotations

from dataclasses import replace

import pytest

from app.schemas import ClaimMetadataInput, DocumentRecord
from app.services.extraction import ClaimExtractor, StructuredExtractionError


def _build_metadata() -> ClaimMetadataInput:
    return ClaimMetadataInput.model_validate(
        {
            "member_id": "MBR-1001",
            "member_name": "Asha Verma",
            "treatment_date": "2024-11-01",
        }
    )


def test_extract_raises_when_llm_response_is_not_structured_json(monkeypatch):
    extractor = ClaimExtractor()
    extractor._settings = replace(
        extractor._settings,
        llm_base_url="https://llm.example.test/v1",
        llm_model="demo-model",
    )

    documents = [
        DocumentRecord(
            filename="prescription.txt",
            content_type="text/plain",
            document_type="prescription",
            extracted_text="Diagnosis: Viral fever",
        )
    ]

    def fake_extract_with_llm(*_args, **_kwargs):
        return extractor._extract_json_object("I could not parse the document into JSON.")

    monkeypatch.setattr(extractor, "_extract_with_llm", fake_extract_with_llm)

    with pytest.raises(StructuredExtractionError, match="Expected valid JSON"):
        extractor.extract(_build_metadata(), documents)


def test_extract_from_fixture_supports_extended_bill_line_items():
    extractor = ClaimExtractor()
    metadata = _build_metadata().model_copy(update={"claim_amount": 3000})

    extracted, documents = extractor.extract_from_fixture(
        metadata,
        {
            "prescription": {
                "patient_name": "Asha Verma",
                "doctor_name": "Dr. Sharma",
                "doctor_reg": "KA/45678/2015",
                "diagnosis": "Viral fever",
            },
            "bill": {
                "patients": ["Asha Verma", "Rohan Verma"],
                "line_items": [
                    {
                        "label": "Consultation Fee",
                        "category": "consultation",
                        "amount": 1000,
                        "patient_name": "Asha Verma",
                    },
                    {
                        "label": "Medicines",
                        "category": "pharmacy",
                        "amount": 2000,
                        "patient_name": "Rohan Verma",
                        "refund_amount": 500,
                        "status": "refunded",
                    },
                ],
            },
        },
    )

    assert len(documents) == 2
    assert extracted.patient_name == "Asha Verma"
    assert extracted.bill_patients == ["Asha Verma", "Rohan Verma"]
    assert extracted.billed_items[1].status == "refunded"
    assert extracted.billed_items[1].refund_amount == 500
