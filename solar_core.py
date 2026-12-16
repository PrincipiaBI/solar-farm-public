"""Solar Farm Interactive dashboard - shared logic and layout.

Used by both the internal Streamlit in Snowflake app (streamlit_app.py) and the
public GitHub Pages build (public/public_app.py, running in the browser via stlite).
Only the data loader differs; everything users see is defined here.

Inputs
  daily: DataFrame from DATAMART.SOLAR_FARM.SOLAR_DAILY_PUBLIC
         (PRODUCTION_DATE, PRODUCTION_KWH, SOLAR_SUPPLIED, TOTAL_CONSUMPTION, AVG_AMBIENT_TEMP_F)
  cfg:   dict from DATAMART.SOLAR_FARM.DASHBOARD_CONFIG (KEY -> VALUE)
"""
from datetime import date

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

NAVY = "#14284B"
GOLD = "#C8963E"
GREEN = "#1E6B4F"
GAUGE_GREEN = "#22DD22"

DEFAULT_CFG = {
    "KWH_PER_HOME": 10500,
    "KWH_PER_EV_MILE": 0.35,
    "USD_PER_KWH": 0.10,
    "TCO2_PER_KWH": 0.00053,
    "TCO2_PER_CAR_YEAR": 4.6,
}


# ---------- metrics (pure, unit-tested) ----------

def prepare(daily: pd.DataFrame) -> pd.DataFrame:
    df = daily.copy()
    df.columns = [c.upper() for c in df.columns]
    df["PRODUCTION_DATE"] = pd.to_datetime(df["PRODUCTION_DATE"])
    for c in ["PRODUCTION_KWH", "SOLAR_SUPPLIED", "TOTAL_CONSUMPTION", "AVG_AMBIENT_TEMP_F"]:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df["MONTH"] = df["PRODUCTION_DATE"].dt.to_period("M")
    return df.sort_values("PRODUCTION_DATE").reset_index(drop=True)


def pct_supplied(df: pd.DataFrame) -> float:
    denom = df["TOTAL_CONSUMPTION"].sum()
    return float(df["SOLAR_SUPPLIED"].sum() / denom) if denom else 0.0


def compute_metrics(df: pd.DataFrame, cfg: dict) -> dict:
    c = {**DEFAULT_CFG, **(cfg or {})}
    kwh = float(df["PRODUCTION_KWH"].sum())
    co2 = kwh * c["TCO2_PER_KWH"]
    return {
        "kwh": kwh,
        "homes": kwh / c["KWH_PER_HOME"],
        "ev_miles": kwh / c["KWH_PER_EV_MILE"],
        "savings": kwh * c["USD_PER_KWH"],
        "co2_tons": co2,
        "cars": co2 / c["TCO2_PER_CAR_YEAR"],
        "pct": pct_supplied(df),
    }


def default_range(months: list, data_through: date):
    """Last 12 complete months (the month containing data_through is excluded unless it's the only one)."""
    current = pd.Period(data_through, "M")
    complete = [m for m in months if m < current] or months
    return complete[max(0, len(complete) - 12)], complete[-1]


# ---------- charts ----------

def gauge(value: float) -> go.Figure:
    fig = go.Figure(go.Indicator(
        mode="gauge+number",
        value=value * 100,
        number={"suffix": "%", "valueformat": ".1f", "font": {"size": 44, "color": "#111"}},
        gauge={
            "axis": {"range": [0, 100], "tickvals": [0, 25, 50, 75, 100], "ticksuffix": "%"},
            "bar": {"color": GAUGE_GREEN, "thickness": 0.35},
            "bgcolor": "#EEEEF0",
            "borderwidth": 0,
        },
    ))
    fig.update_layout(height=280, margin=dict(l=30, r=30, t=20, b=10), paper_bgcolor="white")
    return fig


def combo_chart(df: pd.DataFrame) -> go.Figure:
    d = df.set_index("PRODUCTION_DATE")
    roll = d[["PRODUCTION_KWH", "TOTAL_CONSUMPTION", "AVG_AMBIENT_TEMP_F"]].rolling(5, center=True, min_periods=1).mean()
    fig = go.Figure()
    fig.add_bar(x=roll.index, y=roll["TOTAL_CONSUMPTION"], name="Electrical Consumption",
                marker_color=NAVY, hovertemplate="%{x|%b %d, %Y}<br>Consumption: %{y:,.0f}<extra></extra>")
    fig.add_bar(x=roll.index, y=roll["PRODUCTION_KWH"], name="Solar Production",
                marker_color=GOLD, hovertemplate="%{x|%b %d, %Y}<br>Solar: %{y:,.0f} kWh<extra></extra>")
    fig.add_scatter(x=roll.index, y=roll["AVG_AMBIENT_TEMP_F"], name="Ambient Temp (F)", yaxis="y2",
                    mode="lines", line=dict(color=GREEN, width=2),
                    hovertemplate="%{x|%b %d, %Y}<br>Temp: %{y:.0f} F<extra></extra>")
    fig.update_layout(
        barmode="overlay", bargap=0.15, height=380, hovermode="x unified",
        margin=dict(l=10, r=10, t=10, b=10), plot_bgcolor="white", paper_bgcolor="white",
        legend=dict(orientation="h", y=1.08, x=0.5, xanchor="center"),
        yaxis=dict(showticklabels=False, showgrid=False),
        yaxis2=dict(overlaying="y", side="right", showticklabels=False, showgrid=False),
        xaxis=dict(showgrid=False, tickformat="%-m/%-d/%Y"),
    )
    return fig


# ---------- layout ----------

CSS = f"""
<style>
.block-container {{padding-top: 1rem; padding-bottom: 1rem; max-width: 1200px;}}
.sf-header {{background:{NAVY}; color:white; padding:14px 22px; border-radius:4px;
            display:flex; justify-content:space-between; align-items:center;}}
.sf-header h1 {{color:white; font-size:1.6rem; margin:0; padding:0; letter-spacing:.5px;}}
.sf-header .brand {{font-size:.8rem; letter-spacing:2px; opacity:.85;}}
.sf-header .date {{font-size:.8rem; text-align:right;}}
.sf-card {{border:1px solid #C9CDD6; border-radius:4px; padding:10px; text-align:center;
          margin-bottom:8px; background:white;}}
.sf-card .lbl {{color:#333; font-size:1rem;}}
.sf-card .val {{font-size:2rem; color:#222; line-height:1.3;}}
.sf-card .sub {{color:#333; font-size:.95rem;}}
.sf-title {{text-align:center; font-size:1.05rem; color:#222; margin:4px 0 0 0;}}
.sf-foot {{color:#666; font-size:.75rem; text-align:center; margin-top:6px;}}
</style>
"""


def _card(label, value, sub=""):
    sub_html = f'<div class="sub">{sub}</div>' if sub else ""
    return f'<div class="sf-card"><div class="lbl">{label}</div><div class="val">{value}</div>{sub_html}</div>'


def _short(n: float) -> str:
    return f"{n / 1e6:.1f}M" if n >= 1e6 else f"{n / 1e3:.0f}K" if n >= 1e4 else f"{n:,.0f}"


def render(daily: pd.DataFrame, cfg: dict, source_note: str = ""):
    df = prepare(daily)
    data_through = df["PRODUCTION_DATE"].max().date()

    st.markdown(CSS, unsafe_allow_html=True)
    st.markdown(
        f'<div class="sf-header"><div class="brand">PRINCIPIA<br>COLLEGE</div>'
        f'<h1>SOLAR FARM DASHBOARD | INTERACTIVE TIMEFRAME</h1>'
        f'<div class="date">Data through:<br>{data_through:%m/%d/%Y}</div></div>',
        unsafe_allow_html=True,
    )

    months = sorted(df["MONTH"].unique())
    start, end = st.select_slider(
        "Use slider to change months included",
        options=months,
        value=default_range(months, data_through),
        format_func=lambda p: p.strftime("%B %Y"),
    )
    sel = df[(df["MONTH"] >= start) & (df["MONTH"] <= end)]
    if sel.empty:
        st.warning("No data in the selected range.")
        return
    m = compute_metrics(sel, cfg)
    all_pct = pct_supplied(df)
    rng = f"{sel['PRODUCTION_DATE'].min():%-m/%-d/%Y} - {sel['PRODUCTION_DATE'].max():%-m/%-d/%Y}"

    left, mid, right = st.columns([1.15, 1, 1])
    with left:
        st.markdown('<div class="sf-title">Key Metrics</div>', unsafe_allow_html=True)
        st.markdown(_card(f"Energy Produced <small>{rng}</small>", f"{m['kwh']:,.0f} kWh"), unsafe_allow_html=True)
        st.markdown(_card("This amount of solar energy could power:",
                          f"{m['homes']:,.0f} homes <small style='color:{GOLD};font-size:.7rem'>OR</small> "
                          f"{_short(m['ev_miles'])} <small>electric car miles</small>"), unsafe_allow_html=True)
        st.markdown(_card("Estimated Cost Savings", f"${m['savings']:,.0f}"), unsafe_allow_html=True)
        st.markdown(_card("Estimated CO2 Emissions Reduced", f"{m['co2_tons']:,.0f} metric tons",
                          f"Equivalent to {m['cars']:,.0f} cars off the road for a year"), unsafe_allow_html=True)
    with mid:
        st.markdown(f'<div class="sf-title">Percentage of Principia\'s Electricity Supplied by Solar Array<br>'
                    f'<small>({rng})</small></div>', unsafe_allow_html=True)
        st.plotly_chart(gauge(m["pct"]), use_container_width=True, config={"displayModeBar": False})
    with right:
        st.markdown('<div class="sf-title">Percentage of Principia\'s Electricity Supplied by Solar Array<br>'
                    '<small>(All Time)</small></div>', unsafe_allow_html=True)
        st.plotly_chart(gauge(all_pct), use_container_width=True, config={"displayModeBar": False})

    st.markdown(
        f'<div class="sf-title"><span style="color:{GOLD}">Solar Production</span> versus '
        f'<span style="color:{NAVY}">Electrical Consumption</span> Compared to '
        f'<span style="color:{GREEN}">Ambient Temp</span><br><small>Five Day Moving Avg</small></div>',
        unsafe_allow_html=True,
    )
    st.plotly_chart(combo_chart(sel), use_container_width=True, config={"displayModeBar": False})
    st.markdown(f'<div class="sf-foot">Principia College Solar Farm | Data through {data_through:%B %-d, %Y}'
                f'{" | " + source_note if source_note else ""}</div>', unsafe_allow_html=True)
