"""CLI entry point.

python main.py run              -- pull, filter, dedupe, cap, log matching postings (Phase 1-3)
python main.py tailor --url ... -- Claude edits base_resume.tex for one posting, compiles a PDF (Phase 4)
python main.py queue --url ...  -- opens a real browser, fills the form, pauses for you to submit (Phase 5)

Phase 6 (auto-submit) is intentionally not built -- per the scope doc, that's a
later step, only after several review-queue runs have been manually verified.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import yaml

# Windows consoles default to a codepage (e.g. cp1252) that can't encode
# everything Claude or a job posting might return (arrows, smart quotes, etc.);
# without this, printing that text crashes instead of just displaying oddly.
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

from filters.filter_engine import apply_filters, load_settings
from sources import ashby, github_tracker, greenhouse, lever
from sources.detect import detect_platform
from submit._profile import load_applicant
from submit.review_queue import review_and_fill
from tailor.resume_tailor import compile_tex, tailor_resume
from tracker import application_log

COMPANY_LIST_PATH = Path(__file__).parent / "sources" / "company_list.yaml"
TAILORED_DIR = Path(__file__).parent / "data" / "tailored"

DESCRIPTION_FETCHERS = {
    "greenhouse": greenhouse.fetch_description,
    "lever": lever.fetch_description,
    "ashby": ashby.fetch_description,
}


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


def resolve_ats(row: dict) -> tuple[str, str, str] | None:
    """Returns (platform, company_slug, job_id) for a logged posting.

    Rows sourced directly from greenhouse/lever/ashby already have this. Rows
    from github_tracker (or any other fallback source) often still link to a
    Greenhouse/Lever/Ashby page -- detect that from the URL so tailoring and
    submission work on those too, instead of being stuck with no form-filler.
    """
    if row["source"] in DESCRIPTION_FETCHERS:
        return row["source"], row["company_slug"], row["id"]
    return detect_platform(row["url"])


def _fetch_description(row: dict, description_file: str | None) -> str:
    if description_file:
        return Path(description_file).read_text(encoding="utf-8")
    ats = resolve_ats(row)
    if ats is None:
        print(
            f"Can't auto-fetch a JD for this posting (source '{row['source']}', URL doesn't "
            f"match a known ATS) -- pass --description-file with the JD text pasted in manually.",
            file=sys.stderr,
        )
        sys.exit(1)
    platform, company_slug, job_id = ats
    print(f"Fetching full job description from {platform}/{company_slug}...")
    return DESCRIPTION_FETCHERS[platform](company_slug, job_id)


def cmd_tailor(args: argparse.Namespace) -> None:
    row = application_log.find_by_url(args.url)
    if row is None:
        print(f"No logged posting matches that URL. Run `python main.py run` first, or check the URL.", file=sys.stderr)
        sys.exit(1)

    description = _fetch_description(row, args.description_file)

    print(f"Tailoring resume for {row['company']}: {row['title']}...")
    tex_source, notes = tailor_resume(row["title"], row["company"], description)

    safe_company = "".join(c if c.isalnum() else "_" for c in row["company"])
    basename = f"{safe_company}_{row['id']}"

    print("Compiling tailored PDF...")
    try:
        pdf_path = compile_tex(tex_source, TAILORED_DIR, basename)
        print(f"  PDF: {pdf_path}")
    except RuntimeError as e:
        print(f"  [warn] compile failed, .tex is still saved for manual fixing:\n{e}", file=sys.stderr)

    print()
    print("=== What changed ===")
    print(notes)
    print()
    print(f"Tex source: {TAILORED_DIR / f'{basename}.tex'}")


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

    safe_company = "".join(c if c.isalnum() else "_" for c in row["company"])
    tailored_pdf = TAILORED_DIR / f"{safe_company}_{row['id']}.pdf"

    profile = load_applicant()
    resume_path = str(tailored_pdf) if tailored_pdf.exists() else profile["resume_abs_path"]
    print(f"Using resume: {resume_path}")
    if resume_path == profile["resume_abs_path"]:
        print("  (no tailored version found -- run `python main.py tailor --url ...` first for a JD-tailored resume)")

    print(f"Opening {platform} application for {row['company']}: {row['title']}...")
    review_and_fill(platform, row["url"], profile, resume_path)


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

    tailor_parser = subparsers.add_parser(
        "tailor", help="Claude edits base_resume.tex for one logged posting and compiles a tailored PDF"
    )
    tailor_parser.add_argument("--url", required=True, help="Posting URL, as logged by `run`")
    tailor_parser.add_argument(
        "--description-file",
        help="Path to a text file with the JD, for sources without an auto-fetcher (e.g. github_tracker)",
    )
    tailor_parser.set_defaults(func=cmd_tailor)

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
