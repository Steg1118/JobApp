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

# Substring to match in an <iframe src="..."> for each platform -- many companies
# embed the actual ATS form in an iframe on their own custom career-page domain
# (e.g. careers.roblox.com embeds job-boards.greenhouse.io/embed/job_app) instead
# of hosting the form directly, unlike a direct boards.greenhouse.io/jobs.lever.co
# URL where the form IS the top-level page.
_IFRAME_HOST = {
    "greenhouse": "greenhouse.io",
    "lever": "lever.co",
    "ashby": "ashbyhq.com",
}

# A selector that's present when the real form is already on the top-level page --
# checked first so direct boards.greenhouse.io/jobs.lever.co/jobs.ashbyhq.com URLs
# (where the form is right there, no click needed) are left alone entirely.
_DIRECT_FORM_MARKER = {
    "greenhouse": "#first_name",
    "lever": "input[name='name']",
    "ashby": "#_systemfield_name",
}


def _apply_url(source: str, posting_url: str) -> str:
    if source == "lever" and not posting_url.rstrip("/").endswith("/apply"):
        return posting_url.rstrip("/") + "/apply"
    return posting_url


def _resolve_fill_target(page, source: str):
    """Returns the Page or FrameLocator that actually holds the form fields."""
    marker = _DIRECT_FORM_MARKER.get(source)
    if marker and page.query_selector(marker):
        return page  # form is already on the top-level page, nothing else to do

    try:
        page.get_by_role("button", name=re.compile("apply", re.IGNORECASE)).first.click(timeout=5000)
        page.wait_for_timeout(1500)
    except Exception:
        pass  # no such button -- the form may just need more time to load

    host = _IFRAME_HOST.get(source)
    if host:
        iframe_selector = f"iframe[src*='{host}']"
        if page.query_selector(iframe_selector):
            return page.frame_locator(iframe_selector)
    return page


def review_and_fill(source: str, posting_url: str, profile: dict, resume_path: str) -> None:
    filler = FORM_FILLERS.get(source)
    if filler is None:
        raise ValueError(f"No form filler for source '{source}'")

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=False)
        page = browser.new_page()
        page.goto(_apply_url(source, posting_url), timeout=30000, wait_until="networkidle")

        target = _resolve_fill_target(page, source)
        results = filler(target, profile, resume_path)

        print()
        print("=== Form fill results ===")
        for field, status in results:
            print(f"  {field}: {status}")
        print()
        print("Browser is open for you to review, complete the remaining fields, and submit.")
        input("Press Enter here once you're done (this closes the browser -- it will NOT submit for you)...")

        browser.close()
