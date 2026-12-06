import ui


def test_hero_escapes_html():
    html = ui.hero_html("Mac & Cheese <b>", 600, "BJ's <i>")
    assert "Mac &amp; Cheese &lt;b&gt;" in html
    assert "<b>" not in html and "<i>" not in html


def test_card_shows_rounded_minutes():
    html = ui.result_card_html(65.6, "Jogging")
    assert "66" in html and "Jogging" in html


def test_card_large_value():
    assert "3,000" in ui.result_card_html(3000, "Walking")


def test_card_activity_escaped():
    html = ui.result_card_html(10, "<script>x</script>")
    assert "<script>" not in html and "&lt;script&gt;" in html


def test_accent_is_hex_color():
    assert ui.ACCENT.startswith("#") and len(ui.ACCENT) == 7


def test_card_tiny_value_shows_less_than_one_not_zero():
    html = ui.result_card_html(0.4, "Walking")
    assert "&lt;1" in html
    assert ">0<" not in html
