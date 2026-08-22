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


def fetch_description(company_slug: str, job_id: str) -> str:
    """Fetch the full JD for one posting -- the list endpoint omits content by
    default (fetching it for every posting on every run would be wasteful for
    boards with thousands of postings), so this is called on-demand per posting.
    """
    url = f"{BASE_URL.format(company=company_slug)}/{job_id}"
    resp = requests.get(url, params={"content": "true"}, timeout=15)
    resp.raise_for_status()
    return resp.json().get("content", "")


def verify_slug(company_slug: str) -> bool:
    """Cheap check that a board slug resolves before adding it to company_list.yaml."""
    resp = requests.get(BASE_URL.format(company=company_slug), timeout=15)
    return resp.status_code == 200
