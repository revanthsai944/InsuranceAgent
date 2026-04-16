from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from typing import Any, Iterator

from .config import get_settings


def _connect() -> sqlite3.Connection:
    connection = sqlite3.connect(get_settings().database_path, check_same_thread=False)
    connection.row_factory = sqlite3.Row
    return connection


@contextmanager
def get_connection() -> Iterator[sqlite3.Connection]:
    connection = _connect()
    try:
        yield connection
        connection.commit()
    finally:
        connection.close()


def initialize_database() -> None:
    with get_connection() as connection:
        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS claims (
                claim_id TEXT PRIMARY KEY,
                member_id TEXT NOT NULL,
                member_name TEXT NOT NULL,
                treatment_date TEXT NOT NULL,
                claim_amount REAL NOT NULL,
                decision TEXT NOT NULL,
                approved_amount REAL NOT NULL,
                confidence_score REAL NOT NULL,
                review_status TEXT NOT NULL,
                metadata_json TEXT NOT NULL,
                extracted_json TEXT NOT NULL,
                decision_json TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS claim_documents (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                claim_id TEXT NOT NULL,
                filename TEXT NOT NULL,
                content_type TEXT,
                document_type TEXT NOT NULL,
                file_path TEXT,
                extracted_text TEXT NOT NULL,
                raw_payload TEXT,
                FOREIGN KEY(claim_id) REFERENCES claims(claim_id)
            );
            """
        )


def _to_json(payload: dict[str, Any]) -> str:
    return json.dumps(payload, ensure_ascii=False)


def insert_claim(
    *,
    claim_id: str,
    member_id: str,
    member_name: str,
    treatment_date: str,
    claim_amount: float,
    decision: str,
    approved_amount: float,
    confidence_score: float,
    review_status: str,
    metadata_json: dict[str, Any],
    extracted_json: dict[str, Any],
    decision_json: dict[str, Any],
    documents: list[dict[str, Any]],
) -> None:
    now = datetime.utcnow().isoformat()
    with get_connection() as connection:
        connection.execute(
            """
            INSERT INTO claims (
                claim_id, member_id, member_name, treatment_date, claim_amount,
                decision, approved_amount, confidence_score, review_status,
                metadata_json, extracted_json, decision_json, created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                claim_id,
                member_id,
                member_name,
                treatment_date,
                claim_amount,
                decision,
                approved_amount,
                confidence_score,
                review_status,
                _to_json(metadata_json),
                _to_json(extracted_json),
                _to_json(decision_json),
                now,
                now,
            ),
        )
        connection.executemany(
            """
            INSERT INTO claim_documents (
                claim_id, filename, content_type, document_type, file_path, extracted_text, raw_payload
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    claim_id,
                    document["filename"],
                    document.get("content_type"),
                    document["document_type"],
                    document.get("file_path"),
                    document.get("extracted_text", ""),
                    _to_json(document.get("raw_payload") or {}),
                )
                for document in documents
            ],
        )


def list_claim_rows(
    *,
    decision: str | None = None,
    review_status: str | None = None,
    search: str | None = None,
) -> list[sqlite3.Row]:
    query = """
        SELECT claim_id, member_id, member_name, treatment_date, claim_amount, decision,
               approved_amount, confidence_score, review_status, created_at
        FROM claims
    """
    conditions: list[str] = []
    params: list[Any] = []

    if decision:
        conditions.append("decision = ?")
        params.append(decision)
    if review_status:
        conditions.append("review_status = ?")
        params.append(review_status)
    if search:
        conditions.append("(member_name LIKE ? OR claim_id LIKE ? OR member_id LIKE ?)")
        needle = f"%{search}%"
        params.extend([needle, needle, needle])

    if conditions:
        query += " WHERE " + " AND ".join(conditions)

    query += " ORDER BY created_at DESC"

    with get_connection() as connection:
        return connection.execute(query, params).fetchall()


def get_claim_row(claim_id: str) -> sqlite3.Row | None:
    with get_connection() as connection:
        return connection.execute("SELECT * FROM claims WHERE claim_id = ?", (claim_id,)).fetchone()


def get_document_rows(claim_id: str) -> list[sqlite3.Row]:
    with get_connection() as connection:
        return connection.execute(
            "SELECT * FROM claim_documents WHERE claim_id = ? ORDER BY id ASC",
            (claim_id,),
        ).fetchall()


def update_claim_review_status(claim_id: str, review_status: str) -> None:
    with get_connection() as connection:
        connection.execute(
            """
            UPDATE claims
            SET review_status = ?, updated_at = ?
            WHERE claim_id = ?
            """,
            (review_status, datetime.utcnow().isoformat(), claim_id),
        )


def get_approved_total_for_member(member_id: str, year: int) -> float:
    with get_connection() as connection:
        row = connection.execute(
            """
            SELECT COALESCE(SUM(approved_amount), 0)
            FROM claims
            WHERE member_id = ?
              AND decision IN ('APPROVED', 'PARTIAL')
              AND substr(treatment_date, 1, 4) = ?
            """,
            (member_id, str(year)),
        ).fetchone()
        return float(row[0] or 0)
