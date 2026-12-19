# JobApp

Finds entry-level SWE postings -- game studios and general tech, Bay Area and
beyond -- filters them against your preferences, and gives you a checklist/
tracker to work through and apply to manually. No AI, no API key -- just
sourcing, filtering, and tracking, plus an optional browser-prefill step. See
`job_app_automation_scope.md` for the original design (resume tailoring and
full automation are intentionally not built -- this ended up simpler than
that on purpose).

## Status

- Sourcing -- Greenhouse/Lever/Ashby APIs (62 companies as of 2026-08-31,
  fetched in parallel) + NVIDIA and Intel via their public Workday search API
  + GitHub tracker fallback, each tagged `gaming` or `non_gaming`. Companies
  on Workday without a config here, or on a fully custom ATS (Google, Valve,
  etc.), aren't auto-scraped -- add their postings by hand from the
  checklist's "Add a listing manually" form.
- Filtering -- role/seniority/degree/start-date rules; location is not a
  filter (target companies span the whole US and beyond) but each posting is
  bucketed by straight-line distance from home for the checklist's filter
- Tracking -- CSV log, dedup by URL, timestamped so it's obvious what's new
  since your last pull, per-listing status (not applied / applied / no
  response) and application deadline (filled in by hand -- no ATS API
  exposes one), delete
- Tiers -- a visual-only "Tier 1/2/3" badge per listing (dream fit / solid
  fit / volume play) so you know how much effort an application deserves.
  Configured in `filters/settings.yaml`, doesn't filter or sort anything.
- Distance from home -- each posting is tagged Near home / Bay Area / NorCal
  / California / West Coast / Regional US / Far / Remote / Unspecified,
  computed from the location text against a small city lookup table (see
  `home` and `CITY_COORDS` in `filters/filter_engine.py`). Filterable in the
  checklist; not a hard gate.
- Optional prefill -- Playwright opens a real, visible browser and fills the
  unambiguous personal-info fields (name/email/phone/location/resume/LinkedIn/
  GitHub/website), then pauses for you to answer screening/EEO/custom
  questions and click submit yourself. **It never auto-submits, and it's
  plain browser automation -- no AI involved.**

## Setup

```
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
playwright install chromium
```

## Usage

### Web UI (recommended)

```
streamlit run app.py
```

Pull & filter postings, then work the checklist: each row shows the company,
title, tier badge, start date, application deadline (editable -- type it in
once you see it on the posting), location and distance from home, category,
and when it was logged, with a link to open it yourself, a status dropdown
(Not applied / Applied / No response), a Remove button, and an optional
"Open & prefill" button for postings on a known platform. Filter the list by
status, category, or distance from home at the top, or check "Sort: nearest
deadline first" to work through the ones closing soonest.

### CLI

```
python main.py run                          # pull, filter, log matches
python main.py run --with-github-tracker     # also pull from the New-Grad-2027 tracker
python main.py verify-companies              # check company_list.yaml slugs still resolve
python main.py queue --url <posting_url>     # opens a real browser, fills the form, pauses for you to submit
```

Every `run` prints a summary: how many postings were pulled, how many matched
your filters, how many were new, and how many got logged vs. skipped for
hitting `daily_application_cap`. Full history lives in `data/application_log.csv`.

## Configuration

- `sources/company_list.yaml` — which companies to pull from, by ATS platform,
  each tagged `gaming` or `non_gaming`
- `filters/settings.yaml` — your role/degree/comp/start-date preferences,
  your home location (used for the distance filter), and company tiers
- `submit/applicant.yaml` — copy from `submit/applicant.example.yaml` (git-ignored); your name/email/phone/location/LinkedIn/GitHub/website,
  used to fill application forms. Screening/EEO/work-authorization questions are
  deliberately left for you to answer by hand in the prefill browser window.
- `resumes/base_resume.pdf` — the resume used for every prefilled application
  (git-ignored; add your own).

## Notes

- Checked but not on Greenhouse/Lever/Ashby under any slug guess tried (likely
  Workday or a fully custom/internal ATS): Valve, Mojang, Obsidian, Sega,
  Unity, Uber, Google, Meta, Amazon, Microsoft, Apple. NVIDIA and Intel are
  also on Workday but are sourced anyway via `sources/workday.py` (see
  `company_list.yaml`'s `workday:` section) -- any other Workday-hosted
  company can be added the same way if you find its tenant/host/site. Fully
  custom ATSes will only show up via the GitHub-tracker fallback source, or
  you can add a listing by hand with "Add a listing manually".
- Compensation filtering mostly no-ops today: Greenhouse/Lever/Ashby list
  endpoints rarely expose structured pay data.
- Application deadlines aren't exposed by any source checked so far --
  Greenhouse's `application_deadline` field is null on every posting checked
  (7 boards, thousands of jobs), Workday's job-detail API has no deadline
  field at all, and free-text scans of hundreds of descriptions turned up
  zero genuine mentions (just false positives like "meet deadlines" as a
  soft-skill requirement). Most entry-level SWE postings are rolling/until
  filled, not deadline-bound. So `deadline` is filled in by hand per listing
  once you see one on the actual posting page.
- Form-fill selectors were verified against live postings on 2026-08-21 for all
  three platforms, but ATS templates do change and vary slightly per company --
  `queue` mode's whole design is to catch anything a selector misses, since you
  review before submitting either way.
