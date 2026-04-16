from __future__ import annotations

import base64
import json
import re
from pathlib import Path
from typing import Any

import httpx
from pydantic import ValidationError

from ..config import get_settings
from ..schemas import ClaimMetadataInput, DocumentRecord, ExtractedClaimData, LineItem


DOCTOR_REG_PATTERN = re.compile(r"\b([A-Z]{2,6}(?:/[A-Z]{2})?/\d{3,6}/\d{4})\b")
DATE_PATTERN = re.compile(r"\b(\d{4}-\d{2}-\d{2}|\d{2}/\d{2}/\d{4})\b")
AMOUNT_PATTERN = re.compile(r"(?:₹|rs\.?|inr)?\s*([0-9][0-9,]*(?:\.\d{1,2})?)", re.IGNORECASE)


class StructuredExtractionError(Exception):
    """Raised when the LLM response cannot be normalized into claim data."""


class ClaimExtractor:
    _IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif", ".tif", ".tiff"}

    def __init__(self) -> None:
        self._settings = get_settings()

    def extract(
        self,
        metadata: ClaimMetadataInput,
        documents: list[DocumentRecord],
    ) -> ExtractedClaimData:
        if self._settings.has_llm_config and documents:
            try:
                payload = self._extract_with_llm(metadata, documents)
                return self._normalize(payload)
            except StructuredExtractionError:
                raise
            except Exception:
                pass
        return self._extract_heuristically(metadata, documents)

    def extract_from_fixture(
        self,
        metadata: ClaimMetadataInput,
        documents_payload: dict[str, Any],
    ) -> tuple[ExtractedClaimData, list[DocumentRecord]]:
        pseudo_documents: list[DocumentRecord] = []
        bill_items: list[LineItem] = []
        prescription = documents_payload.get("prescription", {})
        bill = documents_payload.get("bill", {})
        bill_patients = self._clean_string_list(bill.get("patients", [])) if isinstance(bill, dict) else []

        if prescription:
            pseudo_documents.append(
                DocumentRecord(
                    filename="prescription.json",
                    content_type="application/json",
                    document_type="prescription",
                    extracted_text=json.dumps(prescription, ensure_ascii=False, indent=2),
                    raw_payload=prescription,
                )
            )
        if bill:
            pseudo_documents.append(
                DocumentRecord(
                    filename="bill.json",
                    content_type="application/json",
                    document_type="bill",
                    extracted_text=json.dumps(bill, ensure_ascii=False, indent=2),
                    raw_payload=bill,
                )
            )

        if isinstance(bill, dict) and isinstance(bill.get("line_items"), list):
            for item in bill.get("line_items", []):
                if not isinstance(item, dict):
                    continue
                normalized_item = self._normalize_line_item_payload(item)
                bill_items.append(normalized_item)
                if normalized_item.patient_name:
                    bill_patients.append(normalized_item.patient_name)
        elif isinstance(bill, dict):
            for key, value in bill.items():
                if key in {"test_names", "patients", "line_items"} or not isinstance(value, (int, float)):
                    continue
                bill_items.append(
                    LineItem(
                        label=key.replace("_", " ").title(),
                        category=self._categorize_label(key),
                        amount=float(value),
                    )
                )

        bill_patients = self._unique_preserving_order(bill_patients)
        primary_patient = prescription.get("patient_name") or metadata.member_name
        for candidate in bill_patients:
            if self._names_match(metadata.member_name, candidate):
                primary_patient = candidate
                break

        extracted = ExtractedClaimData(
            patient_name=primary_patient,
            doctor_name=prescription.get("doctor_name"),
            doctor_reg=prescription.get("doctor_reg"),
            diagnosis=prescription.get("diagnosis"),
            treatment=prescription.get("treatment"),
            hospital_name=metadata.hospital,
            bill_patients=bill_patients,
            medicines_prescribed=list(prescription.get("medicines_prescribed", [])),
            tests_prescribed=list(prescription.get("tests_prescribed", [])) + list(bill.get("test_names", [])),
            procedures=list(prescription.get("procedures", [])),
            billed_items=bill_items,
            document_dates=[metadata.treatment_date.isoformat()],
            legible=True,
            complete=bool(prescription or bill),
            missing_fields=[] if prescription else ["Prescription"],
            llm_confidence=0.9 if prescription and bill else 0.7,
            raw_extraction={"fixture_documents": documents_payload},
        )
        return extracted, pseudo_documents

    def _extract_with_llm(
        self,
        metadata: ClaimMetadataInput,
        documents: list[DocumentRecord],
    ) -> dict[str, Any]:
        base_url = self._settings.llm_base_url.rstrip("/")
        if base_url.endswith("/chat/completions"):
            endpoint = base_url
        elif base_url.endswith("/v1"):
            endpoint = f"{base_url}/chat/completions"
        else:
            endpoint = f"{base_url}/v1/chat/completions"

        messages = [
            {
                "role": "system",
                "content": (
                    "You extract structured insurance claim facts from OPD documents. "
                    "Return only valid JSON with keys: patient_name, patient_age, doctor_name, "
                    "doctor_reg, diagnosis, treatment, hospital_name, bill_patients, "
                    "medicines_prescribed, tests_prescribed, procedures, billed_items, "
                    "document_dates, legible, complete, missing_fields, fraud_indicators, "
                    "llm_confidence, raw_extraction. Each billed_items element must contain "
                    "label, category, amount, and may additionally include patient_name, "
                    "patient_relation, status, gross_amount, paid_amount, net_amount, "
                    "refund_amount, package_id, package_name, package_components, service_date, "
                    "covered, notes."
                ),
            },
            {
                "role": "user",
                "content": self._build_user_content(metadata, documents),
            },
        ]

        headers = {"Content-Type": "application/json"}
        if self._settings.llm_api_key:
            headers["Authorization"] = f"Bearer {self._settings.llm_api_key}"

        with httpx.Client(timeout=self._settings.llm_timeout_seconds) as client:
            response = client.post(
                endpoint,
                headers=headers,
                json={
                    "model": self._settings.llm_model,
                    "temperature": 0.1,
                    "messages": messages,
                },
            )
            response.raise_for_status()
            payload = response.json()
            try:
                content = payload["choices"][0]["message"]["content"]
            except (KeyError, IndexError, TypeError) as exc:
                raise StructuredExtractionError(
                    "LLM response did not include a structured extraction payload."
                ) from exc
            return self._extract_json_object(content)

    def _extract_heuristically(
        self,
        metadata: ClaimMetadataInput,
        documents: list[DocumentRecord],
    ) -> ExtractedClaimData:
        combined_text = "\n\n".join(document.extracted_text for document in documents if document.extracted_text)
        lower_text = combined_text.lower()

        patient_matches = [
            match.strip().splitlines()[0][:120]
            for match in re.findall(r"patient(?: name)?\s*:\s*(.+)", combined_text, flags=re.IGNORECASE)
        ]
        bill_patients = self._unique_preserving_order(self._clean_string_list(patient_matches))
        patient_name = metadata.member_name
        for candidate in bill_patients:
            if self._names_match(metadata.member_name, candidate):
                patient_name = candidate
                break
        else:
            if bill_patients:
                patient_name = bill_patients[0]

        doctor_name = None
        doctor_match = re.search(r"\b(Dr\.?\s+[A-Z][A-Za-z.\s]+|Vaidya\s+[A-Z][A-Za-z.\s]+)\b", combined_text)
        if doctor_match:
            doctor_name = " ".join(doctor_match.group(1).split())

        diagnosis = None
        diagnosis_match = re.search(r"diagnosis\s*:\s*(.+)", combined_text, flags=re.IGNORECASE)
        if diagnosis_match:
            diagnosis = diagnosis_match.group(1).strip().splitlines()[0][:240]

        treatment = None
        treatment_match = re.search(r"treatment\s*:\s*(.+)", combined_text, flags=re.IGNORECASE)
        if treatment_match:
            treatment = treatment_match.group(1).strip().splitlines()[0][:240]

        tests = self._extract_list_items(lower_text, ["cbc", "dengue", "blood", "urine", "x-ray", "ecg", "ultrasound", "mri", "ct scan"])
        medicines = self._extract_list_items(lower_text, ["paracetamol", "amoxicillin", "azithromycin", "omeprazole", "cetirizine", "metformin", "amlodipine"])
        procedures = self._extract_list_items(lower_text, ["root canal", "whitening", "extraction", "filling", "cleaning", "panchakarma", "lasik"])
        bill_items = self._extract_bill_items(combined_text, metadata.claim_amount)

        doctor_reg_match = DOCTOR_REG_PATTERN.search(combined_text)
        document_dates = DATE_PATTERN.findall(combined_text)

        missing_fields: list[str] = []
        if not documents:
            missing_fields.append("Documents")
        if not doctor_reg_match:
            missing_fields.append("Doctor registration number")
        if not diagnosis:
            missing_fields.append("Diagnosis")
        if not bill_items:
            missing_fields.append("Bill items")

        legible = bool(combined_text.strip()) and combined_text.count("\ufffd") < 4
        complete = not missing_fields or missing_fields == ["Doctor registration number"]
        confidence = 0.58
        if diagnosis:
            confidence += 0.1
        if doctor_reg_match:
            confidence += 0.1
        if bill_items:
            confidence += 0.1
        if documents:
            confidence += 0.07
        confidence = round(min(confidence, 0.9), 2)

        return ExtractedClaimData(
            patient_name=patient_name,
            doctor_name=doctor_name,
            doctor_reg=doctor_reg_match.group(1) if doctor_reg_match else None,
            diagnosis=diagnosis,
            treatment=treatment,
            hospital_name=metadata.hospital,
            bill_patients=bill_patients,
            medicines_prescribed=[item.title() for item in medicines],
            tests_prescribed=[item.upper() if len(item) <= 4 else item.title() for item in tests],
            procedures=[item.title() for item in procedures],
            billed_items=bill_items,
            document_dates=document_dates,
            legible=legible,
            complete=complete,
            missing_fields=missing_fields,
            llm_confidence=confidence,
            raw_extraction={"combined_text_preview": combined_text[:4000]},
        )

    def _build_user_content(
        self,
        metadata: ClaimMetadataInput,
        documents: list[DocumentRecord],
    ) -> str | list[dict[str, Any]]:
        document_payload = [
            {
                "filename": document.filename,
                "content_type": document.content_type,
                "document_type": document.document_type,
                "text": document.extracted_text[:12000],
            }
            for document in documents
        ]

        if not any(self._is_image_document(document) for document in documents):
            return json.dumps(
                {
                    "metadata": metadata.model_dump(mode="json"),
                    "documents": document_payload,
                },
                ensure_ascii=False,
            )

        content: list[dict[str, Any]] = [
            {
                "type": "text",
                "text": (
                    "Extract structured claim facts from these OPD documents.\n"
                    f"Metadata:\n{json.dumps(metadata.model_dump(mode='json'), ensure_ascii=False, indent=2)}"
                ),
            }
        ]

        for document in documents:
            content.append(
                {
                    "type": "text",
                    "text": (
                        f"Document: {document.filename}\n"
                        f"Document type hint: {document.document_type}\n"
                        f"Content type: {document.content_type or 'unknown'}"
                    ),
                }
            )

            if document.extracted_text:
                content.append(
                    {
                        "type": "text",
                        "text": f"Extracted text:\n{document.extracted_text[:12000]}",
                    }
                )

            image_part = self._build_image_content_block(document)
            if image_part:
                content.append(
                    {
                        "type": "text",
                        "text": "No OCR text was extracted from this image. Read the image directly.",
                    }
                )
                content.append(image_part)

        return content

    def _build_image_content_block(self, document: DocumentRecord) -> dict[str, Any] | None:
        if not self._is_image_document(document) or not document.file_path:
            return None

        file_path = Path(document.file_path)
        if not file_path.exists():
            return None

        mime_type = document.content_type or self._guess_image_mime_type(file_path)
        encoded = base64.b64encode(file_path.read_bytes()).decode("ascii")
        return {
            "type": "image_url",
            "image_url": {"url": f"data:{mime_type};base64,{encoded}"},
        }

    def _is_image_document(self, document: DocumentRecord) -> bool:
        content_type = (document.content_type or "").lower()
        suffix = Path(document.filename).suffix.lower()
        return content_type.startswith("image/") or suffix in self._IMAGE_SUFFIXES

    @staticmethod
    def _guess_image_mime_type(file_path: Path) -> str:
        suffix = file_path.suffix.lower()
        if suffix in {".jpg", ".jpeg"}:
            return "image/jpeg"
        if suffix == ".webp":
            return "image/webp"
        if suffix == ".gif":
            return "image/gif"
        if suffix in {".tif", ".tiff"}:
            return "image/tiff"
        if suffix == ".bmp":
            return "image/bmp"
        return "image/png"

    @staticmethod
    def _extract_json_object(content: str) -> dict[str, Any]:
        if isinstance(content, dict):
            return content
        if isinstance(content, list):
            content = "\n".join(
                block.get("text", "") if isinstance(block, dict) else str(block)
                for block in content
            )

        text = content.strip()
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            start = text.find("{")
            end = text.rfind("}")
            if start == -1 or end == -1:
                preview = text.replace("\n", " ")[:240] or "<empty response>"
                raise StructuredExtractionError(
                    f"LLM could not produce structured claim data. Expected valid JSON but received: {preview}"
                ) from None
            try:
                return json.loads(text[start : end + 1])
            except json.JSONDecodeError as exc:
                preview = text.replace("\n", " ")[:240] or "<empty response>"
                raise StructuredExtractionError(
                    f"LLM could not produce structured claim data. Expected valid JSON but received: {preview}"
                ) from exc

    @staticmethod
    def _normalize(payload: dict[str, Any]) -> ExtractedClaimData:
        try:
            normalized = dict(payload)
            normalized["billed_items"] = [
                {
                    "label": item.get("label", "Other"),
                    "category": item.get("category", "other"),
                    "amount": float(item.get("amount", 0) or 0),
                    "patient_name": item.get("patient_name"),
                    "patient_relation": item.get("patient_relation"),
                    "status": item.get("status"),
                    "gross_amount": ClaimExtractor._to_float(item.get("gross_amount")),
                    "paid_amount": ClaimExtractor._to_float(item.get("paid_amount")),
                    "net_amount": ClaimExtractor._to_float(item.get("net_amount")),
                    "refund_amount": ClaimExtractor._to_float(item.get("refund_amount")),
                    "package_id": item.get("package_id"),
                    "package_name": item.get("package_name"),
                    "package_components": ClaimExtractor._clean_string_list(item.get("package_components", [])),
                    "service_date": item.get("service_date"),
                    "covered": item.get("covered"),
                    "notes": item.get("notes"),
                }
                for item in payload.get("billed_items", [])
            ]
            normalized["bill_patients"] = ClaimExtractor._clean_string_list(payload.get("bill_patients", []))
            normalized["llm_confidence"] = float(payload.get("llm_confidence", 0.75) or 0.75)
            normalized["legible"] = bool(payload.get("legible", True))
            normalized["complete"] = bool(payload.get("complete", True))
            normalized["raw_extraction"] = payload
            return ExtractedClaimData.model_validate(normalized)
        except (AttributeError, TypeError, ValueError, ValidationError) as exc:
            raise StructuredExtractionError(
                f"LLM returned structured claim data in an unexpected shape: {exc}"
            ) from exc

    @staticmethod
    def _extract_bill_items(combined_text: str, claim_amount: float | None) -> list[LineItem]:
        items: list[LineItem] = []
        keyword_map = {
            "consultation": "consultation",
            "consultation fee": "consultation",
            "medicine": "pharmacy",
            "medicines": "pharmacy",
            "pharmacy": "pharmacy",
            "cbc": "diagnostic_tests",
            "dengue": "diagnostic_tests",
            "mri": "diagnostic_tests",
            "x-ray": "diagnostic_tests",
            "ultrasound": "diagnostic_tests",
            "root canal": "dental",
            "teeth whitening": "dental",
            "glasses": "vision",
            "ayurveda": "alternative_medicine",
            "therapy": "alternative_medicine",
        }

        for line in combined_text.splitlines():
            lowered = line.lower()
            if not any(keyword in lowered for keyword in keyword_map):
                continue
            amount_match = AMOUNT_PATTERN.search(line)
            if not amount_match:
                continue
            amount = float(amount_match.group(1).replace(",", ""))
            label = line.strip()[:120]
            category = "other"
            status = None
            for keyword, mapped in keyword_map.items():
                if keyword in lowered:
                    category = mapped
                    break
            if any(keyword in lowered for keyword in ["cancelled", "canceled", "void"]):
                status = "cancelled"
            elif "refund" in lowered:
                status = "refunded"
            elif "package" in lowered:
                status = "package"
            elif "partial paid" in lowered or ("paid" in lowered and "due" in lowered):
                status = "partial_paid"
            items.append(LineItem(label=label, category=category, amount=amount, status=status))

        if not items and claim_amount:
            items.append(LineItem(label="Claim amount", category="other", amount=float(claim_amount)))

        return items

    @staticmethod
    def _extract_list_items(text: str, candidates: list[str]) -> list[str]:
        return [candidate for candidate in candidates if candidate in text]

    @staticmethod
    def _categorize_label(label: str) -> str:
        lowered = label.lower()
        if "consult" in lowered:
            return "consultation"
        if "mri" in lowered or "test" in lowered or "scan" in lowered:
            return "diagnostic_tests"
        if "root" in lowered or "tooth" in lowered or "dental" in lowered:
            return "dental"
        if "glass" in lowered or "eye" in lowered:
            return "vision"
        if "therapy" in lowered or "ayur" in lowered or "homeopathy" in lowered:
            return "alternative_medicine"
        if "medicine" in lowered or "drug" in lowered:
            return "pharmacy"
        return "other"

    @classmethod
    def _normalize_line_item_payload(cls, payload: dict[str, Any]) -> LineItem:
        amount = cls._to_float(payload.get("amount"))
        if amount is None:
            amount = cls._to_float(payload.get("net_amount"))
        if amount is None:
            amount = cls._to_float(payload.get("gross_amount"))
        if amount is None:
            amount = cls._to_float(payload.get("paid_amount"))

        label = str(payload.get("label") or payload.get("package_name") or "Other")
        category = str(payload.get("category") or cls._categorize_label(label))
        return LineItem(
            label=label,
            category=category,
            amount=float(amount or 0),
            patient_name=payload.get("patient_name"),
            patient_relation=payload.get("patient_relation"),
            status=payload.get("status"),
            gross_amount=cls._to_float(payload.get("gross_amount")),
            paid_amount=cls._to_float(payload.get("paid_amount")),
            net_amount=cls._to_float(payload.get("net_amount")),
            refund_amount=cls._to_float(payload.get("refund_amount")),
            package_id=payload.get("package_id"),
            package_name=payload.get("package_name"),
            package_components=cls._clean_string_list(payload.get("package_components", [])),
            service_date=payload.get("service_date"),
            covered=payload.get("covered"),
            notes=payload.get("notes"),
        )

    @staticmethod
    def _to_float(value: Any) -> float | None:
        if value in (None, ""):
            return None
        try:
            return float(value)
        except (TypeError, ValueError):
            return None

    @staticmethod
    def _clean_string_list(values: Any) -> list[str]:
        if not isinstance(values, list):
            return []
        cleaned: list[str] = []
        for value in values:
            if value is None:
                continue
            text = str(value).strip()
            if text:
                cleaned.append(text)
        return cleaned

    @staticmethod
    def _unique_preserving_order(values: list[str]) -> list[str]:
        unique: list[str] = []
        for value in values:
            if value not in unique:
                unique.append(value)
        return unique

    @staticmethod
    def _names_match(expected: str, actual: str) -> bool:
        normalized_expected = "".join(ch.lower() for ch in expected if ch.isalnum())
        normalized_actual = "".join(ch.lower() for ch in actual if ch.isalnum())
        return normalized_expected in normalized_actual or normalized_actual in normalized_expected
