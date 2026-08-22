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


def apply_filters(postings: list[dict], settings: dict | None = None) -> list[dict]:
    """Return only postings that pass location, role, and degree-requirement filters."""
    settings = settings or load_settings()
    return [
        p
        for p in postings
        if matches_location(p, settings)
        and matches_role(p, settings)
        and matches_degree_requirements(p, settings)
    ]
