import streamlit as st


def minutes_needed(kcal, met, weight_kg):
    """Minutes of exercise to burn `kcal` (gross estimate)."""
    return kcal / (met * weight_kg) * 60


if __name__ == "__main__":
    conn = st.connection("sql")

    st.title("Menu to Movement")
    st.caption("minutes = kcal / (MET x weight in kg) x 60  |  MenuStat 2018 data")

    restaurants = conn.query(
        "select restaurant_name from restaurant order by restaurant_name", ttl=600
    )
    restaurant = st.selectbox("Restaurant", restaurants["restaurant_name"])

    items = conn.query(
        """
        select i.item_name, i.calories
        from item_year i
        join menu_item m  on m.menu_item_id = i.menu_item_id
        join restaurant r on r.restaurant_id = m.restaurant_id
        where r.restaurant_name = :r
          and i.year = 2018
          and i.calories > 0
          and m.is_meal
        order by i.item_name""",
        params={"r": restaurant},
        ttl=600,
    )
    if items.empty:
        st.warning("No items with calorie data for this restaurant in 2018.")
        st.stop()

    items["label"] = (
        items["item_name"] + " (" + items["calories"].astype(int).astype(str) + " kcal)"
    )
    choice = st.selectbox("Menu item", items["label"])
    kcal = float(items.loc[items["label"] == choice, "calories"].iloc[0])

    weight = st.slider("Your weight (kg)", 40, 150, 70)
    term = st.text_input("Search an activity", "jogging")

    acts = conn.query(
        """
        select activity_description, met_value
        from activity
        where activity_description ilike :q
        order by met_value desc
        limit 20""",
        params={"q": f"%{term}%"},
        ttl=600,
    )
    if acts.empty:
        st.info("No activity found. Try another word.")
    else:
        acts["minutes"] = acts["met_value"].astype(float).apply(
            lambda met: round(minutes_needed(kcal, met, weight))
        )
        st.dataframe(acts, use_container_width=True)

    st.caption(
        "About 17% of menu items have no calorie value and are hidden here. "
        "Add-ons, substitutions, upgrades and items under 30 kcal are excluded (5.3% of items). "
        "Gross estimate: resting energy is not subtracted."
    )
