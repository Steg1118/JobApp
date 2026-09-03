"""CLI entry point.

python main.py run              -- pull, filter, dedupe, cap, log matching postings
python main.py queue --url ...  -- opens a real browser, fills the form, pauses for you to submit

No AI/API key involved -- form-fill is plain Playwright against your
submit/applicant.yaml, and you review/submit every application yourself.
"""
from __future__ import annotations

import argparse
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import yaml

# Windows consoles default to a codepage (e.g. cp1252) that can't encode
# everything a job posting might return (arrows, smart quotes, etc.); without
# this, printing that text crashes instead of just displaying oddly.
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

from filters.filter_engine import apply_filters, load_settings
from sources import ashby, github_tracker, greenhouse, lever, workday
from sources.detect import detect_platform
from submit._profile import load_applicant
from submit.review_queue import review_and_fill
from tracker import application_log

COMPANY_LIST_PATH = Path(__file__).parent / "sources" / "company_list.yaml"

# Platforms with a form-filler in submit/. Rows sourced directly from
# greenhouse/lever/ashby already know their platform; rows from other sources
# (e.g. github_tracker) often still link to one of these -- detect that from
# the URL so they're submittable too, instead of stuck with "apply manually".
KNOWN_PLATFORMS = {"greenhouse", "lever", "ashby"}


def load_company_list(path: Path = COMPANY_LIST_PATH) -> dict:
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


_PLATFORM_MODULES = {"greenhouse": greenhouse, "lever": lever, "ashby": ashby}


def _fetch_one(platform: str, slug: str, category: str) -> list[dict]:
    try:
        jobs = _PLATFORM_MODULES[platform].fetch_postings(slug)
    except Exception as e:
        print(f"  [warn] {platform}/{slug} failed: {e}", file=sys.stderr)
        return []
    for job in jobs:
        job["category"] = category
    return jobs


def _fetch_one_workday(slug: str, config: dict) -> list[dict]:
    try:
        jobs = workday.fetch_postings(config)
    except Exception as e:
        print(f"  [warn] workday/{slug} failed: {e}", file=sys.stderr)
        return []
    for job in jobs:
        job["category"] = config.get("category", "unknown")
    return jobs


def pull_all_postings(company_list: dict, include_github_tracker: bool) -> list[dict]:
    """Fetches every configured company board in parallel -- with dozens of
    companies now in company_list.yaml, doing this sequentially would make
    every 'Pull & Filter Now' click take a minute or more.
    """
    jobs = [
        (platform, slug, category)
        for platform in _PLATFORM_MODULES
        for slug, category in company_list.get(platform, {}).items()
    ]
    workday_jobs = list(company_list.get("workday", {}).items())

    postings: list[dict] = []
    with ThreadPoolExecutor(max_workers=20) as ex:
        futures = [ex.submit(_fetch_one, platform, slug, category) for platform, slug, category in jobs]
        workday_futures = [ex.submit(_fetch_one_workday, slug, config) for slug, config in workday_jobs]
        if include_github_tracker:
            gh_tracker_future = ex.submit(github_tracker.fetch_postings)
        else:
            gh_tracker_future = None

        for f in futures:
            postings.extend(f.result())
        for f in workday_futures:
            postings.extend(f.result())

        if gh_tracker_future is not None:
            try:
                tracker_postings = gh_tracker_future.result()
                for p in tracker_postings:
                    p["category"] = "unknown"
                postings.extend(tracker_postings)
            except Exception as e:
                print(f"  [warn] github_tracker failed: {e}", file=sys.stderr)

    return postings


def cmd_run(args: argparse.Namespace) -> None:
    settings = load_settings()
    company_list = load_company_list()

    print("Pulling postings...")
    postings = pull_all_postings(company_list, include_github_tracker=args.with_github_tracker)
    print(f"  {len(postings)} total postings pulled from all sources")

    filtered = apply_filters(postings, settings)
    print(f"  {len(filtered)} match your filters/settings.yaml rules")

    seen = application_log.load_seen_urls()
    new = [p for p in filtered if p["url"] not in seen]
    print(f"  {len(new)} are new (not already in tracker log)")

    cap = settings["application_behavior"]["daily_application_cap"]
    to_log, over_cap = new[:cap], new[cap:]

    application_log.append(to_log, status="found")
    if over_cap:
        application_log.append(over_cap, status="skipped_cap")

    print()
    print(f"=== Run summary ===")
    print(f"  Logged as 'found' this run: {len(to_log)}")
    if over_cap:
        print(f"  Skipped (over daily_application_cap={cap}): {len(over_cap)}")
    print(f"  Mode is '{settings['application_behavior']['mode']}' -- nothing was applied to.")
    print(f"  Log: {application_log.LOG_PATH}")
    print()
    print("Cumulative log status counts:", application_log.status_counts())

    if to_log:
        print()
        print("New matches this run:")
        for p in to_log:
            print(f"  - [{p['source']}] {p['company']}: {p['title']} ({p['location']})")
            print(f"    {p['url']}")


def resolve_ats(row: dict) -> tuple[str, str, str] | None:
    """Returns (platform, company_slug, job_id) for a logged posting, or None
    if it's not on a platform we have a form-filler for."""
    if row["source"] in KNOWN_PLATFORMS:
        return row["source"], row["company_slug"], row["id"]
    return detect_platform(row["url"])


def cmd_queue(args: argparse.Namespace) -> None:
    row = application_log.find_by_url(args.url)
    if row is None:
        print("No logged posting matches that URL. Run `python main.py run` first, or check the URL.", file=sys.stderr)
        sys.exit(1)

    ats = resolve_ats(row)
    if ats is None:
        print(
            f"No form-filler available -- source '{row['source']}' and the posting URL don't "
            f"match a known ATS (Greenhouse/Lever/Ashby). Apply manually: {row['url']}",
            file=sys.stderr,
        )
        sys.exit(1)
    platform, _, _ = ats

    profile = load_applicant()
    resume_path = profile["resume_abs_path"]
    print(f"Using resume: {resume_path}")

    print(f"Opening {platform} application for {row['company']}: {row['title']}...")
    review_and_fill(platform, row["url"], profile, resume_path)


def cmd_verify_companies(args: argparse.Namespace) -> None:
    company_list = load_company_list()
    modules = {"greenhouse": greenhouse, "lever": lever, "ashby": ashby}
    all_ok = True
    for platform, slugs in company_list.items():
        if platform == "workday":
            for slug, config in slugs.items():
                ok = workday.verify_slug(config)
                all_ok = all_ok and ok
                print(f"  [{'OK' if ok else 'FAIL'}] workday/{slug}")
            continue
        if platform not in modules:
            continue
        for slug in slugs:
            ok = modules[platform].verify_slug(slug)
            all_ok = all_ok and ok
            print(f"  [{'OK' if ok else 'FAIL'}] {platform}/{slug}")
    sys.exit(0 if all_ok else 1)


def main() -> None:
    parser = argparse.ArgumentParser(description="Job application automation pipeline")
    subparsers = parser.add_subparsers(dest="command", required=True)

    run_parser = subparsers.add_parser("run", help="Pull, filter, and log matching postings")
    run_parser.add_argument(
        "--with-github-tracker",
        action="store_true",
        help="Also pull from the New-Grad-2027 GitHub tracker README as a fallback source",
    )
    run_parser.set_defaults(func=cmd_run)

    verify_parser = subparsers.add_parser(
        "verify-companies", help="Check that every slug in company_list.yaml still resolves"
    )
    verify_parser.set_defaults(func=cmd_verify_companies)

    queue_parser = subparsers.add_parser(
        "queue",
        help="Open a real browser, fill the application form, and pause for you to review/submit (never auto-submits)",
    )
    queue_parser.add_argument("--url", required=True, help="Posting URL, as logged by `run`")
    queue_parser.set_defaults(func=cmd_queue)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
