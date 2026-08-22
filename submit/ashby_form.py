"""Fills the unambiguous personal-info fields on an Ashby application form.
Selectors verified against a live posting (jobs.ashbyhq.com/ramp/.../application) on
2026-08-21. Ashby's "_systemfield_*" ids are stable across postings; everything else
(Phone, LinkedIn, Location, Website) uses label-based lookup since those ids are
random UUIDs generated per posting.

Deliberately does NOT touch any posting-specific screening question (Ashby postings
regularly include free-text/company-specific questions -- one live example even had a
"decode this secret message" trick question) -- those need a human's actual answer.
"""
from __future__ import annotations

from playwright.sync_api import Page


def fill_form(page: Page, profile: dict, resume_path: str) -> list[tuple[str, str]]:
    results: list[tuple[str, str]] = []
    full_name = f"{profile['first_name']} {profile['last_name']}".strip()

    def fill_by_selector(selector: str, value: str, label: str) -> None:
        if not value:
            results.append((label, "skipped (no value in applicant.yaml)"))
            return
        try:
            page.locator(selector).fill(value, timeout=5000)
            results.append((label, "filled"))
        except Exception:
            results.append((label, "not found on this form"))

    def fill_by_label(label_text: str, value: str, label: str) -> None:
        if not value:
            results.append((label, "skipped (no value in applicant.yaml)"))
            return
        try:
            page.get_by_label(label_text, exact=False).first.fill(value, timeout=5000)
            results.append((label, "filled"))
        except Exception:
            results.append((label, "not found on this form"))

    fill_by_selector("#_systemfield_name", full_name, "Full name")
    fill_by_selector("#_systemfield_email", profile["email"], "Email")
    fill_by_label("Phone", profile["phone"], "Phone")
    fill_by_label("Where do you plan on working", profile["location"], "Location")
    fill_by_label("LinkedIn", profile["linkedin_url"], "LinkedIn")
    fill_by_label("Website", profile["website_url"], "Website")

    try:
        page.locator("#_systemfield_resume").set_input_files(resume_path, timeout=5000)
        results.append(("Resume", "uploaded"))
    except Exception:
        results.append(("Resume", "not found on this form"))

    results.append(("Screening questions", "left for you to fill manually"))
    return results
