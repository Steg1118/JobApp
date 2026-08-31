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
from pathlib import Path

import streamlit as st

from filters.filter_engine import (
    apply_filters,
    compute_tier,
    extract_location_bucket,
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

st.divider()

# --- Checklist -----------------------------------------------------------

settings = load_settings()
all_rows = application_log.load_all()
applied_count = sum(1 for r in all_rows if r["status"] == "applied")
st.caption(f"**{applied_count} of {len(all_rows)} applied**")

for row in all_rows:
    row["_bucket"] = extract_location_bucket(row, settings)
    row["_tier"] = compute_tier(row, settings)
    row["_category_label"] = CATEGORY_LABEL.get(row.get("category") or "unknown", "Unknown")

col_status, col_cat, col_loc = st.columns(3)
with col_status:
    status_filter = st.multiselect("Status", options=STATUS_LABELS, default=[])
with col_cat:
    category_filter = st.multiselect("Category", options=sorted(set(CATEGORY_LABEL.values())), default=[])
with col_loc:
    location_filter = st.multiselect(
        "Location", options=sorted({r["_bucket"] for r in all_rows}), default=[]
    )

display_rows = [
    r
    for r in all_rows
    if (not status_filter or STATUS_TO_LABEL.get(r["status"], "Not applied") in status_filter)
    and (not category_filter or r["_category_label"] in category_filter)
    and (not location_filter or r["_bucket"] in location_filter)
]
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
            start = extract_start_signal(row["title"])
            start_bit = f" · Starts: {start}" if start else ""
            logged = (row.get("date_logged") or "")[:10]
            st.caption(
                f"{row['location']} ({row['_bucket']}) · {row['_category_label']} · {row['source']}"
                f"{start_bit} · logged {logged}"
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
