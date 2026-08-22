# Job Application Automation — Project Scope

## Goal
Build a Python tool that pulls entry-level Software Engineering job postings from Bay Area / Silicon Valley companies, filters them against your preferences (location, role focus, comp floor, degree requirements), tailors your resume per posting using the Claude API, and either auto-fills/submits applications on Greenhouse/Lever/Ashby ATS platforms or queues them for a quick manual review-and-click.

## Why Python
Best fit here — mature libraries for HTTP requests (`requests`/`httpx`), browser automation (`playwright`), PDF/docx handling (`python-docx`, `pypdf`), and it's what you already use in Claude Code. No reason to reach for anything else.

---

## Architecture

```
┌─────────────────┐
│ 1. Job Sourcing │  Pull postings from Greenhouse/Lever/Ashby job board APIs
└────────┬─────────┘  + optionally scrape GitHub new-grad tracker repos
         │
┌────────▼─────────┐
│ 2. Filter Engine │  Apply settings.yaml rules (location, role, comp, degree)
└────────┬─────────┘
         │
┌────────▼─────────┐
│ 3. Resume Tailor │  Claude API: rewrite bullets/keywords per JD
└────────┬─────────┘
         │
┌────────▼─────────┐
│ 4. Submission    │  Playwright form-fill (Greenhouse/Lever/Ashby only)
│    Engine        │  OR queue-for-review mode (safer default)
└────────┬─────────┘
         │
┌────────▼─────────┐
│ 5. Tracker       │  Log every application → .docx or .csv (status, date, link)
└──────────────────┘
```

---

## Module Breakdown

### `sources/`
- `greenhouse.py` — hits `https://api.greenhouse.io/v1/boards/{company}/jobs` (public, no auth needed) for each target company
- `lever.py` — hits `https://api.lever.co/v0/postings/{company}` (public JSON)
- `ashby.py` — hits Ashby's public job board API per org slug
- `github_tracker.py` — parses `vanshb03/New-Grad-2027` README table as a fallback/supplement source
- `company_list.yaml` — the list of target company slugs to poll (Roblox, Natera, Twitch, Uber, Figma, etc. — expand over time)

### `filters/`
- `settings.yaml` — your preference config (see below)
- `filter_engine.py` — applies rules: location match, title keyword match, comp floor (if listed), excludes "Masters required" / "PhD required" titles, excludes non-target locations

### `tailor/`
- `resume_tailor.py` — sends job description + your base resume (LaTeX or plain text) to Claude API, gets back tailored bullet suggestions and keyword adjustments
- `base_resume.tex` — your current Overleaf resume as the source of truth

### `submit/`
- `greenhouse_form.py` / `lever_form.py` / `ashby_form.py` — Playwright scripts that fill name/email/school/grad-date/resume-upload/screening questions per platform
- `review_queue.py` — default-safe mode: instead of auto-clicking submit, opens each filled form in a visible browser window for you to review and manually hit submit

### `tracker/`
- `application_log.py` — appends each attempt to a table (company, role, location, date applied, source URL, status) — can output to the same .docx format you're already using for other tracking, or a simple CSV/SQLite for querying later

### `main.py`
- CLI entry point: `python main.py run --mode=queue` or `--mode=auto`
- `--mode=queue` (default, recommended): fills forms but stops before submit
- `--mode=auto`: fully submits — use only once you trust the pipeline

---

## Settings / Filter Preferences (`settings.yaml`)

```yaml
location:
  include:
    - "San Francisco, CA"
    - "South San Francisco, CA"
    - "San Mateo, CA"
    - "Santa Clara, CA"
    - "San Jose, CA"
    - "Mountain View, CA"
    - "Sunnyvale, CA"
    - "Palo Alto, CA"
    - "Redwood City, CA"
    - "Remote"          # set to false if you don't want remote-only roles
  radius_miles: 40        # optional, if using geocoding instead of exact-match strings
  exclude:
    - "Austin, TX"
    - "Seattle, WA"       # example — adjust as needed

role_focus:
  include_keywords:
    - "software engineer"
    - "swe"
    - "backend"
    - "full stack"
    - "game"              # catches game-dev-specific roles like Roblox/Unity postings
    - "unity"
  exclude_keywords:
    - "sales engineer"
    - "field engineer"
    - "hardware"
    - "electrical"

degree_requirements:
  exclude_masters_only: true
  exclude_phd_only: true
  min_experience_years: 0
  max_experience_years: 1    # lets in "1 year + bachelor's" roles like Roblox's

compensation:
  min_hourly_equiv: 40       # filters postings that list comp; skip if unlisted
  currency: USD

companies:
  priority:                  # always check these first, regardless of source
    - roblox
    - natera
    - unity
    - twitch
    - figma
  target_list_file: "sources/company_list.yaml"

application_behavior:
  mode: "queue"               # "queue" (review before submit) or "auto"
  daily_application_cap: 25    # throttle to avoid look-like-spam patterns
  cover_letter: false          # most Greenhouse/Lever/Ashby postings don't need one
```

---

## Data Flow Per Run
1. Pull fresh postings from all configured sources (Greenhouse/Lever/Ashby APIs + GitHub tracker fallback)
2. De-duplicate against `application_log` (never apply twice to the same posting)
3. Apply `settings.yaml` filters
4. For each surviving posting: tailor resume bullets via Claude API
5. Fill out the application form (Playwright)
6. If `mode: queue` → pause for your review; if `mode: auto` → submit directly
7. Log result to tracker

---

## Build Order (Suggested)
1. **Sourcing first** — get Greenhouse/Lever/Ashby API pulls working and confirm you can retrieve real postings for a handful of target companies
2. **Filter engine** — wire up `settings.yaml` and confirm the filtered list looks right before touching any browser automation
3. **Tracker** — simple CSV logging so you can see what *would* get applied to
4. **Resume tailoring** — Claude API integration, test on a few sample JDs
5. **Submission (queue mode only)** — Playwright form-fill, but stop short of auto-submit until you've manually verified several runs
6. **Auto-submit** — only after you trust steps 1–5 completely

---

## Open Questions / Decisions Needed
- Do you want a single `base_resume.tex` or multiple resume variants (e.g., one game-dev-leaning, one general SWE-leaning) that get selected per posting based on role_focus match?
- Should the daily cap be per-run or a rolling 24-hour limit?
- Do you want Slack/email/text notification when a new matching posting is found, even before the form-fill step?

---

## Non-Goals (for now)
- LinkedIn Easy Apply automation — actively detected/banned, not worth the account risk
- Indeed automation — same issue, lower quality postings anyway
- Workday form automation — too inconsistent across companies to script reliably in v1; handle Workday postings manually
