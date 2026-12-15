"""CV TrapCheck — Streamlit entry point."""
import streamlit as st

from ui import common, pages

st.set_page_config(page_title="CV TrapCheck", page_icon="🛡️", layout="wide")
common.apply_styles()
common.init_state()

navigation = st.navigation(
    [
        st.Page(pages.dashboard, title="Dashboard", icon=":material/dashboard:", url_path="dashboard", default=True),
        st.Page(pages.scanner, title="CV Scanner", icon=":material/upload_file:", url_path="scanner"),
        st.Page(pages.security, title="Security Analysis", icon=":material/security:", url_path="security"),
        st.Page(pages.evaluation, title="AI Evaluation", icon=":material/psychology:", url_path="evaluation"),
        st.Page(pages.comparison, title="Candidate Comparison", icon=":material/compare_arrows:", url_path="comparison"),
        st.Page(pages.reports, title="Reports", icon=":material/description:", url_path="reports"),
        st.Page(pages.about, title="About & Methodology", icon=":material/info:", url_path="about"),
    ]
)
common.sidebar_status()
navigation.run()
