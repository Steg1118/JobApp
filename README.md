# JobApp

Automates the grind of finding entry-level SWE postings from Bay Area companies,
filtering them against your preferences, tailoring your resume per posting via
Claude, and filling out (not auto-submitting) applications. See
`job_app_automation_scope.md` for the full design.

## Status

Build order follows the scope doc. **Phases 1-5 are built and working:**

- Sourcing (Greenhouse/Lever/Ashby APIs + GitHub tracker fallback)
- Filtering (location/role/seniority/degree rules)
- Tracking (CSV log, dedup, per-run cap)
- Resume tailoring -- Claude edits `resumes/base_resume.tex` per posting and
  compiles a real tailored PDF via pdflatex (needs `ANTHROPIC_API_KEY` and a
  LaTeX install -- see Setup)
- Submission, review-queue mode -- Playwright fills the unambiguous personal-info
  fields (name/email/phone/location/resume/LinkedIn/GitHub/website) on a real,
  visible browser window, then pauses for you to answer screening/EEO/custom
  questions and click submit yourself. **It never auto-submits.**

**Phase 6 (auto-submit) is intentionally not built.** Per the scope doc, that's
a later step, only after you've manually verified several review-queue runs.

## Setup

```
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
playwright install chromium
```

Resume tailoring also needs:
- A [MiKTeX](https://miktex.org/) (or other) LaTeX install, with `pdflatex` on PATH
- `ANTHROPIC_API_KEY` set in `.env` (copy `.env.example`) -- get a key at
  https://console.anthropic.com/settings/keys

## Usage

### Web UI (recommended)

```
streamlit run app.py
```

Opens a local browser dashboard with four tabs: **Find Postings** (pull/filter/log,
with a results table), **Tracker Log** (the full CSV, filterable by status),
**Tailor & Review** (pick a posting, tailor with one click, preview the compiled
PDF inline, download it), and **Submit** (opens the review-queue browser for a
selected posting -- runs `main.py queue` under the hood, since that step needs
its own terminal for the manual-review pause).

### CLI

```
python main.py run                          # pull, filter, log matches
python main.py run --with-github-tracker     # also pull from the New-Grad-2027 tracker
python main.py verify-companies              # check company_list.yaml slugs still resolve
python main.py tailor --url <posting_url>    # Claude tailors resumes/base_resume.tex, compiles a PDF
python main.py queue --url <posting_url>     # opens a real browser, fills the form, pauses for you to submit
```

`queue` uses the tailored PDF for that posting if one exists (run `tailor`
first), otherwise falls back to `resumes/base_resume.pdf`.

Every `run` prints a summary: how many postings were pulled, how many matched
your filters, how many were new, and how many got logged vs. skipped for
hitting `daily_application_cap`. Full history lives in `data/application_log.csv`.

## Configuration

- `sources/company_list.yaml` — which companies to pull from, by ATS platform
- `filters/settings.yaml` — your location/role/degree/comp preferences and
  `application_behavior.mode` (currently only `queue` is implemented)
- `submit/applicant.yaml` — your name/email/phone/location/LinkedIn/GitHub/website,
  used to fill application forms. Screening/EEO/work-authorization questions are
  deliberately left for you to answer by hand in the review-queue browser window.
- `resumes/base_resume.tex` — source of truth for tailoring. Edit this (not the
  `.pdf`, which is just the compiled output) if you want to change your resume content.

## Notes

- Unity Technologies and Uber aren't on Greenhouse/Lever/Ashby under any slug
  guess tried so far -- see the comment in `company_list.yaml`.
- Compensation filtering mostly no-ops today: Greenhouse/Lever/Ashby list
  endpoints rarely expose structured pay data.
- Form-fill selectors were verified against live postings on 2026-08-21 for all
  three platforms, but ATS templates do change and vary slightly per company --
  `queue` mode's whole design is to catch anything a selector misses, since you
  review before submitting either way.
