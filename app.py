"""Local web UI for the JobApp pipeline. Run with: streamlit run app.py

One flow: pull postings, then for each one, tailor a resume and submit --
inline, no separate tabs to navigate. Wraps the same functions main.py's
CLI uses, no duplicated logic.
"""
from __future__ import annotations

import base64
import subprocess
import sys
from pathlib import Path

import streamlit as st

from filters.filter_engine import apply_filters, extract_start_signal, load_settings
from main import TAILORED_DIR, load_company_list, pull_all_postings, resolve_ats
from submit._profile import load_applicant
from tailor.resume_tailor import compile_tex, tailor_resume
from tracker import application_log

PROJECT_ROOT = Path(__file__).parent

st.set_page_config(page_title="JobApp", layout="wide")
st.title("JobApp")


def tailored_paths(row: dict) -> tuple[Path, Path]:
    safe_company = "".join(c if c.isalnum() else "_" for c in row["company"])
    basename = f"{safe_company}_{row['id']}"
    return TAILORED_DIR / f"{basename}.tex", TAILORED_DIR / f"{basename}.pdf"


def show_pdf(pdf_path: Path) -> None:
    b64 = base64.b64encode(pdf_path.read_bytes()).decode()
    st.markdown(
        f'<iframe src="data:application/pdf;base64,{b64}" width="100%" height="700" '
        f'style="border: 1px solid #444;"></iframe>',
        unsafe_allow_html=True,
    )


def do_tailor(row: dict) -> str | None:
    """Tailors one posting's resume. Returns an error message, or None on success."""
    from main import DESCRIPTION_FETCHERS

    ats = resolve_ats(row)
    if ats is None:
        return f"No JD fetcher available -- source '{row['source']}' and the URL don't match a known ATS."
    platform, company_slug, job_id = ats
    try:
        description = DESCRIPTION_FETCHERS[platform](company_slug, job_id)
        tex_source, notes = tailor_resume(row["title"], row["company"], description)
        tex_path, _ = tailored_paths(row)
        compile_tex(tex_source, TAILORED_DIR, tex_path.stem)
        st.session_state[f"notes_{row['id']}"] = notes
        return None
    except Exception as e:
        return str(e)


# --- Top bar: pull + bulk tailor -------------------------------------------------

col_pull, col_bulk = st.columns([1, 1])

with col_pull:
    include_gh_tracker = st.checkbox("Also pull from the New-Grad-2027 GitHub tracker", value=False)
    if st.button("Pull & Filter Now", type="primary"):
        settings = load_settings()
        company_list = load_company_list()

        with st.spinner("Pulling and filtering postings..."):
            postings = pull_all_postings(company_list, include_github_tracker=include_gh_tracker)
            filtered = apply_filters(postings, settings)
            seen = application_log.load_seen_urls()
            new = [p for p in filtered if p["url"] not in seen]
            cap = settings["application_behavior"]["daily_application_cap"]
            to_log, over_cap = new[:cap], new[cap:]
            application_log.append(to_log, status="found")
            if over_cap:
                application_log.append(over_cap, status="skipped_cap")

        st.success(f"Pulled {len(postings)}, matched {len(filtered)}, logged {len(to_log)} new.")
        st.rerun()

all_rows = application_log.load_all()
untailored = [r for r in all_rows if not tailored_paths(r)[1].exists()]

with col_bulk:
    st.write("")  # vertical alignment spacer
    if untailored:
        st.caption(f"~${len(untailored) * 0.05:.2f} estimated API cost")
        if st.button(f"Tailor All Untailored ({len(untailored)})"):
            progress = st.progress(0.0, text="Starting...")
            errors = []
            for i, row in enumerate(untailored):
                progress.progress((i) / len(untailored), text=f"Tailoring {row['company']}: {row['title']}...")
                err = do_tailor(row)
                if err:
                    errors.append(f"{row['company']} - {row['title']}: {err}")
            progress.progress(1.0, text="Done")
            if errors:
                st.error("Some failed:\n" + "\n".join(errors))
            st.rerun()
    else:
        st.caption("Everything logged is already tailored.")

st.divider()

# --- Postings list -----------------------------------------------------------

status_options = sorted({r["status"] for r in all_rows})
status_filter = st.multiselect("Filter by status", options=status_options, default=[])
display_rows = [r for r in all_rows if not status_filter or r["status"] in status_filter]
st.caption(f"{len(display_rows)} of {len(all_rows)} postings")

if not display_rows:
    st.info("No postings logged yet -- pull and filter first.")

for row in display_rows:
    tex_path, pdf_path = tailored_paths(row)
    is_tailored = pdf_path.exists()

    with st.container(border=True):
        c_info, c_tailor, c_submit = st.columns([5, 2, 2])

        with c_info:
            st.markdown(f"**{row['company']}** — {row['title']}")
            start = extract_start_signal(row["title"])
            start_bit = f" · Starts: {start}" if start else ""
            st.caption(f"{row['location']} · {row['source']} · {row['status']}{start_bit}")
            st.markdown(f"[posting link]({row['url']})")

        with c_tailor:
            if is_tailored:
                st.success("Resume tailored")
                if st.button("View resume", key=f"view_{row['id']}"):
                    st.session_state[f"show_pdf_{row['id']}"] = not st.session_state.get(f"show_pdf_{row['id']}", False)
            else:
                if st.button("Tailor resume", key=f"tailor_{row['id']}"):
                    with st.spinner("Tailoring with Claude..."):
                        err = do_tailor(row)
                    if err:
                        st.error(err)
                    else:
                        st.rerun()

        with c_submit:
            if resolve_ats(row) is None:
                st.caption("No form-filler -- apply manually")
            elif st.button("Submit", key=f"submit_{row['id']}"):
                subprocess.Popen(
                    [sys.executable, "main.py", "queue", "--url", row["url"]],
                    cwd=PROJECT_ROOT,
                    creationflags=subprocess.CREATE_NEW_CONSOLE,
                )
                st.info("Opened in a new window -- review and submit there (never auto-submits).")

        if is_tailored and st.session_state.get(f"show_pdf_{row['id']}"):
            notes = st.session_state.get(f"notes_{row['id']}")
            if notes:
                with st.expander("What Claude changed", expanded=False):
                    st.markdown(notes)
            show_pdf(pdf_path)
            st.download_button(
                "Download PDF", data=pdf_path.read_bytes(), file_name=pdf_path.name,
                mime="application/pdf", key=f"dl_{row['id']}",
            )

with st.expander("Full raw log (data/application_log.csv)"):
    st.dataframe(all_rows, width="stretch")
