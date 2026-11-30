"""Streamlit demo: ranked list, interactive map and crew route list.  Run:  streamlit run app.py"""
import pandas as pd, streamlit as st, streamlit.components.v1 as components

st.set_page_config(page_title="Water Point Maintenance Planner", layout="wide")
st.title("Rural Water Point Failure Prediction - Maintenance Planner")

@st.cache_data
def load():
    return (pd.read_csv("outputs/ranked_maintenance_list.csv"), pd.read_csv("outputs/crew_route_list.csv"),
            open("outputs/risk_map.html", encoding="utf-8").read())
ranked, routes, map_html = load()

with st.sidebar:
    st.header("Filters")
    regions = st.multiselect("Region", sorted(ranked.region.unique()))
    tiers = st.multiselect("Risk tier", ["High", "Medium", "Low"], default=["High"])
    top_n = st.slider("Show top N", 10, 1000, 100, 10)

f = ranked[ranked.risk_tier.isin(tiers)]
if regions: f = f[f.region.isin(regions)]
tab1, tab2, tab3 = st.tabs(["Ranked maintenance list", "Interactive map", "Crew visit routes"])
with tab1:
    st.caption(f"{len(f):,} water points match; showing the {min(top_n, len(f))} highest-risk.")
    st.dataframe(f.head(top_n), use_container_width=True, hide_index=True)
    st.download_button("Download ranked list (CSV)", f.head(top_n).to_csv(index=False), "ranked_list.csv")
with tab2:
    components.html(map_html, height=650, scrolling=False)
with tab3:
    crew = st.selectbox("Crew", sorted(routes.crew.unique()))
    r = routes[routes.crew == crew].sort_values("visit_order")
    st.dataframe(r, use_container_width=True, hide_index=True)
    st.download_button(f"Download {crew} route (CSV)", r.to_csv(index=False), f"{crew}_route.csv")
