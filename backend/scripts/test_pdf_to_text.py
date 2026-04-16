from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.config import get_settings
from app.services.document_processing import DocumentProcessor


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Run the current PDF-to-text pipeline against one or more PDF files."
    )
    parser.add_argument("pdfs", nargs="+", help="Path(s) to PDF files to process")
    parser.add_argument(
        "--json",
        action="store_true",
        help="Print the full result payload as JSON instead of a human-readable summary",
    )
    parser.add_argument(
        "--preview-chars",
        type=int,
        default=1200,
        help="Number of extracted text characters to preview in human-readable output",
    )
    return parser


def resolve_pdf_paths(raw_paths: list[str]) -> list[Path]:
    paths: list[Path] = []
    for raw_path in raw_paths:
        path = Path(raw_path).expanduser()
        if not path.is_absolute():
            path = (Path.cwd() / path).resolve()
        else:
            path = path.resolve()
        paths.append(path)
    return paths


def serialize_result(path: Path, processor: DocumentProcessor) -> dict[str, object]:
    result = processor.process(path)
    return {
        "file": str(path),
        "exists": path.exists(),
        "size_bytes": path.stat().st_size if path.exists() else None,
        "document_type_hint": processor.detect_document_type(path.name, result.text),
        "text_length": len(result.text),
        "text_preview": result.text,
        "metadata": result.metadata,
    }


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()

    settings = get_settings()
    processor = DocumentProcessor()
    pdf_paths = resolve_pdf_paths(args.pdfs)

    missing_paths = [path for path in pdf_paths if not path.exists()]
    if missing_paths:
        for path in missing_paths:
            print(f"Missing PDF: {path}", file=sys.stderr)
        return 1

    if not args.json:
        print("Environment")
        print(
            json.dumps(
                {
                    "has_llm_config": settings.has_llm_config,
                    "llm_base_url": settings.llm_base_url,
                    "llm_model": settings.llm_model,
                },
                indent=2,
            )
        )
        print()

    exit_code = 0
    for index, path in enumerate(pdf_paths, start=1):
        try:
            payload = serialize_result(path, processor)
        except Exception as exc:
            exit_code = 1
            if args.json:
                print(
                    json.dumps(
                        {
                            "file": str(path),
                            "error": type(exc).__name__,
                            "message": str(exc),
                        },
                        indent=2,
                    )
                )
            else:
                print(f"[{index}] {path.name}")
                print(f"Error: {type(exc).__name__}: {exc}")
                print()
            continue

        if args.json:
            print(json.dumps(payload, indent=2, ensure_ascii=False))
            continue

        preview = str(payload["text_preview"])[: args.preview_chars].strip()
        print(f"[{index}] {path.name}")
        print(f"Path: {payload['file']}")
        print(f"Detected type: {payload['document_type_hint']}")
        print(f"Text length: {payload['text_length']}")
        print(f"Metadata: {json.dumps(payload['metadata'], ensure_ascii=False)}")
        print("Preview:")
        print(preview or "<empty>")
        print()

    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
