"""All custom HTML/CSS lives here. Delete the calls to this module and the app
still works with native Streamlit components (only the look changes)."""

from html import escape

import streamlit as st

ACCENT = "#FF6B35"

_CSS = f"""
<style>
.m2m-hero {{
    padding: 1.1rem 1.4rem; margin: 0.5rem 0 1rem 0; border-radius: 14px;
    background: linear-gradient(135deg, {ACCENT}1f, {ACCENT}08);
    border: 1px solid {ACCENT}55;
}}
.m2m-hero .m2m-kicker {{ font-size: 0.8rem; letter-spacing: .08em; text-transform: uppercase; opacity: .7; }}
.m2m-hero .m2m-title {{ font-size: 1.7rem; font-weight: 700; line-height: 1.2; }}
.m2m-hero .m2m-kcal {{ font-size: 1.05rem; opacity: .8; }}
.m2m-card {{
    padding: 1rem 0.8rem; border-radius: 14px; text-align: center;
    background: #ffffff; border: 1px solid #00000014; box-shadow: 0 2px 8px #0000000d;
}}
.m2m-card .m2m-minutes {{ font-size: 2.3rem; font-weight: 800; color: {ACCENT}; line-height: 1.1; }}
.m2m-card .m2m-unit {{ font-size: .8rem; opacity: .6; }}
.m2m-card .m2m-activity {{ font-size: .95rem; font-weight: 600; margin-top: .3rem; }}
</style>
"""


def inject_css() -> None:
    st.markdown(_CSS, unsafe_allow_html=True)


def hero_html(item_name: str, kcal: float, restaurant: str) -> str:
    return (
        '<div class="m2m-hero">'
        f'<div class="m2m-kicker">{escape(restaurant)}</div>'
        f'<div class="m2m-title">{escape(item_name)}</div>'
        f'<div class="m2m-kcal">{kcal:,.0f} kcal</div>'
        "</div>"
    )


def result_card_html(minutes: float, activity: str) -> str:
    """One card: whole minutes, except that a real cost never reads as "0".

    Pass the unrounded value. Anything above zero that rounds to zero shows "<1",
    which includes exactly 0.5, since Python rounds that down to 0."""
    rounded = round(minutes)
    shown = "&lt;1" if minutes > 0 and rounded == 0 else f"{rounded:,}"
    return (
        '<div class="m2m-card">'
        f'<div class="m2m-minutes">{shown}</div>'
        '<div class="m2m-unit">minutes</div>'
        f'<div class="m2m-activity">{escape(activity)}</div>'
        "</div>"
    )
