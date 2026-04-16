from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    backend_root: Path
    repo_root: Path
    docs_dir: Path
    data_dir: Path
    uploads_dir: Path
    database_path: Path
    llm_base_url: str | None
    llm_api_key: str | None
    llm_model: str | None
    llm_timeout_seconds: float
    vision_prompt: str

    @property
    def has_llm_config(self) -> bool:
        return bool(self.llm_base_url and self.llm_model)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    backend_root = Path(__file__).resolve().parents[1]
    repo_root = Path(__file__).resolve().parents[2]
    docs_dir = repo_root / "Docs"
    data_dir = backend_root / "data"
    uploads_dir = data_dir / "uploads"
    database_path = data_dir / "claims.db"

    data_dir.mkdir(parents=True, exist_ok=True)
    uploads_dir.mkdir(parents=True, exist_ok=True)

    return Settings(
        backend_root=backend_root,
        repo_root=repo_root,
        docs_dir=docs_dir,
        data_dir=data_dir,
        uploads_dir=uploads_dir,
        database_path=database_path,
        llm_base_url=os.getenv("LLM_BASE_URL"),
        llm_api_key=os.getenv("LLM_API_KEY"),
        llm_model=os.getenv("LLM_MODEL"),
        llm_timeout_seconds=float(os.getenv("LLM_TIMEOUT_SECONDS", "25")),
        vision_prompt=os.getenv(
            "VISION_PROMPT",
            (
                "Extract the visible text from this medical claim document accurately. "
                "Preserve key fields such as dates, patient name, doctor name, registration number, "
                "diagnosis, medicines, tests, line items, totals, headers, and bill numbers. "
                "Return plain text only."
            ),
        ),
    )
