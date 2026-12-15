"""Shared Streamlit helpers. Untrusted CV text is never rendered as Markdown or HTML."""
from __future__ import annotations

import streamlit as st

from models.schemas import CandidateResult
from utils.configuration import Settings, load_settings

RISK_ICON = {"LOW": "🟢", "MEDIUM": "🟡", "HIGH": "🟠", "CRITICAL": "🔴"}
RISK_COLOR = {"LOW": "#2ecc71", "MEDIUM": "#f1c40f", "HIGH": "#e67e22", "CRITICAL": "#e74c3c"}


def apply_styles() -> None:
    st.markdown(
        """
        <style>
        .main .block-container {max-width: 1440px; padding-top: 2rem; padding-bottom: 3rem;}
        [data-testid="stSidebar"] {border-right: 1px solid rgba(148, 163, 184, .14);}
        [data-testid="stMetric"] {padding: .4rem .1rem;}
        [data-testid="stMetricLabel"] p {white-space: normal; line-height: 1.35;}
        h1 {letter-spacing: -.035em; font-weight: 720;}
        div[data-testid="stVerticalBlockBorderWrapper"] {border-radius: 1rem;}
        .stButton > button, .stDownloadButton > button {border-radius: .7rem; font-weight: 600;}
        </style>
        """,
        unsafe_allow_html=True,
    )


def page_header(title: str, description: str, section: str) -> None:
    st.caption(f"CV TRAPCHECK  /  {section.upper()}")
    st.title(title)
    st.markdown(description)


def get_settings() -> Settings:
    try:
        secrets = dict(st.secrets)
    except Exception:  # no secrets.toml locally
        secrets = {}
    return load_settings(secrets)


def init_state() -> None:
    st.session_state.setdefault("results", [])
    st.session_state.setdefault("files", {})  # candidate_id -> PDF bytes, memory only
    st.session_state.setdefault("analyzed_total", 0)
    st.session_state.setdefault("job", "")


def sidebar_status() -> None:
    settings = get_settings()
    with st.sidebar:
        st.markdown("### 🛡️ CV TrapCheck")
        with st.container(border=True):
            if settings.ai_enabled:
                st.info(f"Token configured · {settings.model}")
                st.caption("Provider availability has not been checked.")
            else:
                st.info("Demo mode · rule-based scoring")
                st.caption("Add an HF token to enable AI analysis.")
            st.caption("PDFs stay in this session's memory and are not saved to disk.")
        if st.session_state.results and st.button("Clear session data", width="stretch"):
            for key in list(st.session_state):
                del st.session_state[key]
            st.rerun()
        st.caption(f"Analysis: {len(st.session_state.results)} CV(s) in current batch · v1.0")


def require_results() -> list[CandidateResult]:
    results = st.session_state.results
    if not results:
        st.info("Nothing analysed yet. Open **CV Scanner** and upload PDFs or load the demo set.")
        st.stop()
    return results


def pick_candidate(key: str) -> CandidateResult:
    results = require_results()
    labels = {r.candidate_id: f"{RISK_ICON[r.risk.level.value]} {r.candidate_id} · {r.filename}" for r in results}
    chosen = st.selectbox("Candidate", list(labels), format_func=labels.get, key=key)
    return next(r for r in results if r.candidate_id == chosen)
