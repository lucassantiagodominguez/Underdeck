"""Bracket rules follow the official Commander Brackets (Wizards, beta update 21/10/2025)."""
from commander_builder import bracket as br


def test_bracket3_has_no_tutor_cap():
    # Wizards removed the tutor restrictions from every bracket on 21/10/2025: the efficient tutors are Game Changers
    assert br.RULES[3]["max_tutors"] >= 99


def test_bracket3_keeps_the_other_limits():
    r = br.RULES[3]
    assert r["max_game_changers"] == 3 and not r["allow_mld"] and not r["allow_two_card_combos"]
