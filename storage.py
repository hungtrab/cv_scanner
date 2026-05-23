import json
import re
import sqlite3
from datetime import datetime
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent / "cv_workflow.db"

DEFAULT_CANDIDATE_STATUS = "new"


def get_connection() -> sqlite3.Connection:
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    return connection


def init_db() -> None:
    with get_connection() as connection:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS jobs (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                company TEXT,
                location TEXT,
                summary TEXT,
                description TEXT NOT NULL,
                source_file TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS analysis_runs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                job_id TEXT NOT NULL,
                results_json TEXT NOT NULL,
                errors_json TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY (job_id) REFERENCES jobs (id)
            )
            """
        )
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS candidate_reviews (
                job_id TEXT NOT NULL,
                candidate_key TEXT NOT NULL,
                status TEXT NOT NULL,
                note TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                PRIMARY KEY (job_id, candidate_key),
                FOREIGN KEY (job_id) REFERENCES jobs (id)
            )
            """
        )
        migrate_legacy_job_runs(connection)


def migrate_legacy_job_runs(connection: sqlite3.Connection) -> None:
    has_legacy_table = connection.execute(
        """
        SELECT name
        FROM sqlite_master
        WHERE type = 'table' AND name = 'job_runs'
        """
    ).fetchone()
    if not has_legacy_table:
        return

    legacy_rows = connection.execute(
        """
        SELECT job_id, results_json, errors_json, updated_at
        FROM job_runs
        """
    ).fetchall()
    for row in legacy_rows:
        already_migrated = connection.execute(
            """
            SELECT 1
            FROM analysis_runs
            WHERE job_id = ? AND created_at = ?
            LIMIT 1
            """,
            (row["job_id"], row["updated_at"]),
        ).fetchone()
        if already_migrated:
            continue
        connection.execute(
            """
            INSERT INTO analysis_runs (job_id, results_json, errors_json, created_at)
            VALUES (?, ?, ?, ?)
            """,
            (row["job_id"], row["results_json"], row["errors_json"], row["updated_at"]),
        )


def slugify(value: str) -> str:
    lowered = value.lower().strip()
    normalized = re.sub(r"[^a-z0-9]+", "-", lowered)
    return normalized.strip("-") or "job"


def create_job_id(title: str) -> str:
    timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
    return f"{slugify(title)}-{timestamp}"


def get_candidate_key(result: dict) -> str:
    profile = result.get("profile", {})
    email = (profile.get("email") or "").strip().lower()
    if email:
        return email
    name = (profile.get("name") or result.get("file_name") or "candidate").strip().lower()
    file_name = (result.get("file_name") or "").strip().lower()
    return f"{name}::{file_name}"


def upsert_job(job: dict) -> None:
    now = datetime.now().isoformat(timespec="seconds")
    with get_connection() as connection:
        connection.execute(
            """
            INSERT INTO jobs (id, title, company, location, summary, description, source_file, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                title = excluded.title,
                company = excluded.company,
                location = excluded.location,
                summary = excluded.summary,
                description = excluded.description,
                source_file = excluded.source_file,
                updated_at = excluded.updated_at
            """,
            (
                job["id"],
                job["title"],
                job.get("company", ""),
                job.get("location", ""),
                job.get("summary", ""),
                job["description"],
                job.get("source_file", ""),
                job.get("created_at", now),
                now,
            ),
        )


def list_jobs() -> list[dict]:
    with get_connection() as connection:
        rows = connection.execute(
            """
            SELECT id, title, company, location, summary, description, source_file, created_at, updated_at
            FROM jobs
            ORDER BY updated_at DESC, created_at DESC
            """
        ).fetchall()
    return [dict(row) for row in rows]


def get_job(job_id: str) -> dict | None:
    with get_connection() as connection:
        row = connection.execute(
            """
            SELECT id, title, company, location, summary, description, source_file, created_at, updated_at
            FROM jobs
            WHERE id = ?
            """,
            (job_id,),
        ).fetchone()
    return dict(row) if row else None


def save_analysis_run(job_id: str, results: list[dict], errors: list[dict]) -> int:
    now = datetime.now().isoformat(timespec="seconds")
    with get_connection() as connection:
        cursor = connection.execute(
            """
            INSERT INTO analysis_runs (job_id, results_json, errors_json, created_at)
            VALUES (?, ?, ?, ?)
            """,
            (job_id, json.dumps(results, ensure_ascii=False), json.dumps(errors, ensure_ascii=False), now),
        )
    return int(cursor.lastrowid)


def list_analysis_runs(job_id: str) -> list[dict]:
    with get_connection() as connection:
        rows = connection.execute(
            """
            SELECT id, job_id, results_json, errors_json, created_at
            FROM analysis_runs
            WHERE job_id = ?
            ORDER BY id DESC
            """,
            (job_id,),
        ).fetchall()
    return [
        {
            "id": row["id"],
            "job_id": row["job_id"],
            "results": json.loads(row["results_json"]),
            "errors": json.loads(row["errors_json"]),
            "created_at": row["created_at"],
        }
        for row in rows
    ]


def get_latest_analysis_run(job_id: str) -> dict:
    runs = list_analysis_runs(job_id)
    if not runs:
        return {"id": None, "job_id": job_id, "results": [], "errors": [], "created_at": ""}
    return runs[0]


def get_analysis_run(run_id: int) -> dict | None:
    with get_connection() as connection:
        row = connection.execute(
            """
            SELECT id, job_id, results_json, errors_json, created_at
            FROM analysis_runs
            WHERE id = ?
            """,
            (run_id,),
        ).fetchone()
    if not row:
        return None
    return {
        "id": row["id"],
        "job_id": row["job_id"],
        "results": json.loads(row["results_json"]),
        "errors": json.loads(row["errors_json"]),
        "created_at": row["created_at"],
    }


def upsert_candidate_review(job_id: str, candidate_key: str, status: str, note: str) -> None:
    now = datetime.now().isoformat(timespec="seconds")
    with get_connection() as connection:
        connection.execute(
            """
            INSERT INTO candidate_reviews (job_id, candidate_key, status, note, updated_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(job_id, candidate_key) DO UPDATE SET
                status = excluded.status,
                note = excluded.note,
                updated_at = excluded.updated_at
            """,
            (job_id, candidate_key, status, note.strip(), now),
        )


def get_candidate_reviews(job_id: str) -> dict[str, dict]:
    with get_connection() as connection:
        rows = connection.execute(
            """
            SELECT candidate_key, status, note, updated_at
            FROM candidate_reviews
            WHERE job_id = ?
            """,
            (job_id,),
        ).fetchall()
    return {
        row["candidate_key"]: {
            "status": row["status"],
            "note": row["note"],
            "updated_at": row["updated_at"],
        }
        for row in rows
    }
