"""Six archetype decks built by hand (Yawgmoth aristocrats, Niv-Mizzet spellslinger, Reyav voltron, Lord Windgrace lands,
Muldrotha graveyard, Lathril elves) against what Underdeck did: reportes/arquetipos/catalogo_reglas_rotas.md. Each test
is a FAMILY of error (F1-F12), checked with general invariants over builds and analyses, not card by card."""
from __future__ import annotations

from collections import Counter
from pathlib import Path

import pytest

from commander_builder import bracket as br
from commander_builder.collection import parse_deck
from commander_builder.engine import (DUD_REASONS, effective_cmc, fetch_types, land_condition_met, own_board_plan,
                                      plan_targets, rec_land_count, self_conflict, unmet_need)
from commander_builder.roles import commander_profile, is_haymaker, tag_card

DECKS = Path(__file__).parent / "decks"
ARCH = {"yawg": "Yawgmoth, Thran Physician", "niv": "Niv-Mizzet, Parun", "reyav": "Reyav, Master Smith",
        "windgrace": "Lord Windgrace", "muldrotha": "Muldrotha, the Gravetide", "lathril": "Lathril, Blade of the Elves"}


def deck_of(key: str) -> Counter:
    deck, _ = parse_deck((DECKS / f"{key}.txt").read_text())
    return deck


# ---------------------------------------------------------------- F11: Scryfall objects that share a name
@pytest.mark.parametrize("name", ["Savage Lands", "Inferno", "Pick Your Poison", "Blink", "Red Herring", "Cunning",
                                  "Earth Rumble", "Pym Particles"])
def test_names_resolve_to_the_legal_card(db, name):
    c = db.get(name)
    assert c and c.legal and c.type_line != "Card", name


# ---------------------------------------------------------------- F4: same effect, other wording
@pytest.mark.parametrize("name,role", [("Shriekmaw", "removal"), ("Hostage Taker", "removal"), ("Grave Pact", "removal"),
                                       ("Overwhelming Stampede", "wincon"), ("Elvish Rejuvenator", "ramp"),
                                       ("Fog", "protection"), ("Spore Frog", "protection"),
                                       ("Bolas's Citadel", "draw"), ("Future Sight", "draw")])
def test_canonical_role_cards(db, name, role):
    c = db.get(name)
    tag_card(c)
    assert role in c.tags["roles"], (name, c.tags["roles"])


# ---------------------------------------------------------------- F5: the cost you actually pay
@pytest.mark.parametrize("name,cmc", [("Mulldrifter", 3), ("Shriekmaw", 2), ("Solitude", 1), ("Echo of Eons", 4)])
def test_effective_cost(db, name, cmc):
    assert effective_cmc(db.get(name)) == cmc


# ---------------------------------------------------------------- F1/F2: what the commander's plan really is
def test_commander_profiles_read_the_plan_not_incidental_text(db):
    p = commander_profile(db.get(ARCH["yawg"]))
    assert not p["typal"], p["typal"]  # "protection from Humans" is not a Human deck
    assert p["themes"]["aristocrats"]["payoff"] >= 1.5
    p = commander_profile(db.get(ARCH["windgrace"]))
    assert "Cat" not in p["typal"] and "landfall" in p["themes"]  # the −11 Cat Warriors are not the plan
    p = commander_profile(db.get(ARCH["niv"]))
    assert p["themes"]["spellslinger"]["payoff"] >= 1.5  # "whenever a player casts"
    p = commander_profile(db.get(ARCH["muldrotha"]))
    assert p["themes"]["permanent_recast"]["payoff"] >= 1.5
    p = commander_profile(db.get(ARCH["reyav"]))
    assert p["themes"]["voltron"]["payoff"] >= 1.5
    p = commander_profile(db.get(ARCH["lathril"]))
    assert "Elf" in p["typal"] and "lifegain" not in p["themes"]  # a drain's "you gain 10 life" isn't lifegain


# ---------------------------------------------------------------- F7: lands, which and how many
def test_fetches_need_a_type_the_deck_has(db):
    assert fetch_types(db.get("Windswept Heath")) == {"W", "G"}
    assert fetch_types(db.get("Evolving Wilds")) == set("WUBRG")
    assert fetch_types(db.get("Sacred Foundry")) is None


def test_conditional_lands_need_their_engine(db):
    assert not land_condition_met(db.get("Aether Hub"), [])
    assert not land_condition_met(db.get("Spire of Industry"), [db.get("Sol Ring")])
    assert land_condition_met(db.get("Sacred Foundry"), [])


def test_land_count_follows_the_plan(db):
    elves = [db.get(n) for n in ("Llanowar Elves", "Elvish Mystic", "Fyndhorn Elves", "Boreal Druid", "Elves of Deep Shadow",
                                 "Arbor Elf", "Elvish Archdruid", "Priest of Titania", "Wirewood Channeler")]
    for c in elves:
        tag_card(c)
    assert rec_land_count(4, 2.8, elves) < rec_land_count(4, 2.8, [])  # dorks are mana sources too
    lands = commander_profile(db.get(ARCH["windgrace"]))
    assert rec_land_count(4, 2.8, [], lands) >= rec_land_count(4, 2.8, []) + 3


@pytest.mark.parametrize("key", list(ARCH))
def test_analysis_land_count_respects_the_plan(engine, key):
    a = engine.analyze(deck_of(key), None, 4)
    if key in ("windgrace", "lathril"):
        assert not any("tierras" in w.lower() for w in a["weaknesses"]), a["weaknesses"]


# ---------------------------------------------------------------- F8: protection by commander type
def test_creature_protection_does_nothing_for_a_planeswalker_commander(engine):
    a = engine.analyze(deck_of("windgrace"), None, 4)
    ins = {c.card.name for _, c, *_ in a["swaps"]}
    assert not ins & {"Swiftfoot Boots", "Lightning Greaves"}, ins
    r = engine.build(ARCH["windgrace"], 4, with_upgrades=False)
    assert not {p.card.name for p in r.picks} & {"Swiftfoot Boots", "Lightning Greaves"}


# ---------------------------------------------------------------- F9: bracket estimate
def test_an_equipment_deck_with_a_combo_is_not_cedh(engine):
    a = engine.analyze(deck_of("reyav"), None, 4)
    assert a["bracket_estimate"] < 5


# ---------------------------------------------------------------- F10: suggestions against the plan
def test_own_board_plans_want_few_wraths(db):
    for key in ("reyav", "lathril", "yawg"):
        p = commander_profile(db.get(ARCH[key]))
        assert own_board_plan(p), key
        assert plan_targets({"wipe": 3}, p)["wipe"] == 1
    assert not own_board_plan(commander_profile(db.get(ARCH["niv"])))


def test_exiling_your_own_graveyard_vs_recursion(engine, db):
    deck = [db.get(n) for n in ("Eternal Witness", "Regrowth", "Animate Dead", "Reanimate")]
    for c in deck:
        tag_card(c)
    assert self_conflict(db.get("Bojuka Bog"), deck, frozenset("BUG")) == ""  # it targets any player: a choice
    assert not self_conflict(db.get("Necropotence"), deck, frozenset("BUG"))  # a few Regrowths: Necro is fine
    a = engine.analyze(deck_of("muldrotha"), None, 4)  # Muldrotha lives in its graveyard: Necro exiles its fuel
    engine.bracket = 4
    assert "own_gy" in engine.score(db.get("Necropotence"), a["profile"]).reasons
    assert "Necropotence" not in {c.card.name for _, c, *_ in a["swaps"]}


@pytest.mark.parametrize("key", list(ARCH))
@pytest.mark.parametrize("bracket", [4, 5])
def test_analysis_swaps_keep_the_plan(engine, key, bracket):
    """General invariant over the six archetypes: what comes in never hurts the deck, never is a dud, never needs a
    density the deck doesn't have, and a wrath only comes into a board deck if it's one-sided."""
    deck = deck_of(key)
    a = engine.analyze(deck, None, bracket)
    deck_cards = [p.card for p in a["picks"]]
    basics = Counter({p.card.name: deck[p.card.name] for p in a["picks"] if "Basic" in p.card.type_line})
    nonbasics = sum(1 for p in a["picks"] if p.card.is_land and "Basic" not in p.card.type_line)
    for _, c, *_ in a["swaps"]:
        assert not self_conflict(c.card, deck_cards, a["profile"]["identity"], nonbasics), (key, c.card.name)
        assert not set(c.reasons) & DUD_REASONS, (key, c.card.name)
        assert "own_board" not in c.reasons and "creature_prot" not in c.reasons, (key, c.card.name)
        assert not unmet_need(c.card, deck_cards, basics), (key, c.card.name)


# ---------------------------------------------------------------- F6: payoffs need the density they scale with
@pytest.mark.parametrize("key", ["yawg", "windgrace", "reyav"])
def test_builds_have_what_their_payoffs_scale_with(builds, key):
    r = builds(ARCH[key], 4)
    cards = [p.card for p in r.picks] + list(r.commanders)
    for p in r.picks:
        if p.forced_by != "combo":
            assert not unmet_need(p.card, cards, r.basics), (key, p.card.name)
        if fetch_types(p.card) is not None:
            assert fetch_types(p.card) & set(r.identity), (key, p.card.name)
        if p.card.is_land:
            assert land_condition_met(p.card, cards), (key, p.card.name)


# ---------------------------------------------------------------- F12: picking a theme by hand
@pytest.mark.parametrize("key,theme", [("lathril", "typal:Elf"), ("reyav", "voltron"), ("yawg", "aristocrats")])
def test_choosing_a_theme_never_gives_fewer_theme_cards(engine, builds, key, theme):
    def count(r):
        if theme.startswith("typal:"):
            return sum(theme[6:] in p.card.type_line for p in r.picks)
        return sum(theme in p.reasons for p in r.picks)
    free = builds(ARCH[key], 4)
    chosen = engine.build(ARCH[key], 4, with_upgrades=False, themes=[theme])
    assert count(chosen) >= count(free) - 1, (count(chosen), count(free))


# ---------------------------------------------------------------- Lucas (2026-12-06): Void Winnower / Citadel in The Rani
def test_a_hard_cast_nine_drop_is_no_haymaker_in_fair_brackets(engine, db):
    """Void Winnower entered The Rani B4 as "stax, haymaker": a 9-mana body skipped the curve penalty and got the stax
    lift. Hard-cast in a low-curve goad deck it does nothing on time."""
    prof = commander_profile(db.get("The Rani"))
    prof["identity"], prof["tourney"] = frozenset("UBR"), {}
    engine.bracket = 4
    vw = engine.score(db.get("Void Winnower"), prof)
    assert "haymaker" not in vw.reasons
    assert vw.score < engine.score(db.get("Opposition Agent"), prof).score - 2
    assert is_haymaker(db.get("Craterhoof Behemoth"))  # a real game-ender keeps it


@pytest.mark.parametrize("bracket", [3, 4])
@pytest.mark.parametrize("key", ["yawg", "niv", "reyav"])
def test_no_hard_cast_eight_drop_bodies(builds, key, bracket):
    r = builds(ARCH[key], bracket)
    big = [p.card.name for p in r.picks if p.card.is_creature and effective_cmc(p.card) >= 8 and p.forced_by != "combo"]
    assert not big, big


def test_an_optional_exile_is_no_conflict(db):
    deck = [db.get(n) for n in ("Eternal Witness", "Regrowth", "Animate Dead", "Reanimate")]
    for c in deck:
        tag_card(c)
    assert not self_conflict(db.get("Currency Converter"), deck, frozenset("BUG"))
