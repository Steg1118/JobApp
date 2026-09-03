"""CSV-backed log of every posting seen and every application attempt -- the
data behind the checklist.

One row per (source, id) posting. `status` tracks where it is in the pipeline:
  found          -> matched filters, not yet applied
  applied        -> you checked it off in the checklist as applied
  no_response    -> applied, but nothing back
  skipped_cap    -> matched filters but daily_application_cap was hit this run

`deadline` (YYYY-MM-DD) is filled in by hand in the checklist -- none of the
Greenhouse/Lever/Ashby APIs expose an application deadline, so there's no
automated source for it. `source` is "manual" for postings you added
yourself (e.g. a Workday-only company like NVIDIA or Intel) rather than one
pulled from an ATS API.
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
    "category",
    "deadline",
]


def _ensure_log_exists() -> None:
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    if not LOG_PATH.exists():
        with open(LOG_PATH, "w", newline="", encoding="utf-8") as f:
            csv.DictWriter(f, fieldnames=FIELDNAMES).writeheader()
        return

    # Migrate in place if the schema has grown a column since this file was
    # written (e.g. adding "category") -- old rows just get "" for it.
    with open(LOG_PATH, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames == FIELDNAMES:
            return
        rows = list(reader)

    with open(LOG_PATH, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDNAMES)
        writer.writeheader()
        writer.writerows({field: row.get(field, "") for field in FIELDNAMES} for row in rows)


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
    """Look up a logged posting's source/company_slug/id, e.g. to resolve its
    ATS platform for the prefill step."""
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
                    "category": p.get("category") or "unknown",
                    "deadline": p.get("deadline") or "",
                }
            )


def update_status(url: str, status: str) -> bool:
    """Rewrites the logged row matching `url` with a new status, e.g. checking
    it off as 'applied'. Returns False if no row matches."""
    _ensure_log_exists()
    with open(LOG_PATH, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))

    found = False
    for row in rows:
        if row["url"] == url:
            row["status"] = status
            found = True

    if found:
        with open(LOG_PATH, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=FIELDNAMES)
            writer.writeheader()
            writer.writerows(rows)
    return found


def update_deadline(url: str, deadline: str) -> bool:
    """Rewrites the logged row matching `url` with a manually-entered
    application deadline (YYYY-MM-DD, or "" to clear it). Returns False if
    no row matches."""
    _ensure_log_exists()
    with open(LOG_PATH, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))

    found = False
    for row in rows:
        if row["url"] == url:
            row["deadline"] = deadline
            found = True

    if found:
        with open(LOG_PATH, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=FIELDNAMES)
            writer.writeheader()
            writer.writerows(rows)
    return found


def delete(url: str) -> bool:
    """Removes the logged row matching `url` entirely, e.g. when you've decided
    a posting isn't worth keeping on the checklist. Returns False if no row matches."""
    _ensure_log_exists()
    with open(LOG_PATH, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))

    remaining = [row for row in rows if row["url"] != url]
    deleted = len(remaining) != len(rows)

    if deleted:
        with open(LOG_PATH, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=FIELDNAMES)
            writer.writeheader()
            writer.writerows(remaining)
    return deleted


def status_counts() -> dict[str, int]:
    _ensure_log_exists()
    counts: dict[str, int] = {}
    with open(LOG_PATH, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            counts[row["status"]] = counts.get(row["status"], 0) + 1
    return counts
