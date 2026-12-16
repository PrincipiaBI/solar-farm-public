"""Solar Farm Interactive dashboard - public entry point (runs in the browser via stlite).
Data files are refreshed daily by DATAMART.SOLAR_FARM.PUBLISH_SOLAR_TO_GITHUB()."""
import json

import pandas as pd
import streamlit as st

from solar_core import render

st.set_page_config(page_title="Principia Solar Farm", layout="wide")


@st.cache_data
def load():
    with open("data/solar_daily.json") as f:
        daily = pd.DataFrame(json.load(f))
    with open("data/config.json") as f:
        cfg = {r["KEY"]: r["VALUE"] for r in json.load(f)}
    return daily, cfg


daily, cfg = load()
render(daily, cfg)
