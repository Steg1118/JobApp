"""Workday CXS (Career Experience Service) job-search API client.

Public endpoint, no auth needed -- the same one a company's own careers site
calls: POST https://{tenant}.{host}.myworkdayjobs.com/wday/cxs/{tenant}/{site}/jobs

Unlike Greenhouse/Lever/Ashby there's no cheap "list every open role" mode at
this scale (NVIDIA alone has ~2000 open reqs across every function), so each
company's config in company_list.yaml carries a `search_text` -- Workday's
own full-text search -- to narrow results before they ever reach the
role-focus filters in filters/filter_engine.py.
"""
from __future__ import annotations

import requests

_PAGE_SIZE = 20  # Workday's CXS API rejects a "limit" higher than this with a 400
_MAX_RESULTS = 60  # a few pages of search_text's most-relevant results is plenty


def _jobs_url(config: dict) -> str:
    return f"https://{config['tenant']}.{config['host']}.myworkdayjobs.com/wday/cxs/{config['tenant']}/{config['site']}/jobs"


def fetch_postings(config: dict) -> list[dict]:
    """Fetch and normalize postings for one Workday-hosted career site,
    paging through up to _MAX_RESULTS of search_text's most-relevant matches.
    """
    postings: list[dict] = []
    for offset in range(0, _MAX_RESULTS, _PAGE_SIZE):
        resp = requests.post(
            _jobs_url(config),
            json={
                "appliedFacets": {},
                "limit": _PAGE_SIZE,
                "offset": offset,
                "searchText": config.get("search_text", ""),
            },
            timeout=15,
        )
        resp.raise_for_status()
        jobs = resp.json().get("jobPostings", [])
        postings.extend(_normalize(job, config) for job in jobs)
        if len(jobs) < _PAGE_SIZE:
            break
    return postings


def _normalize(job: dict, config: dict) -> dict:
    external_path = job["externalPath"]
    return {
        "source": "workday",
        "company": config.get("display_name") or config["tenant"],
        "company_slug": config["tenant"],
        "id": external_path.rsplit("_", 1)[-1],
        "title": job["title"],
        "location": job.get("locationsText", ""),
        "url": f"https://{config['tenant']}.{config['host']}.myworkdayjobs.com/{config['site']}{external_path}",
    }


def verify_slug(config: dict) -> bool:
    """Cheap check that a Workday tenant/host/site config still resolves."""
    resp = requests.post(
        _jobs_url(config), json={"appliedFacets": {}, "limit": 1, "offset": 0, "searchText": ""}, timeout=15
    )
    return resp.status_code == 200
