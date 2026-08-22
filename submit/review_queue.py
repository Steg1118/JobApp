"""Phase 5, default-safe mode: launches a real (visible) browser, navigates to the
posting's application form, fills the unambiguous personal-info fields, then leaves
the browser open for you to manually complete the rest (screening/EEO/custom questions)
and click submit yourself. This script never clicks submit.
"""
from __future__ import annotations

import re

from playwright.sync_api import sync_playwright

from submit import ashby_form, greenhouse_form, lever_form

FORM_FILLERS = {
    "greenhouse": greenhouse_form.fill_form,
    "lever": lever_form.fill_form,
    "ashby": ashby_form.fill_form,
}


def _apply_url(source: str, posting_url: str) -> str:
    if source == "lever" and not posting_url.rstrip("/").endswith("/apply"):
        return posting_url.rstrip("/") + "/apply"
    return posting_url


def review_and_fill(source: str, posting_url: str, profile: dict, resume_path: str) -> None:
    filler = FORM_FILLERS.get(source)
    if filler is None:
        raise ValueError(f"No form filler for source '{source}'")

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=False)
        page = browser.new_page()
        page.goto(_apply_url(source, posting_url), timeout=30000, wait_until="networkidle")

        if source == "ashby":
            try:
                page.get_by_role("button", name=re.compile("apply", re.IGNORECASE)).first.click(timeout=5000)
                page.wait_for_timeout(1000)
            except Exception:
                pass  # already on the application form, or no such button

        results = filler(page, profile, resume_path)

        print()
        print("=== Form fill results ===")
        for field, status in results:
            print(f"  {field}: {status}")
        print()
        print("Browser is open for you to review, complete the remaining fields, and submit.")
        input("Press Enter here once you're done (this closes the browser -- it will NOT submit for you)...")

        browser.close()
