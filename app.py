"""Local web UI for the JobApp pipeline. Run with: streamlit run app.py

Wraps the same functions main.py's CLI uses -- no separate logic, just a
browser front-end over pull/filter/log, tailor, and queue/review.
"""
from __future__ import annotations

import base64
import subprocess
import sys
from pathlib import Path

import streamlit as st

from filters.filter_engine import apply_filters, load_settings
from main import DESCRIPTION_FETCHERS, TAILORED_DIR, load_company_list, pull_all_postings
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
        f'<iframe src="data:application/pdf;base64,{b64}" width="100%" height="900" '
        f'style="border: 1px solid #444;"></iframe>',
        unsafe_allow_html=True,
    )


def posting_label(row: dict) -> str:
    return f"[{row['status']}] {row['company']} — {row['title']} ({row['location']})"


tab_find, tab_log, tab_tailor, tab_submit = st.tabs(
    ["Find Postings", "Tracker Log", "Tailor & Review", "Submit"]
)

with tab_find:
    st.subheader("Pull, filter, and log matching postings")
    include_gh_tracker = st.checkbox("Also pull from the New-Grad-2027 GitHub tracker", value=False)

    if st.button("Pull & Filter Now", type="primary"):
        settings = load_settings()
        company_list = load_company_list()

        with st.spinner("Pulling postings from all configured sources..."):
            postings = pull_all_postings(company_list, include_github_tracker=include_gh_tracker)

        filtered = apply_filters(postings, settings)
        seen = application_log.load_seen_urls()
        new = [p for p in filtered if p["url"] not in seen]

        cap = settings["application_behavior"]["daily_application_cap"]
        to_log, over_cap = new[:cap], new[cap:]

        application_log.append(to_log, status="found")
        if over_cap:
            application_log.append(over_cap, status="skipped_cap")

        col1, col2, col3, col4 = st.columns(4)
        col1.metric("Postings pulled", len(postings))
        col2.metric("Matched filters", len(filtered))
        col3.metric("New (logged)", len(to_log))
        col4.metric("Skipped (over cap)", len(over_cap))

        if to_log:
            st.dataframe(
                [{k: p[k] for k in ["source", "company", "title", "location", "url"]} for p in to_log],
                width="stretch",
            )
        else:
            st.info("No new matching postings this run.")

with tab_log:
    st.subheader("Full tracker log")
    rows = application_log.load_all()
    counts = application_log.status_counts()

    if counts:
        cols = st.columns(len(counts))
        for col, (status, count) in zip(cols, counts.items()):
            col.metric(status, count)

    status_filter = st.multiselect("Filter by status", options=sorted(counts.keys()), default=[])
    display_rows = [r for r in rows if not status_filter or r["status"] in status_filter]
    st.caption(f"{len(display_rows)} of {len(rows)} rows shown")
    st.dataframe(display_rows, width="stretch")

with tab_tailor:
    st.subheader("Tailor a resume to a specific posting")
    rows = application_log.load_all()

    if not rows:
        st.info("No postings logged yet -- use the Find Postings tab first.")
    else:
        selected_label = st.selectbox(
            "Posting", options=[posting_label(r) for r in rows], key="tailor_select"
        )
        row = rows[[posting_label(r) for r in rows].index(selected_label)]

        tex_path, pdf_path = tailored_paths(row)
        already_tailored = pdf_path.exists()

        if already_tailored:
            st.success(f"Already tailored: {pdf_path.name}")

        if st.button("Tailor Resume with Claude", type="primary"):
            fetcher = DESCRIPTION_FETCHERS.get(row["source"])
            if fetcher is None:
                st.error(f"No JD fetcher for source '{row['source']}' -- can't auto-fetch the description.")
            else:
                try:
                    with st.spinner("Fetching job description..."):
                        description = fetcher(row["company_slug"], row["id"])
                    with st.spinner("Claude is tailoring the resume..."):
                        tex_source, notes = tailor_resume(row["title"], row["company"], description)
                    with st.spinner("Compiling PDF..."):
                        compile_tex(tex_source, TAILORED_DIR, tex_path.stem)
                    st.session_state["last_tailor_notes"] = notes
                    st.rerun()
                except RuntimeError as e:
                    st.error(str(e))

        if "last_tailor_notes" in st.session_state and already_tailored:
            with st.expander("What Claude changed", expanded=True):
                st.markdown(st.session_state["last_tailor_notes"])

        if already_tailored:
            col_pdf, col_dl = st.columns([4, 1])
            with col_dl:
                st.download_button(
                    "Download PDF", data=pdf_path.read_bytes(), file_name=pdf_path.name, mime="application/pdf"
                )
            show_pdf(pdf_path)

with tab_submit:
    st.subheader("Open a real browser, fill the application, and review before submitting")
    st.caption("This never auto-submits -- you review and click submit yourself in the opened browser.")
    rows = application_log.load_all()

    if not rows:
        st.info("No postings logged yet -- use the Find Postings tab first.")
    else:
        selected_label = st.selectbox(
            "Posting", options=[posting_label(r) for r in rows], key="submit_select"
        )
        row = rows[[posting_label(r) for r in rows].index(selected_label)]

        if row["source"] not in ("greenhouse", "lever", "ashby"):
            st.warning(f"No form-filler for source '{row['source']}' yet.")
        else:
            _, pdf_path = tailored_paths(row)
            profile = load_applicant()
            resume_path = str(pdf_path) if pdf_path.exists() else profile["resume_abs_path"]
            st.write(f"Resume to use: `{resume_path}`" + ("" if pdf_path.exists() else " (base resume -- not tailored yet)"))

            if st.button("Open in Browser", type="primary"):
                subprocess.Popen(
                    [sys.executable, "main.py", "queue", "--url", row["url"]],
                    cwd=PROJECT_ROOT,
                )
                st.info(
                    "A browser window is opening in the background and a terminal prompt is "
                    "waiting for you there -- switch to it once you're done reviewing/submitting."
                )
