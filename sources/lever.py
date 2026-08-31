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


def verify_slug(company_slug: str) -> bool:
    resp = requests.get(BASE_URL.format(company=company_slug), timeout=15)
    return resp.status_code == 200
