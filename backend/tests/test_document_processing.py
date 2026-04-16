import fitz

from app.services.document_processing import DocumentProcessor


def test_pdf_processing_uses_pymupdf_for_text_pdf(tmp_path):
    pdf_path = tmp_path / "prescription.pdf"
    document = fitz.open()
    page = document.new_page()
    page.insert_text(
        (72, 72),
        "Prescription\nDr. Sharma\nReg. No: KA/45678/2015\nDate: 2024-11-01\nDiagnosis: Viral fever",
    )
    document.save(pdf_path)
    document.close()

    processor = DocumentProcessor()
    result = processor.process(pdf_path)

    assert "Dr. Sharma" in result.text
    assert result.metadata["source"] == "pdf_text"
    assert result.metadata["pages_rendered"] == 0


def test_pdf_processing_blank_pdf_does_not_raise_on_weak_text(tmp_path):
    pdf_path = tmp_path / "blank.pdf"
    document = fitz.open()
    document.new_page()
    document.save(pdf_path)
    document.close()

    processor = DocumentProcessor()
    result = processor.process(pdf_path)

    assert result.text == ""
    assert result.metadata["source"] == "pdf_text"
    assert result.metadata["pages_processed"] == 1
    assert result.metadata["pages_rendered"] == 0
