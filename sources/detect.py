"""Detects which ATS platform a posting URL actually points to, regardless of
which pipeline sourced it. The github_tracker fallback source pulls postings
from every ATS -- many of those URLs are actually Greenhouse/Lever/Ashby pages
even though `source` on the row says "github_tracker". This lets tailoring and
submission work on those too, instead of being stuck with no form-filler.
"""
from __future__ import annotations

import re

_PATTERNS = [
    ("greenhouse", re.compile(r"(?:job-boards|boards)\.greenhouse\.io/([^/]+)/jobs/(\d+)")),
    ("lever", re.compile(r"jobs\.lever\.co/([^/]+)/([0-9a-f-]{36})")),
    ("ashby", re.compile(r"jobs\.ashbyhq\.com/([^/]+)/([0-9a-f-]{36})")),
]


def detect_platform(url: str) -> tuple[str, str, str] | None:
    """Returns (platform, company_slug, job_id) if the URL matches a known ATS
    pattern, else None."""
    for platform, pattern in _PATTERNS:
        match = pattern.search(url)
        if match:
            return platform, match.group(1), match.group(2)
    return None
