"""CLI entry point.

Phase 1-3 (built): python main.py run
    Pulls postings from every company in sources/company_list.yaml, applies
    filters/settings.yaml, de-dupes against the tracker log, caps to
    daily_application_cap, and logs the survivors as status "found".
    Nothing is applied to yet -- resume tailoring (Phase 4) and form
    submission (Phase 5-6) aren't built. This just tells you what *would*
    get applied to, per the doc's build order.

Phase 4-6 (not yet built): resume tailoring + form-fill + auto-submit.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import yaml

from filters.filter_engine import apply_filters, load_settings
from sources import ashby, github_tracker, greenhouse, lever
from tracker import application_log

COMPANY_LIST_PATH = Path(__file__).parent / "sources" / "company_list.yaml"


def load_company_list(path: Path = COMPANY_LIST_PATH) -> dict:
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


def pull_all_postings(company_list: dict, include_github_tracker: bool) -> list[dict]:
    postings: list[dict] = []

    for slug in company_list.get("greenhouse", []):
        try:
            postings.extend(greenhouse.fetch_postings(slug))
        except Exception as e:
            print(f"  [warn] greenhouse/{slug} failed: {e}", file=sys.stderr)

    for slug in company_list.get("lever", []):
        try:
            postings.extend(lever.fetch_postings(slug))
        except Exception as e:
            print(f"  [warn] lever/{slug} failed: {e}", file=sys.stderr)

    for slug in company_list.get("ashby", []):
        try:
            postings.extend(ashby.fetch_postings(slug))
        except Exception as e:
            print(f"  [warn] ashby/{slug} failed: {e}", file=sys.stderr)

    if include_github_tracker:
        try:
            postings.extend(github_tracker.fetch_postings())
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


def cmd_verify_companies(args: argparse.Namespace) -> None:
    company_list = load_company_list()
    modules = {"greenhouse": greenhouse, "lever": lever, "ashby": ashby}
    all_ok = True
    for platform, slugs in company_list.items():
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

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
