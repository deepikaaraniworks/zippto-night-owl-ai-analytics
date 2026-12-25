"""Zippto Night Owl dashboard. Run with: streamlit run app.py"""
import streamlit as st

from views import common

st.set_page_config(page_title="Zippto Night Owl", layout="wide", initial_sidebar_state="expanded")
st.markdown("""<style>
.block-container {padding-top: 2.5rem; padding-bottom: 2rem;}
[data-testid="stMetric"] {border: 1px solid rgba(128,128,128,.25); border-radius: 6px; padding: 8px 12px;}
[data-testid="stMetricValue"] {font-size: 1.35rem;}
hr {margin: .6rem 0;}
</style>""", unsafe_allow_html=True)

from views import pages  # noqa: E402

try:
    common.load()
except FileNotFoundError as error:
    st.error(str(error))
    st.stop()

nav = st.navigation([
    st.Page(pages.overview, title="Overview", default=True),
    st.Page(pages.stores, title="Store Scorecard", url_path="stores"),
    st.Page(pages.what_if, title="What-if Analysis", url_path="what-if"),
    st.Page(pages.habit, title="Habit Check", url_path="habit"),
    st.Page(pages.experiment_page, title="Experiment Analysis", url_path="experiment"),
    st.Page(pages.forecast_page, title="Forecast", url_path="forecast"),
    st.Page(pages.ask, title="Ask the Data", url_path="ask"),
    st.Page(pages.cfo, title="CFO Report", url_path="cfo"),
])
common.sidebar()
nav.run()
