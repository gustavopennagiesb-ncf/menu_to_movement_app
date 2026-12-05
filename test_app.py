from app import minutes_needed


def test_minutes_needed():
    # 560 kcal at MET 8 and 70 kg: 560 / (8 * 70) * 60 = 60 minutes
    assert minutes_needed(560, 8, 70) == 60


def test_big_mac_jogging():
    # Big Mac 2018 (about 540 kcal), jogging MET 7, 70 kg -> about 66 minutes
    assert round(minutes_needed(540, 7, 70)) == 66
