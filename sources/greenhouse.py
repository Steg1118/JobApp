"""Greenhouse job board API client.

Public endpoint, no auth needed: https://api.greenhouse.io/v1/boards/{company}/jobs
"""
from __future__ import annotations

import requests

BASE_URL = "https://api.greenhouse.io/v1/boards/{company}/jobs"


def fetch_postings(company_slug: str, include_content: bool = False) -> list[dict]:
    """Fetch and normalize all open postings for one Greenhouse board."""
    params = {"content": "true"} if include_content else {}
    resp = requests.get(BASE_URL.format(company=company_slug), params=params, timeout=15)
    resp.raise_for_status()
    jobs = resp.json().get("jobs", [])
    return [_normalize(job, company_slug) for job in jobs]


def _normalize(job: dict, company_slug: str) -> dict:
    return {
        "source": "greenhouse",
        "company": job.get("company_name") or company_slug,
        "company_slug": company_slug,
        "id": str(job["id"]),
        "title": job["title"],
        "location": (job.get("location") or {}).get("name", ""),
        "url": job["absolute_url"],
        "updated_at": job.get("updated_at"),
        "department": None,
        "description": job.get("content"),
    }


def verify_slug(company_slug: str) -> bool:
    """Cheap check that a board slug resolves before adding it to company_list.yaml."""
    resp = requests.get(BASE_URL.format(company=company_slug), timeout=15)
    return resp.status_code == 200
