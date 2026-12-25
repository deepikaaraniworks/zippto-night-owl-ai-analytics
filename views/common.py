"""Cached data loading, sidebar filters and chart styling."""
import plotly.graph_objects as go
import streamlit as st

from zippto import analytics, config, pipeline

NIGHT, DAY = "#3b3f8c", "#d08a1e"
COLORS = {"Night": NIGHT, "Day": DAY, "free_delivery": "#0f766e", "control": "#8a8f98",
          "Ordered at night": NIGHT, "Never ordered at night": "#8a8f98"}
FILTER_KEYS = ["f_city", "f_band", "f_week", "f_group"]


@st.cache_resource(show_spinner="Cleaning data and running the analysis (first load only)...")
def load():
    return pipeline.run()


def clear_filters():
    for key in FILTER_KEYS:
        st.session_state.pop(key, None)


def sidebar():
    orders = load()["tables"]["orders"]
    first, last = int(orders.week.min()), int(orders.week.max())
    with st.sidebar:
        st.subheader("Filters")
        st.multiselect("City", sorted(orders.city.unique()), key="f_city", placeholder="All cities")
        st.multiselect("Hour band", [b[0] for b in config.HOUR_BANDS], key="f_band", placeholder="All hours")
        st.slider("Week range", first, last, (first, last), key="f_week",
                  help="Week 1 starts 3 Aug 2026. Night delivery launched in week 9.")
        st.multiselect("Experiment group", ["free_delivery", "control"], key="f_group", placeholder="Both groups")
        st.button("Clear filters", on_click=clear_filters, width="stretch")


def money(value, decimals=0):
    return f"{'−' if value < 0 else ''}₹{abs(value):,.{decimals}f}"


def filters():
    s = st.session_state
    return {"cities": s.get("f_city"), "bands": s.get("f_band"), "weeks": s.get("f_week"),
            "groups": s.get("f_group")}


def filtered():
    data = load()
    f = filters()
    orders = analytics.apply_filters(data["tables"]["orders"], **f)
    extra = analytics.empty_store_night_cost(data["tables"]["store_nights"], **f)
    return data, orders, extra


def need_rows(frame, message="No orders match these filters. Clear or widen the filters."):
    if len(frame) == 0:
        st.info(message)
        st.stop()


def chart(fig: go.Figure, height=320):
    fig.update_layout(height=height, margin=dict(l=8, r=8, t=40, b=8), legend_title_text="",
                      legend=dict(orientation="h", y=-0.25), title_font_size=15)
    st.plotly_chart(fig, width="stretch")


def table(frame, **column_formats):
    config_ = {name: st.column_config.NumberColumn(format=fmt) for name, fmt in column_formats.items()}
    st.dataframe(frame, hide_index=True, width="stretch", column_config=config_)
