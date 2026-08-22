# JobApp

Automates the grind of finding entry-level SWE postings from Bay Area companies,
filtering them against your preferences, and (eventually) tailoring your resume
and filling out applications. See `job_app_automation_scope.md` for the full design.

## Status

Build order follows the scope doc: **Phase 1-3 are built and working.** Phases 4-6
(resume tailoring via Claude API, Playwright form-fill, auto-submit) are stubbed
out in `tailor/` and `submit/` but not implemented yet.

## Setup

```
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
```

## Usage

```
python main.py run                      # pull, filter, log matches
python main.py run --with-github-tracker # also pull from the New-Grad-2027 tracker
python main.py verify-companies          # check company_list.yaml slugs still resolve
```

Every run prints a summary: how many postings were pulled, how many matched your
filters, how many were new, and how many got logged vs. skipped for hitting
`daily_application_cap`. Full history lives in `data/application_log.csv`.

## Configuration

- `sources/company_list.yaml` — which companies to pull from, by ATS platform
- `filters/settings.yaml` — your location/role/degree/comp preferences and
  `application_behavior.mode` (`queue` = review before submit, the safe default;
  `auto` = submit directly, only once Phase 5-6 are built and you trust the pipeline)

## Notes

- Unity Technologies and Uber aren't on Greenhouse/Lever/Ashby under any slug
  guess tried so far -- see the comment in `company_list.yaml`.
- Compensation filtering mostly no-ops today: Greenhouse/Lever/Ashby list
  endpoints rarely expose structured pay data.
