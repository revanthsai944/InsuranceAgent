from __future__ import annotations

import json
from functools import lru_cache
from typing import Any

from .config import get_settings


@lru_cache(maxsize=1)
def load_policy_terms() -> dict[str, Any]:
    settings = get_settings()
    return json.loads((settings.docs_dir / "policy_terms.json").read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def load_adjudication_rules() -> str:
    settings = get_settings()
    return (settings.docs_dir / "adjudication_rules.md").read_text(encoding="utf-8")


@lru_cache(maxsize=1)
def load_test_cases() -> dict[str, Any]:
    settings = get_settings()
    return json.loads((settings.docs_dir / "test_cases.json").read_text(encoding="utf-8"))


def build_public_policy() -> dict[str, Any]:
    policy = load_policy_terms()
    return {
        "policy_id": policy["policy_id"],
        "policy_name": policy["policy_name"],
        "effective_date": policy["effective_date"],
        "annual_limit": policy["coverage_details"]["annual_limit"],
        "per_claim_limit": policy["coverage_details"]["per_claim_limit"],
        "network_hospitals": policy["network_hospitals"],
        "claim_requirements": policy["claim_requirements"],
        "coverage_details": policy["coverage_details"],
        "waiting_periods": policy["waiting_periods"],
        "exclusions": policy["exclusions"],
        "rules_digest": load_adjudication_rules(),
    }
