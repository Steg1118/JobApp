"""Local web UI for the JobApp pipeline. Run with: streamlit run app.py

Pulls and filters postings into a checklist/tracker. You apply manually by
clicking each posting's link; update its status as you go. The "Open &
prefill" button is optional and only opens a real, visible browser with your
name/email/phone/resume/links already filled in via Playwright -- no AI, no
API key, and it never clicks submit for you.
"""
from __future__ import annotations

import subprocess
import sys
from datetime import date, datetime
from pathlib import Path

import streamlit as st

from filters.filter_engine import (
    DISTANCE_TIER_ORDER,
    apply_filters,
    compute_tier,
    extract_distance_info,
    extract_start_signal,
    load_settings,
)
from main import load_company_list, pull_all_postings, resolve_ats
from tracker import application_log

PROJECT_ROOT = Path(__file__).parent

STATUS_TO_LABEL = {
    "found": "Not applied",
    "skipped_cap": "Not applied",
    "applied": "Applied",
    "no_response": "No response",
}
LABEL_TO_STATUS = {"Not applied": "found", "Applied": "applied", "No response": "no_response"}
STATUS_LABELS = ["Not applied", "Applied", "No response"]

TIER_LABEL = {1: "Tier 1 -- dream fit", 2: "Tier 2 -- solid fit", 3: "Tier 3 -- volume play"}
CATEGORY_LABEL = {"gaming": "Gaming", "non_gaming": "Non-gaming", "unknown": "Unknown"}


def _parse_deadline(value: str) -> date | None:
    try:
        return datetime.strptime(value, "%Y-%m-%d").date() if value else None
    except ValueError:
        return None

st.set_page_config(page_title="JobApp", layout="wide")
st.title("JobApp")
st.caption("A checklist and tracker, not an auto-applier -- every application is submitted by you.")

# --- Top bar: pull ------------------------------------------------------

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

    st.success(f"Pulled {len(postings)}, matched {len(filtered)}, logged {len(to_log)} new since last pull.")
    st.rerun()

with st.expander("+ Add a listing manually (for companies with no public API board, e.g. NVIDIA, Intel)"):
    with st.form("manual_add_form", clear_on_submit=True):
        m_company = st.text_input("Company")
        m_title = st.text_input("Job title")
        m_url = st.text_input("Posting URL")
        m_location = st.text_input("Location", placeholder="e.g. Rancho Cordova, CA")
        m_category = st.selectbox("Category", options=["gaming", "non_gaming", "unknown"], index=2)
        submitted = st.form_submit_button("Add to checklist")
        if submitted:
            if not m_company or not m_title or not m_url:
                st.error("Company, title, and URL are required.")
            elif m_url in application_log.load_seen_urls():
                st.warning("That URL is already on the checklist.")
            else:
                application_log.append(
                    [
                        {
                            "company": m_company,
                            "company_slug": m_company.strip().lower().replace(" ", ""),
                            "title": m_title,
                            "location": m_location,
                            "source": "manual",
                            "id": "",
                            "url": m_url,
                            "category": m_category,
                        }
                    ],
                    status="found",
                )
                st.success(f"Added {m_company} -- {m_title}.")
                st.rerun()

st.divider()

# --- Checklist -----------------------------------------------------------

settings = load_settings()
all_rows = application_log.load_all()
applied_count = sum(1 for r in all_rows if r["status"] == "applied")
st.caption(f"**{applied_count} of {len(all_rows)} applied**")

for row in all_rows:
    row["_distance_miles"], row["_distance_tier"] = extract_distance_info(row, settings)
    row["_tier"] = compute_tier(row, settings)
    row["_category_label"] = CATEGORY_LABEL.get(row.get("category") or "unknown", "Unknown")

col_status, col_cat, col_dist = st.columns(3)
with col_status:
    status_filter = st.multiselect("Status", options=STATUS_LABELS, default=[])
with col_cat:
    category_filter = st.multiselect("Category", options=sorted(set(CATEGORY_LABEL.values())), default=[])
with col_dist:
    present_tiers = {r["_distance_tier"] for r in all_rows}
    distance_filter = st.multiselect(
        "Distance from home",
        options=[t for t in DISTANCE_TIER_ORDER if t in present_tiers],
        default=[],
    )

sort_by_deadline = st.checkbox("Sort: nearest deadline first", value=False)

display_rows = [
    r
    for r in all_rows
    if (not status_filter or STATUS_TO_LABEL.get(r["status"], "Not applied") in status_filter)
    and (not category_filter or r["_category_label"] in category_filter)
    and (not distance_filter or r["_distance_tier"] in distance_filter)
]
if sort_by_deadline:
    display_rows = sorted(display_rows, key=lambda r: (r.get("deadline") or "9999-99-99"))
st.caption(f"Showing {len(display_rows)} of {len(all_rows)}")

if not display_rows:
    st.info("No postings logged yet -- pull and filter first.")

for row in display_rows:
    row_key = f"{row['source']}_{row['id']}_{row['url']}"

    with st.container(border=True):
        c_info, c_status, c_action = st.columns([5, 2, 1.5])

        with c_info:
            tier_badge = TIER_LABEL[row["_tier"]]
            st.markdown(f"**{row['company']}** — {row['title']}  \n`{tier_badge}`")
            start = extract_start_signal(row["title"]) or "Not specified"
            logged = (row.get("date_logged") or "")[:10]
            miles = row["_distance_miles"]
            distance_str = f"{row['_distance_tier']} (~{int(miles)} mi)" if miles is not None else row["_distance_tier"]
            deadline_str = row.get("deadline") or "no deadline set"
            st.caption(
                f"**Start: {start}**  ·  **Deadline: {deadline_str}**  \n"
                f"{row['location']} — {distance_str}  ·  {row['_category_label']}  ·  "
                f"{row['source']}  ·  logged {logged}"
            )
            st.markdown(f"[Open posting]({row['url']})")

        with c_status:
            current_label = STATUS_TO_LABEL.get(row["status"], "Not applied")
            new_label = st.selectbox(
                "Status", options=STATUS_LABELS, index=STATUS_LABELS.index(current_label),
                key=f"status_{row_key}", label_visibility="collapsed",
            )
            if new_label != current_label:
                application_log.update_status(row["url"], LABEL_TO_STATUS[new_label])
                st.rerun()

            current_deadline_str = row.get("deadline") or ""
            new_deadline = st.date_input(
                "Deadline", value=_parse_deadline(current_deadline_str),
                key=f"deadline_{row_key}", format="YYYY-MM-DD",
            )
            new_deadline_str = new_deadline.isoformat() if new_deadline else ""
            if new_deadline_str != current_deadline_str:
                application_log.update_deadline(row["url"], new_deadline_str)
                st.rerun()

            if resolve_ats(row) is None:
                st.caption("Apply directly on the link above")
            elif st.button("Open & prefill", key=f"queue_{row_key}"):
                subprocess.Popen(
                    [sys.executable, "main.py", "queue", "--url", row["url"]],
                    cwd=PROJECT_ROOT,
                    creationflags=subprocess.CREATE_NEW_CONSOLE,
                )
                st.info("Opened in a new window -- review and submit there yourself.")

        with c_action:
            if st.button("Remove", key=f"delete_{row_key}"):
                application_log.delete(row["url"])
                st.rerun()

with st.expander("Full raw log (data/application_log.csv)"):
    st.dataframe(application_log.load_all(), width="stretch")
