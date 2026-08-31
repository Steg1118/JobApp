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


def extract_location_bucket(posting: dict, settings: dict) -> str:
    """Buckets a posting's location for the checklist's location filter.
    Postings are no longer excluded by location at pull time -- target
    companies (especially game studios) are spread across many regions, so
    this is informational/filterable in the UI rather than a hard gate.
    """
    loc = (posting.get("location") or "").lower()
    if not loc:
        return "Unspecified"
    if "remote" in loc:
        return "Remote"
    markers = [m.lower() for m in settings.get("location", {}).get("bay_area_markers", [])]
    if any(m in loc for m in markers):
        return "Bay Area"
    return "Other"


def _keyword_in(title: str, keyword: str) -> bool:
    """Whole-word/phrase match, so short keywords like "unity" or "ea" don't
    match as a substring of an unrelated word (e.g. "unity" inside "Community").
    """
    keyword = keyword.strip()
    if not keyword:
        return False
    pattern = r"(?<![A-Za-z0-9])" + re.escape(keyword) + r"(?![A-Za-z0-9])"
    return re.search(pattern, title, re.IGNORECASE) is not None


def matches_role(posting: dict, settings: dict) -> bool:
    title = posting.get("title") or ""
    excludes = settings["role_focus"].get("exclude_keywords", [])
    if any(_keyword_in(title, e) for e in excludes):
        return False
    seniority_excludes = settings["role_focus"].get("exclude_seniority_keywords", [])
    if any(_keyword_in(title, e) for e in seniority_excludes):
        return False
    includes = settings["role_focus"].get("include_keywords", [])
    return any(_keyword_in(title, i) for i in includes)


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


def compute_tier(posting: dict, settings: dict) -> int:
    """1 = dream/high-fit company (worth hand-tailoring), 3 = long-shot/volume
    play, 2 = everything else (default). Purely a visual priority tag for you
    to decide how much effort an application deserves -- it doesn't filter,
    sort, or change anything automatically.
    """
    tiers = settings.get("companies", {}).get("tiers", {})
    slug = (posting.get("company_slug") or "").lower()
    name = (posting.get("company") or "").lower()

    tier_1 = {s.lower() for s in tiers.get("tier_1", [])}
    tier_3 = {s.lower() for s in tiers.get("tier_3", [])}
    if slug in tier_1 or name in tier_1:
        return 1
    if slug in tier_3 or name in tier_3:
        return 3
    return 2


def apply_filters(postings: list[dict], settings: dict | None = None) -> list[dict]:
    """Return only postings that pass role, degree, and start-availability filters.
    Location is not a filter -- see extract_location_bucket for the UI filter instead.
    """
    settings = settings or load_settings()
    return [
        p
        for p in postings
        if matches_role(p, settings)
        and matches_degree_requirements(p, settings)
        and matches_start_availability(p, settings)
    ]
