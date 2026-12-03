"""What the engine understands about single cards and commanders. Each case is a bug Lucas found or a known pitfall."""
from __future__ import annotations

import pytest

from commander_builder.roles import commander_profile, is_haymaker, tag_card


def roles(db, name):
    c = db.get(name)
    assert c, name
    return tag_card(c).tags["roles"]


@pytest.mark.parametrize("name", ["Arcane Signet", "Izzet Signet", "Sol Ring", "Birds of Paradise", "Grim Monolith",
                                  "Coalition Relic", "Cultivate", "Dockside Extortionist", "Mind Stone"])
def test_ramp(db, name):
    assert "ramp" in roles(db, name)


@pytest.mark.parametrize("name", ["Arcum's Astrolabe", "Chromatic Sphere"])
def test_mana_filters_are_not_ramp(db, name):  # pay 1, get 1
    assert "ramp" not in roles(db, name)


def test_spellseeker_is_a_tutor_not_stax(db):
    r = roles(db, "Spellseeker")
    assert "tutor" in r and "stax" not in r


@pytest.mark.parametrize("name", ["Craterhoof Behemoth", "Overrun", "Expropriate", "Blightsteel Colossus"])
def test_haymakers(db, name):
    assert is_haymaker(db.get(name))


@pytest.mark.parametrize("name", ["Drannith Magistrate", "Sol Ring", "Hammer Mage"])
def test_not_haymakers(db, name):
    assert not is_haymaker(db.get(name))


def profile(db, *names):
    return commander_profile(*[db.get(n) for n in names])


def test_atla_puts_creatures_into_play(db):
    p = profile(db, "Atla Palani, Nest Tender")
    assert p["cheat"] and p["cheat"]["kind"] == "library"


def test_admiral_brass_is_pirate_tribal(db):
    p = profile(db, "Admiral Brass, Unsinkable")
    assert "Pirate" in p["typal"] and p["cheat"] and p["cheat"]["fixed_pt"]


@pytest.mark.parametrize("cmd,types", [("Kaalia of the Vast", {"Angel", "Demon", "Dragon"}), ("Edgar Markov", {"Vampire"}),
                                       ("Krenko, Mob Boss", {"Goblin"})])
def test_typal(db, cmd, types):
    assert types <= profile(db, cmd)["typal"]


def test_selvala_cares_about_power(db):
    assert profile(db, "Selvala, Heart of the Wilds")["themes"]["big_power"]["payoff"]


def test_judith_is_aristocrats(db):
    assert "aristocrats" in profile(db, "Judith, the Scourge Diva")["themes"]


# ------------------------------------------------------------ scores: with this commander, this card beats that one
@pytest.mark.parametrize("cmd,better,worse", [
    ("Selvala, Heart of the Wilds", "Phyrexian Soulgorger", "Kalonian Tusker"),   # 8/8 for 3 vs 3/3 for 2
    ("Atla Palani, Nest Tender", "Blightsteel Colossus", "Elvish Mystic"),         # cheated in, cost doesn't matter
    ("Admiral Brass, Unsinkable", "Malcolm, Alluring Scoundrel", "Ornithopter"),   # a Pirate in a Pirate deck
])
def test_commander_changes_card_value(engine, cmd, better, worse):
    engine.bracket = 4
    p = profile(engine.db, cmd)
    assert engine.score(engine.db.get(better), p).score > engine.score(engine.db.get(worse), p).score


def test_snow_cost_is_penalized(engine):
    engine.bracket = 5
    p = profile(engine.db, "Thrasios, Triton Hero", "Tymna the Weaver")
    assert engine.score(engine.db.get("Arcum's Astrolabe"), p).score < engine.score(engine.db.get("Arcane Signet"), p).score
