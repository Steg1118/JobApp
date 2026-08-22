"""Fills the unambiguous personal-info fields on a Greenhouse (job-boards.greenhouse.io)
application form. Selectors verified against a live posting (job-boards.greenhouse.io/twitch)
on 2026-08-21.

Deliberately does NOT touch: Country (required combobox), School/Degree/Discipline/dates
(combobox widgets), EEO/demographic fields (gender/ethnicity/veteran/disability), or any
company-specific screening question -- those need a human's actual answer, which is the
whole point of review-queue mode.
"""
from __future__ import annotations

from playwright.sync_api import Page


def fill_form(page: Page, profile: dict, resume_path: str) -> list[tuple[str, str]]:
    """Returns a list of (field, status) -- status is 'filled', 'skipped', or 'not found'."""
    results: list[tuple[str, str]] = []

    def fill(selector: str, value: str, label: str) -> None:
        if not value:
            results.append((label, "skipped (no value in applicant.yaml)"))
            return
        try:
            page.locator(selector).fill(value, timeout=5000)
            results.append((label, "filled"))
        except Exception:
            results.append((label, "not found on this form"))

    fill("#first_name", profile["first_name"], "First name")
    fill("#last_name", profile["last_name"], "Last name")
    fill("#email", profile["email"], "Email")
    fill("#phone", profile["phone"], "Phone")
    fill("#candidate-location", profile["location"], "Location")

    try:
        page.locator("#resume").set_input_files(resume_path, timeout=5000)
        results.append(("Resume", "uploaded"))
    except Exception:
        results.append(("Resume", "not found on this form"))

    for label_text, value, name in [
        ("LinkedIn Profile", profile["linkedin_url"], "LinkedIn"),
        ("Website", profile["website_url"], "Website"),
    ]:
        if not value:
            results.append((name, "skipped (no value in applicant.yaml)"))
            continue
        try:
            page.get_by_label(label_text, exact=False).first.fill(value, timeout=5000)
            results.append((name, "filled"))
        except Exception:
            results.append((name, "not found on this form"))

    results.append(("Country / School / Degree / EEO / screening questions", "left for you to fill manually"))
    return results
