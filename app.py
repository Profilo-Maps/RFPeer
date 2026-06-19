#!/usr/bin/env python3
"""RFPeer - minimal Streamlit UI.

A no-CLI front end for the two-phase pipeline. The workflow is gated and
sequential: you write your evaluation rubric first, then scrape RFPs, then
run evaluation. The ranked report only appears once all three are done.

Launch with:  uv run streamlit run app.py   (or double-click run-app.bat)

The Anthropic API key is kept in session memory only - it is passed to the
evaluation subprocess via its environment and never written to disk.
"""

import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

import streamlit as st

from rfpeer.config import SOURCE_REGISTRY

BASE_DIR = Path(__file__).parent

# Human-friendly labels for the built-in sources shown in the checklist.
SOURCE_LABELS = {
    "toronto": "City of Toronto Open Data",
    "bc_province": "BC Data Catalogue",
    "ontario": "Ontario Data Catalogue",
    "canada_open": "Open Government Canada",
    "sam_gov": "SAM.gov Contract Opportunities",
    "grants_gov": "Grants.gov",
    "usaspending": "USAspending.gov - market intel",
    "nsf_awards": "National Science Foundation Awards - market intel",
    "la_data": "City of Los Angeles Open Data",
    "nyc_data": "NYC Open Data",
    "nyc_checkbook": "Checkbook NYC - market intel",
}
PROFILE_PATH = BASE_DIR / "profile.md"
PROFILE_EXAMPLE = BASE_DIR / "profile.example.md"
INTAKE_DIR = BASE_DIR / "intake"
OUTPUT_DIR = BASE_DIR / "output"
MANIFEST = INTAKE_DIR / "manifest.json"
BATCH_STATE = INTAKE_DIR / ".batch_state.json"
REPORT = OUTPUT_DIR / "REPORT.md"
INDEX_CSV = OUTPUT_DIR / "index.csv"

# Batch API on claude-sonnet-4-6 is 50% off: $1.50/MTok input, $7.50/MTok output.
# Each opportunity eval is ~4.5K input tokens (rubric + capped description +
# capped PDF text) and ~150 output tokens.
EST_INPUT_TOKENS = 4500
EST_OUTPUT_TOKENS = 150
BATCH_INPUT_PER_MTOK = 1.50
BATCH_OUTPUT_PER_MTOK = 7.50
COST_PER_OPP = (
    EST_INPUT_TOKENS / 1_000_000 * BATCH_INPUT_PER_MTOK
    + EST_OUTPUT_TOKENS / 1_000_000 * BATCH_OUTPUT_PER_MTOK
)

POLL_INTERVAL_SECONDS = 20


# ── Helpers ──────────────────────────────────────────────────────────────────
def load_rubric_text() -> str:
    """Load profile.md if it exists, otherwise the committed example template."""
    if PROFILE_PATH.exists():
        return PROFILE_PATH.read_text(encoding="utf-8")
    if PROFILE_EXAMPLE.exists():
        return PROFILE_EXAMPLE.read_text(encoding="utf-8")
    return "# Business Profile\n\nDescribe your business here.\n"


def rubric_ready() -> bool:
    """True once a non-empty rubric has been saved to profile.md."""
    return PROFILE_PATH.exists() and bool(PROFILE_PATH.read_text(encoding="utf-8").strip())


def run_script(args, extra_env=None):
    """Run a pipeline script as a subprocess in the project venv."""
    env = os.environ.copy()
    if extra_env:
        env.update({k: v for k, v in extra_env.items() if v is not None})
    return subprocess.run(
        [sys.executable, *args],
        cwd=str(BASE_DIR),
        env=env,
        capture_output=True,
        text=True,
    )


def opportunity_count() -> int:
    """Number of scraped opportunities from the intake manifest (0 if none)."""
    if not MANIFEST.exists():
        return 0
    try:
        data = json.loads(MANIFEST.read_text(encoding="utf-8"))
        return int(data.get("total_opportunities", 0))
    except Exception:
        return 0


def parse_progress(text: str):
    """Extract the latest 'NN%' progress figure from evaluate_batch output."""
    matches = re.findall(r"(\d+)%", text or "")
    return int(matches[-1]) if matches else None


def base_env():
    """Environment overrides shared by both phases (key + threshold)."""
    return {
        "ANTHROPIC_API_KEY": st.session_state.get("api_key") or None,
        "MIN_SCORE": str(st.session_state.get("min_score", 6)),
    }


# ── Page setup ───────────────────────────────────────────────────────────────
st.set_page_config(page_title="RFPeer", layout="centered")

# Keep the sidebar collapse/expand controls visible at all times (Streamlit
# fades them in only on hover by default).
st.markdown(
    """
    <style>
    [data-testid="stSidebarCollapseButton"],
    [data-testid="stSidebarCollapseButton"] button,
    [data-testid="stExpandSidebarButton"],
    [data-testid="stExpandSidebarButton"] button {
        opacity: 1 !important;
        visibility: visible !important;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

st.title("RFPeer")
st.caption("Multi-jurisdiction RFP and grant intelligence - scrape, score, report.")

st.session_state.setdefault("polling", False)

with st.sidebar:
    st.header("Config")
    st.session_state["api_key"] = st.text_input(
        "Anthropic API key",
        type="password",
        value=st.session_state.get("api_key", ""),
        help="Used only for evaluation. Kept in memory for this session - never written to disk.",
    )
    st.session_state["min_score"] = st.number_input(
        "Minimum score (1-10)",
        min_value=1,
        max_value=10,
        value=st.session_state.get("min_score", 6),
        help="Opportunities scoring below this are excluded from the report.",
    )

# ── Sources to scan ──────────────────────────────────────────────────────────
st.subheader("Sources")
st.write("Choose which built-in sources to scan.")

available_sources = [sid for sid, cfg in SOURCE_REGISTRY.items() if not cfg.get("dead")]
for sid in available_sources:
    st.session_state.setdefault(f"src_{sid}", True)  # all non-dead default on

cols = st.columns(2)
for i, sid in enumerate(available_sources):
    cols[i % 2].checkbox(SOURCE_LABELS.get(sid, sid), key=f"src_{sid}")

selected_sources = [sid for sid in available_sources if st.session_state.get(f"src_{sid}")]
st.session_state["selected_sources"] = selected_sources
if not selected_sources:
    st.warning("Select at least one source to scan.")

# ── Step 1: Evaluation rubric ────────────────────────────────────────────────
st.subheader("1. Evaluation rubric")
st.write(
    "Describe your business, the keywords that matter, and what makes an "
    "opportunity a strong match. Claude uses this to score every RFP. "
    "Save it to continue."
)
rubric_text = st.text_area(
    "Evaluation rubric",
    value=st.session_state.get("rubric_text", load_rubric_text()),
    height=320,
    label_visibility="collapsed",
)
st.session_state["rubric_text"] = rubric_text

if st.button("Save rubric", disabled=st.session_state["polling"]):
    if rubric_text.strip():
        PROFILE_PATH.write_text(rubric_text, encoding="utf-8")
        st.success("Rubric saved.")
        st.rerun()
    else:
        st.error("The rubric is empty. Write your criteria before saving.")

if not rubric_ready():
    st.info("Write and save your evaluation rubric to unlock scraping.")
    st.stop()
else:
    st.success("Rubric saved. You can edit and re-save it at any time.")

# ── Step 2: Scrape RFPs ──────────────────────────────────────────────────────
st.subheader("2. Scrape RFPs")
st.write("Fetch current opportunities from government portals into your local intake.")

selected_sources = st.session_state.get("selected_sources", [])
run_disabled = st.session_state["polling"] or not selected_sources
if st.button("Run scraper", disabled=run_disabled):
    args = ["scrape.py", "--sources", ",".join(selected_sources)]
    with st.spinner("Scraping... this can take a few minutes."):
        result = run_script(args, base_env())
    if result.returncode == 0:
        st.success(f"Scrape complete - found {opportunity_count()} opportunities.")
    else:
        st.error("Scrape failed. See log below.")
    with st.expander("Scraper log"):
        st.code((result.stdout or "") + (result.stderr or ""), language="text")

n_opps = opportunity_count()
if not n_opps:
    st.info("Run the scraper to unlock evaluation.")
    st.stop()
else:
    st.success(f"Intake ready: {n_opps} opportunities available to evaluate.")

# ── Step 3: Evaluate ─────────────────────────────────────────────────────────
st.subheader("3. Evaluate and build report")
est = n_opps * COST_PER_OPP
st.write(
    f"Estimated cost to score {n_opps} opportunities via the Batch API: "
    f"~${est:,.2f} (about ${COST_PER_OPP:.3f}/opportunity, claude-sonnet-4-6)."
)

has_key = bool(st.session_state.get("api_key"))
if not has_key:
    st.warning("Enter your Anthropic API key in the sidebar to evaluate.")

if not st.session_state["polling"]:
    if st.button("Submit for evaluation", disabled=not has_key):
        with st.spinner("Submitting batch to Anthropic..."):
            result = run_script(["evaluate_batch.py"], base_env())
        if BATCH_STATE.exists():
            st.session_state["polling"] = True
            st.rerun()
        else:
            st.error("Could not start evaluation.")
            with st.expander("Evaluation log"):
                st.code((result.stdout or "") + (result.stderr or ""), language="text")

if st.session_state["polling"]:
    with st.spinner("Evaluation in progress - batches usually finish within an hour."):
        result = run_script(["evaluate_batch.py"], base_env())
    log = (result.stdout or "") + (result.stderr or "")
    if not BATCH_STATE.exists():
        st.session_state["polling"] = False
        st.success("Evaluation complete - report ready below.")
        st.rerun()
    else:
        pct = parse_progress(log)
        if pct is not None:
            st.progress(pct / 100, text=f"Batches processing... {pct}% done")
        else:
            st.progress(0, text="Batches queued...")
        st.caption(
            f"Auto-checking every {POLL_INTERVAL_SECONDS}s. You can leave this tab open."
        )
        time.sleep(POLL_INTERVAL_SECONDS)
        st.rerun()

if not REPORT.exists():
    st.info("Submit for evaluation to generate the report.")
    st.stop()

# ── Step 4: Report (only reached once rubric, scrape, and evaluation are done) ─
st.subheader("4. Report")
if INDEX_CSV.exists():
    st.download_button(
        "Download index.csv",
        data=INDEX_CSV.read_text(encoding="utf-8"),
        file_name="index.csv",
        mime="text/csv",
    )
st.download_button(
    "Download REPORT.md",
    data=REPORT.read_text(encoding="utf-8"),
    file_name="REPORT.md",
    mime="text/markdown",
)
with st.expander("View report", expanded=True):
    st.markdown(REPORT.read_text(encoding="utf-8"))
