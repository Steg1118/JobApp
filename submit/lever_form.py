"""Fills the unambiguous personal-info fields on a Lever application form.
Selectors verified against a live posting (jobs.lever.co/palantir/.../apply) on 2026-08-21.

Deliberately does NOT touch the "org" (current employer) field or any of the
posting-specific "cards[...]" screening questions (checkboxes/radios/free text) --
those vary per company and need a human's actual answer.
"""
from __future__ import annotations

from playwright.sync_api import Page


def fill_form(page: Page, profile: dict, resume_path: str) -> list[tuple[str, str]]:
    results: list[tuple[str, str]] = []
    full_name = f"{profile['first_name']} {profile['last_name']}".strip()

    def fill(selector: str, value: str, label: str) -> None:
        if not value:
            results.append((label, "skipped (no value in applicant.yaml)"))
            return
        try:
            page.locator(selector).fill(value, timeout=5000)
            results.append((label, "filled"))
        except Exception:
            results.append((label, "not found on this form"))

    fill("input[name='name']", full_name, "Full name")
    fill("input[name='email']", profile["email"], "Email")
    fill("input[name='phone']", profile["phone"], "Phone")
    fill("#location-input", profile["location"], "Location")
    fill("input[name='urls[LinkedIn]']", profile["linkedin_url"], "LinkedIn")
    fill("input[name='urls[GitHub]']", profile["github_url"], "GitHub")
    fill("input[name='urls[Portfolio]']", profile["website_url"], "Portfolio/Website")

    try:
        page.locator("#resume-upload-input").set_input_files(resume_path, timeout=5000)
        results.append(("Resume", "uploaded"))
    except Exception:
        results.append(("Resume", "not found on this form"))

    results.append(("Screening questions (cards)", "left for you to fill manually"))
    return results
