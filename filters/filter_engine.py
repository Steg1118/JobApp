"""Applies filters/settings.yaml rules to a list of normalized postings."""
from __future__ import annotations

import re
from pathlib import Path

import yaml

SETTINGS_PATH = Path(__file__).parent / "settings.yaml"

_MASTERS_RE = re.compile(r"\bmaster'?s?\b", re.IGNORECASE)
_PHD_RE = re.compile(r"\bph\.?d\.?\b", re.IGNORECASE)
_MASTERS_REQUIRED_RE = re.compile(r"\bmaster'?s?\s+(required|degree required)\b", re.IGNORECASE)
_PHD_REQUIRED_RE = re.compile(r"\bph\.?d\.?\s+(required|degree required)\b", re.IGNORECASE)

_SEASON_YEAR_RE = re.compile(r"\b(winter|spring|summer|fall|autumn)\s*'?(20\d{2})\b", re.IGNORECASE)
_SEASON_START_MONTH = {"winter": 1, "spring": 3, "summer": 6, "fall": 9, "autumn": 9}


def load_settings(path: Path = SETTINGS_PATH) -> dict:
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


def matches_location(posting: dict, settings: dict) -> bool:
    loc = (posting.get("location") or "").lower()
    if not loc:
        return False
    excludes = [e.lower() for e in settings["location"].get("exclude", [])]
    if any(e in loc for e in excludes):
        return False
    includes = [i.lower() for i in settings["location"].get("include", [])]
    return any(i in loc for i in includes)


def matches_role(posting: dict, settings: dict) -> bool:
    title = (posting.get("title") or "").lower()
    excludes = [e.lower() for e in settings["role_focus"].get("exclude_keywords", [])]
    if any(e in title for e in excludes):
        return False
    seniority_excludes = [e.lower() for e in settings["role_focus"].get("exclude_seniority_keywords", [])]
    if any(e in f" {title} " for e in seniority_excludes):
        return False
    includes = [i.lower() for i in settings["role_focus"].get("include_keywords", [])]
    return any(i in title for i in includes)


def matches_degree_requirements(posting: dict, settings: dict) -> bool:
    """Best-effort: only excludes postings whose *title* flags an advanced-degree
    requirement. Full-text description scanning happens later in the tailor step,
    where the JD is fetched in full anyway — doing it here would mean re-fetching
    every posting's description just to filter, which is wasteful at this stage.
    """
    title = posting.get("title") or ""
    rules = settings["degree_requirements"]
    if rules.get("exclude_masters_only") and _MASTERS_REQUIRED_RE.search(title):
        return False
    if rules.get("exclude_phd_only") and _PHD_REQUIRED_RE.search(title):
        return False
    return True


def extract_start_signal(title: str) -> str | None:
    """Best-effort "Season YYYY" extracted from a title, e.g. "[Summer 2027] ..."
    -> "Summer 2027". Returns None if no season+year is mentioned (common for
    full-time/new-grad roles, which usually don't pin a specific start month)."""
    match = _SEASON_YEAR_RE.search(title or "")
    if not match:
        return None
    return f"{match.group(1).title()} {match.group(2)}"


def matches_start_availability(posting: dict, settings: dict) -> bool:
    """Excludes postings whose title mentions a season+year start earlier than
    `availability.earliest_start` (e.g. still in school -- can't start an
    internship this summer). Postings with no season/year in the title (most
    full-time/new-grad roles) are never excluded by this rule -- there's no
    signal to act on, and those start dates are usually negotiable anyway.
    """
    earliest = settings.get("availability", {}).get("earliest_start")
    if not earliest:
        return True

    match = _SEASON_YEAR_RE.search(posting.get("title") or "")
    if not match:
        return True

    season, year = match.group(1).lower(), int(match.group(2))
    posting_start = (year, _SEASON_START_MONTH[season])
    earliest_year, earliest_month = (int(x) for x in earliest.split("-"))
    return posting_start >= (earliest_year, earliest_month)


def apply_filters(postings: list[dict], settings: dict | None = None) -> list[dict]:
    """Return only postings that pass location, role, degree, and start-availability filters."""
    settings = settings or load_settings()
    return [
        p
        for p in postings
        if matches_location(p, settings)
        and matches_role(p, settings)
        and matches_degree_requirements(p, settings)
        and matches_start_availability(p, settings)
    ]
