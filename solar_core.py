"""Solar Farm Interactive dashboard - shared logic and layout.

Used by both the internal Streamlit in Snowflake app (streamlit_app.py) and the
public GitHub Pages build (public/public_app.py, running in the browser via stlite).
Only the data loader differs; everything users see is defined here.

Inputs
  daily: DataFrame from DATAMART.SOLAR_FARM.SOLAR_DAILY_PUBLIC
         (PRODUCTION_DATE, PRODUCTION_KWH, SOLAR_SUPPLIED, TOTAL_CONSUMPTION, AVG_AMBIENT_TEMP_F)
  cfg:   dict from DATAMART.SOLAR_FARM.DASHBOARD_CONFIG (KEY -> VALUE)
"""
import math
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

def _arc(r_in: float, r_out: float, a0: float, a1: float, n: int = 60):
    """Closed polygon for a ring segment from angle a0 to a1 (radians, 0 = right, pi = left)."""
    ts = [a0 + (a1 - a0) * i / n for i in range(n + 1)]
    xs = [r_out * math.cos(t) for t in ts] + [r_in * math.cos(t) for t in reversed(ts)]
    ys = [r_out * math.sin(t) for t in ts] + [r_in * math.sin(t) for t in reversed(ts)]
    return xs + xs[:1], ys + ys[:1]


def gauge(value: float) -> go.Figure:
    """Half-circle gauge with a needle, drawn from shapes so the needle lines up exactly."""
    v = min(max(value, 0.0), 1.0)
    ang = math.pi * (1 - v)  # 0% = left, 100% = right
    fig = go.Figure()
    for (a0, a1, color) in [(0, math.pi, "#EEEEF0"), (ang, math.pi, GAUGE_GREEN)]:
        xs, ys = _arc(0.62, 1.0, a0, a1)
        fig.add_scatter(x=xs, y=ys, fill="toself", fillcolor=color, mode="lines",
                        line=dict(width=0, color=color), hoverinfo="skip")
    # needle: thin triangle from hub to just past the outer edge
    w = 0.045
    tip = (1.04 * math.cos(ang), 1.04 * math.sin(ang))
    left = (w * math.cos(ang + math.pi / 2), w * math.sin(ang + math.pi / 2))
    right = (w * math.cos(ang - math.pi / 2), w * math.sin(ang - math.pi / 2))
    fig.add_scatter(x=[left[0], tip[0], right[0], left[0]], y=[left[1], tip[1], right[1], left[1]],
                    fill="toself", fillcolor=NAVY, mode="lines", line=dict(width=0, color=NAVY),
                    hoverinfo="skip")
    fig.add_shape(type="circle", x0=-0.07, y0=-0.07, x1=0.07, y1=0.07, fillcolor=NAVY, line_width=0)
    for pct in (0, 25, 50, 75, 100):
        t = math.pi * (1 - pct / 100)
        fig.add_annotation(x=1.13 * math.cos(t), y=1.13 * math.sin(t), text=f"{pct}%", showarrow=False,
                           font=dict(size=12, color="#555"))
    fig.add_annotation(x=0, y=-0.25, text=f"<b>{v:.1%}</b>", showarrow=False,
                       font=dict(size=40, color="#111"))
    fig.update_layout(
        height=300, margin=dict(l=10, r=10, t=10, b=10), paper_bgcolor="white", plot_bgcolor="white",
        showlegend=False,
        xaxis=dict(range=[-1.25, 1.25], visible=False, fixedrange=True),
        yaxis=dict(range=[-0.45, 1.2], visible=False, fixedrange=True, scaleanchor="x"),
    )
    return fig


def combo_chart(df: pd.DataFrame) -> go.Figure:
    d = df.set_index("PRODUCTION_DATE")
    roll = d[["PRODUCTION_KWH", "TOTAL_CONSUMPTION", "AVG_AMBIENT_TEMP_F"]]
    fig = go.Figure()
    fig.add_bar(x=roll.index, y=roll["TOTAL_CONSUMPTION"], name="Electrical Consumption",
                marker_color=NAVY, hovertemplate="Electrical Consumption: <b>%{y:,.0f} kWh</b><extra></extra>")
    fig.add_bar(x=roll.index, y=roll["PRODUCTION_KWH"], name="Solar Production",
                marker_color=GOLD, hovertemplate="Solar Production: <b>%{y:,.0f} kWh</b><extra></extra>")
    fig.add_scatter(x=roll.index, y=roll["AVG_AMBIENT_TEMP_F"], name="Ambient Temp (F)", yaxis="y2",
                    mode="lines", line=dict(color=GREEN, width=2),
                    hovertemplate="Ambient Temperature (F): <b>%{y:.0f}</b><extra></extra>")
    fig.update_layout(
        barmode="overlay", bargap=0.15, height=380, hovermode="x unified",
        margin=dict(l=10, r=10, t=10, b=10), plot_bgcolor="white", paper_bgcolor="white",
        legend=dict(orientation="h", y=1.08, x=0.5, xanchor="center"),
        yaxis=dict(showticklabels=False, showgrid=False),
        yaxis2=dict(overlaying="y", side="right", showticklabels=False, showgrid=False),
        xaxis=dict(showgrid=False, tickformat="%-m/%-d/%Y", hoverformat="%B %-d, %Y"),
    )
    return fig


# ---------- hover text (from the Tableau dashboard tooltips) ----------

SELF_SUFF_TEXT = (
    "shows what percentage of Principia's total campus electricity consumption is supplied by our solar "
    "farm rather than purchased from the Ameren grid. A higher ratio means less grid dependency. This ratio "
    "naturally fluctuates with seasons: summer months with long sunny days produce a higher ratio, while "
    "winter months with shorter days and higher heating loads produce a lower one. The remaining percentage "
    "comes from Ameren's electrical grid."
)


def tooltips(m: dict, all_pct: float, rng: str, cfg: dict) -> dict:
    c = {**DEFAULT_CFG, **(cfg or {})}
    return {
        "energy": (f"Total Energy Produced {rng} is the cumulative electricity generated by Principia's solar "
                   f"farm, measured at the production meter (M1) in kilowatt-hours. One MWh (1,000 kWh) is "
                   f"roughly one month of electricity for an average U.S. home. This number "
                   f"(<b>{m['kwh']:,.0f} kWh</b>) only counts energy that left the solar panels; it does not "
                   f"include grid electricity consumed by campus."),
        "power": (f"This estimates <b>{m['homes']:,.0f}</b> average U.S. households could be fully powered for "
                  f"one year by the solar energy Principia produced between {rng}. This is calculated by "
                  f"dividing total solar production by {c['KWH_PER_HOME']:,.0f} kWh, the average annual "
                  f"electricity consumption of a U.S. household as reported by the U.S. Energy Information "
                  f"Administration (EIA).<br><br>This estimate of <b>{m['ev_miles']:,.0f}</b> electric car "
                  f"miles that could have been powered is estimated by taking net energy produced by the solar "
                  f"farm and dividing by {c['KWH_PER_EV_MILE']}. This is the federal average rate of energy "
                  f"required for an average electric vehicle to travel one mile."),
        "co2": (f"This CO2 Avoided (<b>{m['co2_tons']:,.0f} metric tons</b>) estimates the greenhouse gas "
                f"emissions Principia prevented by generating clean solar electricity instead of drawing the "
                f"same amount from the grid. The calculation uses the EPA's eGRID (SRMW sub region) emission "
                f"factor (non base load marginal output): {c['TCO2_PER_KWH'] * 1000:.2f} kg CO2 per kWh, which "
                f"reflects the mix of coal, natural gas, and other sources that power central Illinois. The "
                f"\"cars equivalent\" uses the EPA's estimate that an average passenger vehicle emits "
                f"{c['TCO2_PER_CAR_YEAR']} metric tons of CO2 per year."),
        "savings": (f"This is based on a per kWh rate of <b>${c['USD_PER_KWH']:.2f}</b>, which is an estimated "
                    f"rate Principia pays for electricity supply for the year."),
        "pct_all": f"The all time Self-Sufficiency Ratio (<b>{all_pct:.1%}</b>) {SELF_SUFF_TEXT}",
        "pct_sel": f"The Self-Sufficiency Ratio (<b>{m['pct']:.1%}</b>) for {rng} {SELF_SUFF_TEXT}",
        "chart": ("Daily solar production (gold bars) and total campus electrical consumption (navy bars) in "
                  "kWh, with average ambient temperature (green line). Hover over the chart for each day's "
                  "values. Blank time periods are missing data from equipment failures."),
    }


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
.sf-row {{display:flex; gap:16px; align-items:stretch; margin-bottom:8px;}}
.sf-row > .sf-tipwrap {{flex:1 1 0; display:flex;}}
.sf-row .sf-card {{flex:1; margin-bottom:0; display:flex; flex-direction:column; justify-content:center;}}
.sf-tipwrap {{position:relative;}}
.sf-tipwrap:hover {{z-index:1000;}}
.sf-i {{position:absolute; top:5px; right:7px; width:15px; height:15px; border:1px solid #9AA0AC;
       border-radius:50%; color:#6B7280; font:italic bold 10px/13px Georgia, serif; text-align:center;
       background:white; cursor:help;}}
.sf-tip {{visibility:hidden; opacity:0; transition:opacity .15s; position:absolute; z-index:1000;
         left:50%; top:calc(100% + 4px); transform:translateX(-50%); width:min(360px, 90vw);
         background:white; color:#444; border:1px solid #C9CDD6; border-radius:4px;
         box-shadow:0 4px 14px rgba(0,0,0,.18); padding:10px 12px; font-size:.85rem; line-height:1.4;
         text-align:left; font-weight:normal; pointer-events:none;}}
.sf-tip b {{color:#111;}}
.sf-tipwrap:hover .sf-tip {{visibility:visible; opacity:1;}}
</style>
"""


def _tip(inner: str, tip: str) -> str:
    """Wrap HTML so `tip` pops up on hover, with a small (i) marker in the corner."""
    return f'<div class="sf-tipwrap">{inner}<span class="sf-i">i</span><div class="sf-tip">{tip}</div></div>'


def _card(label, value, sub="", tip=""):
    sub_html = f'<div class="sub">{sub}</div>' if sub else ""
    html = f'<div class="sf-card"><div class="lbl">{label}</div><div class="val">{value}</div>{sub_html}</div>'
    return _tip(html, tip) if tip else html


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

    tips = tooltips(m, all_pct, rng, cfg)

    left, mid = st.columns([1.15, 1])
    with left:
        st.markdown('<div class="sf-title">Key Metrics</div>', unsafe_allow_html=True)
        st.markdown(_card(f"Energy Produced <small>{rng}</small>", f"{m['kwh']:,.0f} kWh", tip=tips["energy"]),
                    unsafe_allow_html=True)
        st.markdown(_card("This amount of solar energy could power:",
                          f"{m['homes']:,.0f} homes <small style='color:{GOLD};font-size:.7rem'>OR</small> "
                          f"{_short(m['ev_miles'])} <small>electric car miles</small>", tip=tips["power"]),
                    unsafe_allow_html=True)
        st.markdown(_card("Estimated CO2 Emissions Reduced", f"{m['co2_tons']:,.0f} metric tons",
                          f"Equivalent to {m['cars']:,.0f} cars off the road for a year", tip=tips["co2"]),
                    unsafe_allow_html=True)
        # one flex row so both cards always share the taller card's height
        st.markdown(
            '<div class="sf-row">'
            + _card("Estimated Cost Savings", f"${m['savings']:,.0f}", tip=tips["savings"])
            + _card("Percentage of Principia's Electricity Supplied by Solar Array <small>(All Time)</small>",
                    f"{all_pct:.1%}", tip=tips["pct_all"])
            + "</div>",
            unsafe_allow_html=True,
        )
    with mid:
        st.markdown(_tip(f'<div class="sf-title">Percentage of Principia\'s Electricity Supplied by Solar Array<br>'
                         f'<small>({rng})</small></div>', tips["pct_sel"]), unsafe_allow_html=True)
        st.plotly_chart(gauge(m["pct"]), use_container_width=True, config={"displayModeBar": False})

    st.markdown(_tip(
        f'<div class="sf-title"><span style="color:{GOLD}">Solar Production</span> versus '
        f'<span style="color:{NAVY}">Electrical Consumption</span> Compared to '
        f'<span style="color:{GREEN}">Ambient Temp</span><br><small>Daily Values</small></div>',
        tips["chart"]), unsafe_allow_html=True)
    st.plotly_chart(combo_chart(sel), use_container_width=True, config={"displayModeBar": False})
    st.markdown(f'<div class="sf-foot">Principia College Solar Farm | Data through {data_through:%B %-d, %Y}'
                f'{" | " + source_note if source_note else ""}</div>', unsafe_allow_html=True)
