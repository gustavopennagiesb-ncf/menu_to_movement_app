"""How the app looks: the hero and the result cards, and nothing else.

There is no custom HTML or CSS here. Every element below is a native Streamlit
one, so `.streamlit/config.toml` is the single place that decides colours,
corners and type -- and the charts and tables follow the same theme for free.
That is the point: the old version of this file painted cards by hand, so the
cards and the charts drifted apart every time the theme changed.

Nothing here escapes user text by hand any more, because Streamlit escapes it.
"""

from __future__ import annotations

import altair as alt
import pandas as pd
import streamlit as st

# Pulled from the theme rather than written here, so there is still exactly one
# place that sets the accent colour.
ACCENT = st.get_option("theme.primaryColor") or "#C2410C"


def minutes_text(minutes: float) -> str:
    """Whole minutes, except that a real cost never reads as "0".

    Pass the unrounded value. Anything above zero that rounds to zero shows
    "<1", which includes exactly 0.5, since Python rounds that down to 0.
    """
    rounded = round(minutes)
    if minutes > 0 and rounded == 0:
        return "<1"
    return f"{rounded:,}"


def hero(item_name: str, kcal: float, restaurant: str) -> None:
    """The chosen meal, at the top of the Meal tab."""
    with st.container(border=True):
        st.caption(restaurant)
        st.subheader(item_name, anchor=False)
        st.badge(f"{kcal:,.0f} kcal", icon=":material/local_fire_department:", color="orange")


def result_card(minutes: float, activity: str) -> None:
    """One activity and what the meal costs in it.

    The unit is not repeated in every card: four cards reading "132 min" are
    wide enough to be cut off in a narrow window, and the row has a heading."""
    st.metric(label=activity, value=minutes_text(minutes), border=True, height="stretch")


def bars(
    frame: pd.DataFrame,
    category: str,
    value: str,
    value_title: str,
    *,
    height: int,
    number_format: str = ",.0f",
    sort: str = "-x",
) -> None:
    """Horizontal bars, longest at the top, with each value written at its end.

    Written out instead of `st.bar_chart` for one reason: the built-in charts
    pan and zoom when the reader scrolls over them, so a scroll during the demo
    rewrites the axis and the chart then shows numbers that are not true. This
    one does not move. Colours still come from the theme, not from here, except
    the accent, which is read from the theme as well.

    `sort` is Altair's: "-x" ranks by the value, "ascending" keeps the category
    order, which is what a series of years wants.
    """
    base = alt.Chart(frame).encode(
        y=alt.Y(f"{category}:N", sort=sort, title=None, axis=alt.Axis(labelLimit=220)),
        x=alt.X(f"{value}:Q", title=value_title),
        tooltip=list(frame.columns),
    )
    chart = base.mark_bar(color=ACCENT, cornerRadiusEnd=4) + base.mark_text(
        align="left", dx=6, fontSize=12
    ).encode(text=alt.Text(f"{value}:Q", format=number_format))
    st.altair_chart(chart.properties(height=height), theme="streamlit")
