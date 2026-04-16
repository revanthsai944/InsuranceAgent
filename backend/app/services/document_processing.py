from __future__ import annotations

import base64
from dataclasses import dataclass
from pathlib import Path

import fitz
import httpx
from markitdown import MarkItDown

from ..config import get_settings


@dataclass
class DocumentProcessingResult:
    text: str
    metadata: dict[str, object]


class DocumentProcessor:
    _IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif", ".tif", ".tiff"}
    _PDF_SUFFIXES = {".pdf"}

    def __init__(self) -> None:
        self._settings = get_settings()
        self._converter = MarkItDown()

    def process(self, file_path: Path) -> DocumentProcessingResult:
        suffix = file_path.suffix.lower()
        if suffix in self._PDF_SUFFIXES:
            return self._process_pdf(file_path)
        if suffix in self._IMAGE_SUFFIXES:
            return self._process_image(file_path)

        try:
            result = self._converter.convert(str(file_path))
            text = getattr(result, "text_content", None)
            if text:
                return DocumentProcessingResult(
                    text=text.strip(),
                    metadata={"source": "markitdown", "text_layer": True},
                )
        except Exception:
            pass

        if self._looks_binary(file_path):
            return DocumentProcessingResult(
                text="",
                metadata={"source": "binary_unsupported", "text_layer": False},
            )

        try:
            return DocumentProcessingResult(
                text=file_path.read_text(encoding="utf-8", errors="ignore").strip(),
                metadata={"source": "plain_text_fallback", "text_layer": True},
            )
        except Exception:
            return DocumentProcessingResult(
                text="",
                metadata={"source": "unreadable", "text_layer": False},
            )

    def _process_pdf(self, file_path: Path) -> DocumentProcessingResult:
        page_texts: list[str] = []
        rendered_pages = 0

        try:
            document = fitz.open(file_path)
        except Exception:
            return DocumentProcessingResult(
                text="",
                metadata={"source": "pdf_open_failed", "text_layer": False},
            )

        page_count = document.page_count

        with document:
            for page_index in range(page_count):
                page = document.load_page(page_index)
                text = self._extract_pdf_page_text(page)
                if self._is_strong_text(text):
                    page_texts.append(text)
                    continue

                if self._settings.has_llm_config:
                    try:
                        pixmap = page.get_pixmap(dpi=180, alpha=False)
                        image_bytes = pixmap.tobytes("png")
                        fallback_text = self._extract_with_vision(
                            file_bytes=image_bytes,
                            content_type="image/png",
                            filename=f"{file_path.stem}-page-{page_index + 1}.png",
                        )
                    except Exception:
                        fallback_text = ""

                    rendered_pages += 1
                    if fallback_text:
                        page_texts.append(fallback_text)

        combined_text = "\n\n".join(chunk for chunk in page_texts if chunk).strip()
        return DocumentProcessingResult(
            text=combined_text,
            metadata={
                "source": "pdf_text" if rendered_pages == 0 else "pdf_rendered_image",
                "text_layer": bool(combined_text and rendered_pages == 0),
                "pages_processed": page_count,
                "pages_rendered": rendered_pages,
            },
        )

    @staticmethod
    def _extract_pdf_page_text(page: fitz.Page) -> str:
        text = DocumentProcessor._safe_get_page_text(page, "text")
        if DocumentProcessor._is_strong_text(text):
            return text

        block_text = DocumentProcessor._extract_text_from_blocks(page)
        if DocumentProcessor._is_strong_text(block_text):
            return block_text

        return text or block_text

    def _process_image(self, file_path: Path) -> DocumentProcessingResult:
        if self._settings.has_llm_config:
            try:
                content_type = self._guess_content_type(file_path)
                text = self._extract_with_vision(
                    file_bytes=file_path.read_bytes(),
                    content_type=content_type,
                    filename=file_path.name,
                )
                if text:
                    return DocumentProcessingResult(
                        text=text,
                        metadata={
                            "source": "vision_image",
                            "text_layer": False,
                            "pages_processed": 1,
                        },
                    )
            except Exception:
                pass

        return DocumentProcessingResult(
            text="",
            metadata={"source": "image_without_ocr", "text_layer": False},
        )

    def _extract_with_vision(self, *, file_bytes: bytes, content_type: str, filename: str) -> str:
        base_url = self._settings.llm_base_url.rstrip("/")
        if base_url.endswith("/chat/completions"):
            endpoint = base_url
        elif base_url.endswith("/v1"):
            endpoint = f"{base_url}/chat/completions"
        else:
            endpoint = f"{base_url}/v1/chat/completions"

        data_uri = self._to_data_uri(file_bytes, content_type)
        headers = {"Content-Type": "application/json"}
        if self._settings.llm_api_key:
            headers["Authorization"] = f"Bearer {self._settings.llm_api_key}"

        messages = [
            {
                "role": "system",
                "content": self._settings.vision_prompt,
            },
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": f"Document filename: {filename}"},
                    {"type": "image_url", "image_url": {"url": data_uri}},
                ],
            },
        ]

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
            return payload["choices"][0]["message"]["content"].strip()

    @staticmethod
    def _to_data_uri(file_bytes: bytes, content_type: str) -> str:
        encoded = base64.b64encode(file_bytes).decode("utf-8")
        return f"data:{content_type};base64,{encoded}"

    @staticmethod
    def _guess_content_type(file_path: Path) -> str:
        suffix = file_path.suffix.lower()
        if suffix in {".jpg", ".jpeg"}:
            return "image/jpeg"
        if suffix == ".png":
            return "image/png"
        if suffix == ".webp":
            return "image/webp"
        if suffix == ".gif":
            return "image/gif"
        if suffix in {".tif", ".tiff"}:
            return "image/tiff"
        return "application/octet-stream"

    @staticmethod
    def _is_strong_text(text: str) -> bool:
        cleaned = text.strip()
        if len(cleaned) < 40:
            return False
        alpha_chars = sum(char.isalpha() for char in cleaned)
        return alpha_chars >= 20

    @staticmethod
    def _safe_get_page_text(page: fitz.Page, option: str) -> str:
        try:
            return page.get_text(option).strip()
        except Exception:
            return ""

    @staticmethod
    def _extract_text_from_blocks(page: fitz.Page) -> str:
        try:
            blocks = page.get_text("blocks")
        except Exception:
            return ""

        lines: list[str] = []
        for block in blocks:
            if len(block) >= 5:
                block_text = str(block[4]).strip()
                if block_text:
                    lines.append(block_text)
        return "\n".join(lines).strip()

    @classmethod
    def _looks_binary(cls, file_path: Path) -> bool:
        if file_path.suffix.lower() in cls._IMAGE_SUFFIXES:
            return True

        try:
            header = file_path.read_bytes()[:512]
        except Exception:
            return False

        return b"\x00" in header

    @staticmethod
    def detect_document_type(filename: str, extracted_text: str) -> str:
        haystack = f"{filename}\n{extracted_text}".lower()
        if "prescription" in haystack or "rx" in haystack or "diagnosis" in haystack:
            return "prescription"
        if "pharmacy" in haystack or "medicine name" in haystack or "drug license" in haystack:
            return "pharmacy_bill"
        if "report" in haystack or "normal range" in haystack or "pathologist" in haystack:
            return "diagnostic_report"
        if "invoice" in haystack or "bill" in haystack or "gst" in haystack:
            return "bill"
        return "supporting_document"
