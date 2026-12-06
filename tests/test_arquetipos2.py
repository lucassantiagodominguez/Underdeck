"""Second batch of hand-built archetypes (Lavinia stax, Hamza counters, Jinnie Fay tokens, Sharuum artifacts + combo, Zur
enchantress, Kynaios group hug) against Underdeck: reportes/arquetipos/tanda2/catalogo_reglas_rotas_2.md. One test per
FAMILY (N1-N8), as general invariants over the six lists, in both modes (build and analysis)."""
from __future__ import annotations

from collections import Counter
from pathlib import Path

import pytest

from commander_builder import combos as cb
from commander_builder.collection import parse_deck
from commander_builder.engine import (DUD_REASONS, plan_targets, scaling_needs, self_conflict, stax_victims, tutor_finds,
                                      unmet_need)
from commander_builder.roles import commander_profile, instant_speed, tag_card

DECKS = Path(__file__).parent / "decks"
ARCH = {"lavinia": "Lavinia, Azorius Renegade", "hamza": "Hamza, Guardian of Arashin", "jinnie": "Jinnie Fay, Jetmir's Second",
        "sharuum": "Sharuum the Hegemon", "zur": "Zur the Enchanter", "kynaios": "Kynaios and Tiro of Meletis"}


def deck_of(key: str) -> Counter:
    deck, _ = parse_deck((DECKS / f"{key}.txt").read_text())
    return deck


@pytest.fixture(scope="module")
def analyses(engine, combos_loaded):
    cache = {}

    def get(key, bracket):
        if (key, bracket) not in cache:
            cache[key, bracket] = engine.analyze(deck_of(key), ARCH[key], bracket)
        return cache[key, bracket]
    return get


# ---------------------------------------------------------------- N1: type themes by type line
def test_an_enchantment_is_an_enchantment_for_zur(analyses):
    a = analyses("zur", 4)
    by = {p.card.name: p for p in a["picks"]}
    for n in ("Battle Mastery", "Nighthowler", "Paradox Haze", "Eaten by Piranhas"):
        assert by[n].synergy > 0, n
    enchant = [p for p in a["picks"] if "Enchantment" in p.card.type_line and not p.card.is_land]
    assert all(p.synergy > 0 for p in enchant), [p.card.name for p in enchant if p.synergy <= 0]


# ---------------------------------------------------------------- N2: instant speed
@pytest.mark.parametrize("name,fast", [("Cast Out", True), ("Eaten by Piranhas", True), ("Glen Elendra Archmage", True),
                                       ("Counterspell", True), ("Swords to Plowshares", True), ("Doom Blade", True),
                                       ("Ravenous Chupacabra", False), ("Damnation", False)])
def test_instant_speed(db, name, fast):
    assert instant_speed(db.get(name)) is fast


def test_flash_interaction_is_not_called_sorcery_speed(engine, analyses):
    a = analyses("zur", 4)
    for p in a["picks"]:
        if instant_speed(p.card):
            assert "Es interacción a velocidad de conjuro." not in engine.why_weak(p, a["profile"], 6.0), p.card.name


# ---------------------------------------------------------------- N3: filtered tutors and payoffs need targets
def test_filtered_cards_declare_what_they_need(db):
    for n in ("Edgewall Innkeeper", "Skullclamp", "Mystical Tutor", "Enlightened Tutor"):
        c = db.get(n)
        tag_card(c)
        assert scaling_needs(c), n
    assert not scaling_needs(tag_card(db.get("Demonic Tutor")))
    creatures = [db.get(n) for n in ("Llanowar Elves", "Grizzly Bears", "Hill Giant", "Craw Wurm", "Gray Ogre", "Elvish Mystic",
                                     "Fyndhorn Elves", "Wood Elves")]
    assert unmet_need(tag_card(db.get("Mystical Tutor")), creatures)
    assert unmet_need(tag_card(db.get("Edgewall Innkeeper")), creatures)


@pytest.mark.parametrize("key", list(ARCH))
@pytest.mark.parametrize("bracket", [4, 5])
def test_suggestions_have_their_targets(analyses, key, bracket):
    a = analyses(key, bracket)
    cards = [p.card for p in a["picks"]]
    deck = deck_of(key)
    basics = Counter({p.card.name: deck[p.card.name] for p in a["picks"] if "Basic" in p.card.type_line})
    for _, c, *_ in a["swaps"]:
        assert not unmet_need(c.card, cards, basics), (key, c.card.name)
        assert not set(c.reasons) & DUD_REASONS, (key, c.card.name)
        if "tutor" in c.card.tags["roles"] and not tutor_finds(c.card, None):
            assert sum(tutor_finds(c.card, d) for d in cards) >= 6, (key, c.card.name)


# ---------------------------------------------------------------- N4: a lock that hits you harder than the table
def test_symmetric_stax_measures_your_own_deck(db):
    noncreature = [tag_card(db.get(n)) for n in ("Sol Ring", "Arcane Signet", "Mind Stone", "Counterspell", "Brainstorm",
                                                 "Ponder", "Preordain", "Swords to Plowshares", "Path to Exile", "Rhystic Study",
                                                 "Mystic Remora", "Smothering Tithe", "Esper Sentinel", "Fact or Fiction",
                                                 "Cyclonic Rift", "Dovin's Veto", "Mana Drain", "Force of Will", "Swan Song",
                                                 "Lightning Greaves", "Talisman of Progress", "Azorius Signet")]
    assert stax_victims(tag_card(db.get("Collector Ouphe")))
    assert stax_victims(tag_card(db.get("Linvala, Keeper of Silence"))) is None  # only opponents' creatures
    rocks = noncreature + [tag_card(db.get(n)) for n in ("Fellwar Stone", "Thought Vessel", "Coldsteel Heart", "Mind Stone",
                                                          "Hedron Archive", "Worn Powerstone")]
    assert self_conflict(tag_card(db.get("Stony Silence")), rocks, frozenset("WU"))
    assert self_conflict(tag_card(db.get("Collector Ouphe")), rocks, frozenset("WU"))
    assert not self_conflict(tag_card(db.get("Collector Ouphe")), noncreature[3:], frozenset("WU"))


def test_group_hug_doesnt_cut_its_own_draw(engine, db):
    prof = commander_profile(db.get(ARCH["kynaios"]))
    prof["identity"], prof["tourney"] = frozenset("WURG"), {}
    engine.bracket = 4
    assert "anti_hug" in engine.score(db.get("Spirit of the Labyrinth"), prof).reasons
    assert "anti_hug" in engine.score(db.get("Narset, Parter of Veils"), prof).reasons


# ---------------------------------------------------------------- N5: the stax family
@pytest.mark.parametrize("name", ["Kataki, War's Wage", "Hushbringer", "Torpor Orb", "Teferi, Mage of Zhalfir",
                                  "Remorseful Cleric", "Root Maze", "Damping Sphere", "Rule of Law", "Cursed Totem"])
def test_stax_pieces(db, name):
    assert "stax" in tag_card(db.get(name)).tags["roles"]


@pytest.mark.parametrize("name", ["Grizzly Bears", "Llanowar Elves", "Counterspell", "Sol Ring"])
def test_not_stax(db, name):
    assert "stax" not in tag_card(db.get(name)).tags["roles"]


def test_a_stax_commander_wants_stax(analyses):
    a = analyses("lavinia", 4)
    assert a["profile"]["themes"]["stax"]["payoff"] >= 1.5
    nonland = [p for p in a["picks"] if not p.card.is_land]
    assert sum(p.synergy > 0 for p in nonland) >= 25


# ---------------------------------------------------------------- N6: infinite triggers + the card that cashes them
def test_infinite_triggers_with_a_drain_win(db, combos_loaded):
    names = ["Phyrexian Metamorph", "Marionette Apprentice"]
    r = cb.find_combos(names, [ARCH["sharuum"]])
    out = cb.chain_lines(r["included"], [db.get(n) for n in names], [db.get(ARCH["sharuum"])])
    assert any(k.wins and "Marionette Apprentice" in k.cards for k in out)


def test_sharuum_analysis_counts_its_combo(analyses):
    a = analyses("sharuum", 4)
    assert any(k.wins for k in a["combos"])
    assert a["role_counts"]["wincon"] >= 1


@pytest.mark.parametrize("name", ["Blood Artist", "Zulaport Cutthroat", "Marionette Apprentice", "Disciple of the Vault"])
def test_death_drain_payoffs(db, name):
    assert cb.TRIGGER_PAYOFF_RE["infinite death triggers"].search(db.get(name).oracle_text)


# ---------------------------------------------------------------- N7 (+F1 repeats): what the commander's plan is
def test_tanda2_profiles(db):
    p = commander_profile(db.get(ARCH["kynaios"]))
    assert p["themes"]["wheels"]["payoff"] >= 1.5  # group hug: what it hands out is the plan
    p = commander_profile(db.get(ARCH["jinnie"]))
    assert p["themes"]["tokens"]["payoff"] >= 1.5 and not p["typal"]  # its Cats/Dogs replace tokens: not a tribe
    p = commander_profile(db.get(ARCH["hamza"]))
    assert "tokens" not in p["themes"]  # "for each creature you control with a +1/+1 counter" isn't tokens
    p = commander_profile(db.get(ARCH["zur"]))
    assert p["themes"]["enchantments"]["payoff"] >= 1.5  # it tutors enchantments
    p = commander_profile(db.get(ARCH["sharuum"]))
    assert p["themes"]["artifacts"]["payoff"] >= 1.5  # it returns artifacts


def test_group_hug_engine_is_on_plan(analyses):
    a = analyses("kynaios", 4)
    by = {p.card.name: p for p in a["picks"]}
    for n in ("Echo of Eons", "Prosperity", "Kwain, Itinerant Meddler"):
        if n in by:
            assert by[n].synergy > 0, n


# ---------------------------------------------------------------- N8: quotas that follow the plan
def test_low_curve_cheap_commander_needs_little_ramp(analyses):
    a = analyses("lavinia", 4)
    assert a["targets"]["ramp"] <= 8


def test_drawing_is_the_plan_no_draw_credit(analyses):
    a = analyses("kynaios", 4)
    assert a["targets"]["draw"] >= 10
    assert not any("ya da robo" in n for n in a["strengths"] + a["weaknesses"])


def test_counterspells_protect_a_commander_that_isnt_the_win(db, analyses):
    a = analyses("zur", 4)
    assert a["targets"]["protection"] <= 1


def test_commander_loop_plus_payoff_ranks_as_commander_plus_one(db, combos_loaded):
    from commander_builder.engine import combo_order
    names = ["Phyrexian Metamorph", "Marionette Apprentice"]
    r = cb.find_combos(names, [ARCH["sharuum"]])
    line = next(k for k in cb.chain_lines(r["included"], [db.get(n) for n in names], [db.get(ARCH["sharuum"])]) if k.wins)
    two = cb.Combo(id="x", cards=("Demonic Consultation", "Thassa's Oracle"), produces=("Win the game",),
                   mana_value_needed=2, bracket_tag="", description="")
    cmds = {ARCH["sharuum"]}
    assert combo_order(line, cmds, 0) < combo_order(two, cmds, 5)
    assert line.group == "Comandante + 1 carta + payoff"


def test_build_brings_the_commander_loop_and_its_payoff(db, combos_loaded):
    """Lucas (6/12): the B4 build has to bring Sharuum + Metamorph by itself, with the card that makes it win, even when
    Commander Spellbook doesn't list the three together."""
    from commander_builder.collection import Collection
    from commander_builder.engine import Engine
    pool = [c for c in db.cards if c.legal and set(c.color_identity) <= set("WUB")]
    listed = cb.find_combos([c.name for c in pool], [ARCH["sharuum"]])["included"]
    drop = {n for k in listed if ARCH["sharuum"] in k.cards for n in k.cards} - {ARCH["sharuum"], "Phyrexian Metamorph"}
    drop |= {c.name for c in pool if any(p.search(c.oracle_text or "") for p in cb.TRIGGER_PAYOFF_RE.values())} - {"Marionette Apprentice"}
    col = Collection(db)
    col.add(Counter({c.name: 1 for c in pool if c.name not in drop}))
    r = Engine(db, col, log=lambda m: None).build(ARCH["sharuum"], 4, with_upgrades=False)
    assert any(k.wins and {"Phyrexian Metamorph", "Marionette Apprentice"} <= set(k.cards) for k in r.combos)
    assert {"Phyrexian Metamorph", "Marionette Apprentice"} <= {p.card.name for p in r.picks}
