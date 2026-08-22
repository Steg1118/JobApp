"""Lever job board API client.

Public endpoint, no auth needed: https://api.lever.co/v0/postings/{company}
"""
from __future__ import annotations

import requests

BASE_URL = "https://api.lever.co/v0/postings/{company}"


def fetch_postings(company_slug: str) -> list[dict]:
    """Fetch and normalize all open postings for one Lever board."""
    resp = requests.get(BASE_URL.format(company=company_slug), params={"mode": "json"}, timeout=15)
    resp.raise_for_status()
    postings = resp.json()
    return [_normalize(p, company_slug) for p in postings]


def _normalize(posting: dict, company_slug: str) -> dict:
    categories = posting.get("categories", {})
    return {
        "source": "lever",
        "company": company_slug,
        "company_slug": company_slug,
        "id": posting["id"],
        "title": posting["text"],
        "location": categories.get("location", ""),
        "url": posting["hostedUrl"],
        "updated_at": posting.get("createdAt"),
        "department": categories.get("team"),
        "description": posting.get("descriptionPlain") or posting.get("description"),
    }


def fetch_description(company_slug: str, posting_id: str) -> str:
    """Fetch a single posting -- the list endpoint already includes full text,
    but this lets the tailor step re-fetch just one posting without re-pulling
    the whole board.
    """
    url = f"{BASE_URL.format(company=company_slug)}/{posting_id}"
    resp = requests.get(url, params={"mode": "json"}, timeout=15)
    resp.raise_for_status()
    posting = resp.json()
    return posting.get("descriptionPlain") or posting.get("description") or ""


def verify_slug(company_slug: str) -> bool:
    resp = requests.get(BASE_URL.format(company=company_slug), timeout=15)
    return resp.status_code == 200
