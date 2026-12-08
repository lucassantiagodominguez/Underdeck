"""River Song and Tawnos (Lucas 8/12: "no entiende a River Song, me arma cualquier cosa"; "a Tawnos tampoco").

Families, not cards:
- a commander that cashes in on what the OPPONENTS do (River Song: they scry, surveil or search) wants what makes them do
  it; the verbs in that trigger aren't its own plan (no self-mill because the text says "surveils");
- drawing from the bottom of the library wants what sets up the bottom (scry, graveyard → bottom), not dig spells;
- damage equal to the commander's OWN power isn't a big-creatures plan;
- copying abilities of artifacts wants artifacts with real abilities, not plain rocks; a commander's own haste isn't an
  attack plan;
- EDHREC's synergy for the commander (its own cards, not staples) pushes the key cards and teaches the plan when the
  rules miss it (Lucas: "lo online define el plan y marca las cartas clave; las reglas eligen el resto")."""
from __future__ import annotations

import pytest

from commander_builder.roles import PICKABLE_THEMES, THEME_LABEL, commander_profile, synergy, tag_card


def themes(db, name):
    c = db.get(name)
    assert c, name
    return tag_card(c).tags["themes"]


def test_river_song_profile(db):
    p = commander_profile(db.get("River Song"))["themes"]
    assert p["opp_search"]["payoff"] and p["bottom"]["payoff"]
    assert "graveyard" not in p  # "whenever an opponent ... surveils" isn't self-mill
    assert "big_power" not in p  # its damage is ITS power


@pytest.mark.parametrize("name", ["Field of Ruin", "Ghost Quarter", "Path to Exile", "Cleansing Wildfire", "Eager Construct",
                                  "Krenko's Buzzcrusher", "Demolition Field", "Assassin's Trophy"])
def test_makes_opponents_search_or_scry(db, name):
    assert (themes(db, name).get("opp_search") or {}).get("enabler"), name


@pytest.mark.parametrize("name", ["Evolving Wilds", "Cultivate", "Demonic Tutor", "Scalding Tarn"])
def test_own_search_is_not_spoilers(db, name):
    assert not (themes(db, name).get("opp_search") or {}).get("enabler"), name


@pytest.mark.parametrize("name", ["Tomb Trawler", "Junktroller", "Conjurer's Bauble", "Preordain", "Spell Crumple"])
def test_sets_up_the_bottom(db, name):
    assert (themes(db, name).get("bottom") or {}).get("enabler"), name


@pytest.mark.parametrize("name", ["Impulse", "Ponder"])
def test_dig_spells_dont_set_up_the_bottom(db, name):  # the cards you passed on go there, and you'd draw them next
    assert not (themes(db, name).get("bottom") or {}).get("enabler"), name


def test_river_song_values_its_plan_over_generic_cards(db):
    prof = commander_profile(db.get("River Song"))
    for good in ("Field of Ruin", "Tomb Trawler", "Eager Construct", "Geomancer's Gambit"):
        assert synergy(db.get(good), prof)[0] > 0, good
    for meh in ("Impulse", "Evolving Wilds", "Craterhoof Behemoth"):
        assert synergy(db.get(meh), prof)[0] == 0, meh


def test_tawnos_profile(db):
    p = commander_profile(db.get("Tawnos, Urza's Apprentice"))
    assert p["themes"]["artifacts"]["payoff"] and p["themes"]["artifacts"].get("abilities")
    assert "attack" not in p["themes"]  # its own haste isn't a plan


def test_tawnos_wants_artifacts_with_abilities(db):
    prof = commander_profile(db.get("Tawnos, Urza's Apprentice"))
    copyable = synergy(db.get("Clock of Omens"), prof)[0]
    assert copyable > synergy(db.get("Mind Stone"), prof)[0] - 0.01
    assert copyable > synergy(db.get("Darksteel Ingot"), prof)[0]  # a mana ability can't be copied


def test_new_pickable_themes_have_labels():
    for t in ("storm", "mill", "infect", "superfriends", "group_slug", "vehicles", "bottom", "opp_search", "artifacts", "spellslinger"):
        assert t in PICKABLE_THEMES and t in THEME_LABEL, t


@pytest.mark.parametrize("name,theme", [("Grapeshot", "storm"), ("Brain Freeze", "storm"), ("Jace's Erasure", "mill"),
                                        ("Glistener Elf", "infect"), ("The Chain Veil", "superfriends"),
                                        ("Impact Tremors", "group_slug"), ("Smuggler's Copter", "vehicles")])
def test_new_themes_read(db, name, theme):
    assert themes(db, name).get(theme), name


def test_edhrec_slug():
    from commander_builder.edhrec_meta import slug
    assert slug(["River Song"]) == "river-song"
    assert slug(["Tawnos, Urza's Apprentice"]) == "tawnos-urzas-apprentice"
    assert slug(["Tymna the Weaver", "Thrasios, Triton Hero"]) == "thrasios-triton-hero-tymna-the-weaver"


def test_edhrec_key_cards_push_and_teach(db, everything):
    """With EDHREC data for the commander (offline here: injected), its key cards get a push and its plan is learned
    from what they DO, never from their card type (River Song's key cards are artifacts, it isn't an artifacts deck)."""
    from commander_builder.engine import Engine, learn_plan
    e = Engine(db, everything, log=lambda m: None)
    e.bracket = 4
    prof = commander_profile(db.get("River Song"))
    prof["identity"] = frozenset("UR")
    base = e.score(db.get("Timestream Navigator"), prof)
    prof["edhrec"] = {"Timestream Navigator": 0.8}
    pushed = e.score(db.get("Timestream Navigator"), prof)
    assert "edhrec" in pushed.reasons and pushed.score > base.score + 2
    river = {n: 0.6 for n in ("Tomb Trawler", "Junktroller", "Conjurer's Bauble", "Reito Lantern", "Soldevi Digger",
                              "Tel-Jilad Stylus", "Hoverstone Pilgrim", "Myr Custodian", "Eager Construct", "Hired Giant")}
    learned, _ = learn_plan(dict(prof, edhrec=river), db)
    assert "artifacts" not in learned["themes"]
    burn = {n: 0.6 for n in ("Grapeshot", "Brain Freeze", "Empty the Warrens", "Tendrils of Agony", "Aetherflux Reservoir",
                             "Mind's Desire", "Ral, Crackling Wit", "Galvanic Relay", "Haze of Rage", "Temporal Fissure")}
    learned, notes = learn_plan(dict(prof, edhrec=burn), db)
    assert "storm" in learned["themes"] and notes
