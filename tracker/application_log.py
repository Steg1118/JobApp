"""CSV-backed log of every posting seen and every application attempt.

One row per (source, id) posting. `status` tracks where it is in the pipeline:
  found          -> matched filters this run, not yet applied
  queued         -> form filled, waiting on manual review (mode: queue)
  applied        -> submitted (mode: auto, or manually confirmed after review)
  skipped_cap    -> matched filters but daily_application_cap was hit this run
"""
from __future__ import annotations

import csv
from datetime import datetime, timezone
from pathlib import Path

LOG_PATH = Path(__file__).parent.parent / "data" / "application_log.csv"
FIELDNAMES = [
    "date_logged",
    "company",
    "company_slug",
    "title",
    "location",
    "source",
    "id",
    "url",
    "status",
]


def _ensure_log_exists() -> None:
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    if not LOG_PATH.exists():
        with open(LOG_PATH, "w", newline="", encoding="utf-8") as f:
            csv.DictWriter(f, fieldnames=FIELDNAMES).writeheader()


def load_seen_urls() -> set[str]:
    """URLs already logged, for de-duplication — never process the same posting twice."""
    _ensure_log_exists()
    with open(LOG_PATH, newline="", encoding="utf-8") as f:
        return {row["url"] for row in csv.DictReader(f)}


def load_all() -> list[dict]:
    """All logged rows, most recently logged first."""
    _ensure_log_exists()
    with open(LOG_PATH, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    return list(reversed(rows))


def find_by_url(url: str) -> dict | None:
    """Look up a logged posting's source/company_slug/id, e.g. to re-fetch its
    full job description for resume tailoring."""
    _ensure_log_exists()
    with open(LOG_PATH, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if row["url"] == url:
                return row
    return None


def append(postings: list[dict], status: str) -> None:
    _ensure_log_exists()
    with open(LOG_PATH, "a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDNAMES)
        now = datetime.now(timezone.utc).isoformat()
        for p in postings:
            writer.writerow(
                {
                    "date_logged": now,
                    "company": p.get("company", ""),
                    "company_slug": p.get("company_slug") or "",
                    "title": p.get("title", ""),
                    "location": p.get("location", ""),
                    "source": p.get("source", ""),
                    "id": p.get("id", ""),
                    "url": p.get("url", ""),
                    "status": status,
                }
            )


def status_counts() -> dict[str, int]:
    _ensure_log_exists()
    counts: dict[str, int] = {}
    with open(LOG_PATH, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            counts[row["status"]] = counts.get(row["status"], 0) + 1
    return counts
