"""Fallback/supplement source: parses the New-Grad-2027 GitHub tracker README table.

https://github.com/vanshb03/New-Grad-2027 — a crowdsourced markdown table of new-grad
postings across every ATS (Greenhouse/Lever/Ashby/Workday/custom). Useful for surfacing
postings from companies not in company_list.yaml, at the cost of messier normalization.
"""
from __future__ import annotations

import re

import requests

README_URL = "https://raw.githubusercontent.com/vanshb03/New-Grad-2027/main/README.md"

# Matches: | **Company** | Role | Location | <a href="URL">...</a> | Date |
_ROW_RE = re.compile(
    r"\|\s*\*\*(?P<company>[^*]+)\*\*\s*\|\s*(?P<role>[^|]+?)\s*\|\s*(?P<location>[^|]+?)\s*\|"
    r"\s*(?:<a href=\"(?P<url>[^\"]+)\"|[^|])[^|]*\|\s*(?P<date>[^|]+?)\s*\|"
)


def fetch_postings() -> list[dict]:
    """Fetch and normalize rows from the tracker README table."""
    resp = requests.get(README_URL, timeout=15)
    resp.raise_for_status()
    return [_normalize(m) for m in _ROW_RE.finditer(resp.text) if m.group("url")]


def _normalize(match: re.Match) -> dict:
    location = match.group("location").replace("</br>", "; ").strip()
    return {
        "source": "github_tracker",
        "company": match.group("company").strip(),
        "company_slug": None,
        "id": match.group("url"),
        "title": match.group("role").strip(),
        "location": location,
        "url": match.group("url"),
        "updated_at": match.group("date").strip(),
        "department": None,
        "description": None,
    }
