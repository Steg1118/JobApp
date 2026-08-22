"""Ashby job board API client.

Public endpoint, no auth needed: https://api.ashbyhq.com/posting-api/job-board/{company}
"""
from __future__ import annotations

import requests

BASE_URL = "https://api.ashbyhq.com/posting-api/job-board/{company}"


def fetch_postings(company_slug: str) -> list[dict]:
    """Fetch and normalize all open postings for one Ashby job board."""
    resp = requests.get(BASE_URL.format(company=company_slug), timeout=15)
    resp.raise_for_status()
    jobs = resp.json().get("jobs", [])
    return [_normalize(job, company_slug) for job in jobs]


def _normalize(job: dict, company_slug: str) -> dict:
    return {
        "source": "ashby",
        "company": company_slug,
        "company_slug": company_slug,
        "id": job["id"],
        "title": job["title"].strip(),
        "location": job.get("location", ""),
        "url": job.get("jobUrl", ""),
        "updated_at": job.get("publishedAt"),
        "department": job.get("department"),
        "description": job.get("descriptionHtml"),
    }


def fetch_description(company_slug: str, job_id: str) -> str:
    """The list endpoint already includes full descriptionHtml per job, so this
    just re-pulls the board and picks out one posting by id.
    """
    for job in fetch_postings(company_slug):
        if job["id"] == job_id:
            return job["description"] or ""
    raise ValueError(f"job {job_id} not found on ashby/{company_slug}")


def verify_slug(company_slug: str) -> bool:
    resp = requests.get(BASE_URL.format(company=company_slug), timeout=15)
    return resp.status_code == 200
