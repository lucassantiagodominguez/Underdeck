"""The Rani B4 (Lucas, 2026-12-06): a hand-built goad + clues list against what Underdeck did. Each test is one FAMILY of
error from that report (reportes/rani_goad_b4.md), checked both when building from scratch and when analyzing a deck."""
from __future__ import annotations

from collections import Counter

import pytest

from commander_builder.engine import DUD_REASONS, add_deck_themes, pick_roles, self_conflict
from commander_builder.roles import commander_profile, synergy, tag_card

RANI = "The Rani"

# the hand-built list (only cards Lucas owns): goad engine, pump for goaded creatures, clue payoffs, pillowfort/monarch
RANI_B4 = """1 The Rani
1 Sol Ring
1 Arcane Signet
1 Fellwar Stone
1 Mind Stone
1 Talisman of Dominance
1 Talisman of Indulgence
1 Talisman of Creativity
1 Dimir Signet
1 Laser Screwdriver
1 Disrupt Decorum
1 The Sound of Drums
1 Kardur, Doomscourge
1 Bjorna, Nightfall Alchemist
1 The Master, Mesmerist
1 Renegade Silent
1 War's Toll
1 Vow of Lightning
1 Temur Battle Rage
1 Invigorated Rampage
1 Mob Rule
1 Propaganda
1 Marchesa's Decree
1 Court of Ire
1 Mirkwood Bats
1 Marionette Apprentice
1 Reckless Fireweaver
1 Nadier's Nightblade
1 Sage of Lat-Nam
1 Deadly Dispute
1 Rhystic Study
1 Mystic Remora
1 The One Ring
1 Night's Whisper
1 Brainstorm
1 Preordain
1 Fact or Fiction
1 Demonic Tutor
1 Vampiric Tutor
1 Mystical Tutor
1 Demonic Consultation
1 Thassa's Oracle
1 Counterspell
1 Arcane Denial
1 Force of Will
1 Force of Negation
1 Pact of Negation
1 An Offer You Can't Refuse
1 Feed the Swarm
1 Infernal Grasp
1 Go for the Throat
1 Bitter Triumph
1 Snuff Out
1 Chaos Warp
1 Abrade
1 Toxic Deluge
1 Cyclonic Rift
1 Swiftfoot Boots
1 Lightning Greaves
1 Deflecting Swat
1 Siren Stormtamer
1 Orcish Bowmasters
1 Opposition Agent
1 Dauthi Voidwalker
1 Ragavan, Nimble Pilferer
1 Notion Thief
1 Command Tower
1 Exotic Orchard
1 City of Brass
1 Ancient Tomb
1 Steam Vents
1 Sulfur Falls
1 Dragonskull Summit
1 Drowned Catacomb
1 Shivan Reef
1 Underground River
1 Sulfurous Springs
1 Morphic Pool
1 Luxury Suite
1 Stormcarved Coast
1 Shipwreck Marsh
1 Haunted Ridge
1 Choked Estuary
1 Foreboding Ruins
1 Frostboil Snarl
1 Fiery Islet
1 River of Tears
1 Darkwater Catacombs
1 Shadowblood Ridge
1 Spire of Industry
1 Arid Mesa
3 Island
3 Swamp
3 Mountain
"""


def prof(db, *names):
    return commander_profile(*[db.get(n) for n in names])


def roles(db, name):
    return tag_card(db.get(name)).tags["roles"]


def themes(db, name):
    return tag_card(db.get(name)).tags["themes"]


# ---------------------------------------------------------------- 1. what the commander does
def test_rani_is_goad_and_clues_not_tokens_or_enchantments(db):
    """Mark of the Rani is an aura TOKEN on someone else's creature: not a tokens or enchantments plan.
    "Investigate" makes clues: an artifact-token plan."""
    p = prof(db, RANI)
    assert {"goad", "artifact_tokens"} <= set(p["themes"])
    assert not {"tokens", "enchantments", "voltron"} & set(p["themes"])
    assert p["goad_damage"] and p["goaded_payoff"]


def test_real_token_commanders_keep_their_token_plan(db):
    assert "tokens" in prof(db, "Krenko, Mob Boss")["themes"]


@pytest.mark.parametrize("name", ["Hard Evidence", "Thraben Inspector", "Tamiyo's Journal", "Trail of Evidence"])
def test_investigate_makes_artifact_tokens(db, name):
    assert (themes(db, name).get("artifact_tokens") or {}).get("enabler"), name


@pytest.mark.parametrize("name", ["Mirkwood Bats", "Marionette Apprentice", "Reckless Fireweaver", "Sage of Lat-Nam",
                                  "Bjorna, Nightfall Alchemist", "Deadly Dispute", "Nadier's Nightblade"])
def test_clue_payoffs(db, name):
    """What turns a clue into more than "{2}: draw": drains, damage, free draws, more goad."""
    assert "artifact_tokens" in synergy(db.get(name), prof(db, RANI))[1], name


# ---------------------------------------------------------------- 2. goad, pillowfort, monarch
@pytest.mark.parametrize("name", ["Disrupt Decorum", "Kardur, Doomscourge", "War's Toll", "Propaganda", "Marchesa's Decree",
                                  "Vow of Lightning", "Bjorna, Nightfall Alchemist", "Renegade Silent", "Laser Screwdriver"])
def test_goad_and_pillowfort_pieces(db, name):
    assert "goad" in synergy(db.get(name), prof(db, RANI))[1], name


def test_forced_attacks_that_can_hit_you_are_not_goad(db):
    """Bident of Thassa makes them attack THIS turn, you included."""
    assert "goad" not in themes(db, "Bident of Thassa")


def test_shrinking_attackers_is_not_a_goad_payoff(db):
    """Jace, Architect of Thought's +1 shrinks the goaded creatures hitting your opponents."""
    assert not (themes(db, "Jace, Architect of Thought").get("goad") or {}).get("payoff")


def test_real_goad_beats_attacks_if_able_for_the_rani(db):
    """The Rani pays off GOADED creatures: Bjorna goads, Kardur only forces attacks."""
    p = prof(db, RANI)
    assert "goad_true" in synergy(db.get("Bjorna, Nightfall Alchemist"), p)[1]
    assert "goad_true" not in synergy(db.get("Kardur, Doomscourge"), p)[1]


def test_goad_pieces_are_the_plan_even_if_weak_alone(engine):
    """Bjorna is a 2-mana 1/3: alone it's weak, in The Rani it turns every clue into more goad."""
    p = dict(prof(engine.db, RANI), identity=frozenset("UBR"))
    engine.bracket = 4
    assert engine.score(engine.db.get("Bjorna, Nightfall Alchemist"), p).score >= 7.5


# ---------------------------------------------------------------- 3. pumping the opponents' goaded creatures
@pytest.mark.parametrize("name", ["Vow of Lightning", "Temur Battle Rage", "Invigorated Rampage", "Unstable Mutation"])
def test_pump_for_goaded_creatures(db, name):
    assert "pump_goaded" in synergy(db.get(name), prof(db, RANI))[1], name


@pytest.mark.parametrize("name", ["Weakness", "Curious Obsession", "Swords to Plowshares"])
def test_not_pump_for_goaded_creatures(db, name):
    """A -2/-1 aura, or an aura whose card draw goes to the creature's controller, isn't a gift worth giving."""
    assert "pump_goaded" not in synergy(db.get(name), prof(db, RANI))[1], name


def test_pump_only_matters_to_goad_commanders(db):
    assert "pump_goaded" not in synergy(db.get("Temur Battle Rage"), prof(db, "Atla Palani, Nest Tender"))[1]


# ---------------------------------------------------------------- 4. roles the rules got wrong
def test_goading_everything_is_not_a_board_wipe(db):
    assert "wipe" not in roles(db, "Disrupt Decorum")
    assert "wipe" in roles(db, "Cyclonic Rift") and "wipe" in roles(db, "Blasphemous Act")


def test_a_drawback_on_your_own_creature_is_not_stax(db):
    assert "stax" not in roles(db, "Stitcher's Graft")
    assert "stax" in roles(db, "Rising Waters") or "stax" in roles(db, "Winter Orb")


def test_a_nine_mana_vanilla_body_is_not_a_wincon(db):
    assert "wincon" not in roles(db, "Void Winnower")
    assert "wincon" in roles(db, "Blightsteel Colossus")


def test_devotion_to_one_color_is_no_finisher_in_three_colors(engine):
    engine.bracket = 4
    grix = dict(prof(engine.db, RANI), identity=frozenset("UBR"))
    mono = dict(prof(engine.db, "K'rrik, Son of Yawgmoth"), identity=frozenset("B"))
    gary = engine.db.get("Gray Merchant of Asphodel")
    assert "wincon" not in engine.score(gary, grix).reasons
    assert "wincon" in engine.score(gary, mono).reasons


@pytest.mark.parametrize("name", ["Dark Ritual", "Lotus Petal", "High Tide"])
def test_one_shot_mana_is_not_ramp_in_fair_decks(engine, name):
    """A ritual fuels one combo turn; it doesn't count as the ramp a B3/B4 deck needs. In cEDH it does."""
    p = dict(prof(engine.db, RANI), identity=frozenset("UBR"))
    card = engine.db.get(name)
    engine.bracket = 4
    assert "ramp" not in pick_roles(engine.score(card, p)), name
    engine.bracket = 5
    assert "ramp" in pick_roles(engine.score(card, p)), name
    engine.bracket = 4
    assert "ramp" in pick_roles(engine.score(engine.db.get("Sol Ring"), p))


# ---------------------------------------------------------------- 5. coherence: cards that hurt the deck they go into
def test_nonbasic_hate_breaks_three_color_mana(db):
    b2b = tag_card(db.get("Back to Basics"))
    assert self_conflict(b2b, [], frozenset("UBR"))
    assert not self_conflict(tag_card(db.get("Blood Moon")), [], frozenset("R"))
    assert self_conflict(b2b, [], frozenset("U"), nonbasics=18)  # analysis knows the real mana base
    assert not self_conflict(b2b, [], frozenset("UR"), nonbasics=3)


def test_graveyard_hate_vs_your_own_reanimation(db):
    cage, rean = tag_card(db.get("Grafdigger's Cage")), tag_card(db.get("Reanimate"))
    assert self_conflict(cage, [rean], frozenset("B"))
    assert self_conflict(rean, [cage], frozenset("B"))
    assert not self_conflict(cage, [tag_card(db.get("Sol Ring"))], frozenset("B"))


def test_wipes_and_untap_locks_go_against_goad(engine):
    engine.bracket = 4
    rani = dict(prof(engine.db, RANI), identity=frozenset("UBR"))
    atla = dict(prof(engine.db, "Atla Palani, Nest Tender"), identity=frozenset("WURG"))
    for n in ("Blasphemous Act", "Toxic Deluge", "Intruder Alarm"):
        assert "anti_plan" in engine.score(engine.db.get(n), rani).reasons, n
    assert "anti_plan" not in engine.score(engine.db.get("Toxic Deluge"), atla).reasons


def test_land_destruction_needs_a_board_that_wins_alone(engine):
    engine.bracket = 4
    rani = dict(prof(engine.db, RANI), identity=frozenset("UBR"))
    assert "mld_offplan" in engine.score(engine.db.get("Wildfire"), rani).reasons
    winota = dict(prof(engine.db, "Winota, Joiner of Forces"), identity=frozenset("RW"))
    assert "mld_offplan" not in engine.score(engine.db.get("Armageddon"), winota).reasons


# ---------------------------------------------------------------- 6. building from scratch
@pytest.fixture(scope="module")
def rani_b4(builds):
    return builds(RANI, 4)


def test_rani_build_follows_the_plan(rani_b4):
    r = rani_b4
    names = {p.card.name for p in r.picks}
    goad = [p for p in r.picks if "goad" in p.reasons]
    clues = [p for p in r.picks if "artifact_tokens" in p.reasons]
    assert len(goad) >= 8, [p.card.name for p in goad]
    assert len(clues) >= 3, [p.card.name for p in clues]
    assert r.targets["wipe"] == 1
    assert sum("wipe" in pick_roles(p) for p in r.picks) <= 2
    assert not names & {"Impact Tremors", "Intruder Alarm", "Back to Basics", "Blood Moon", "Grafdigger's Cage", "Bident of Thassa"}


def test_rani_build_has_no_cards_that_hurt_it(rani_b4):
    r = rani_b4
    cards = [p.card for p in r.picks]
    for p in r.picks:
        assert not self_conflict(p.card, cards, r.identity), p.card.name
        assert p.card.is_land or not (set(p.reasons) & DUD_REASONS and p.forced_by != "combo"), p.card.name  # a land still makes mana
        assert "mld_offplan" not in p.reasons, p.card.name


REFERENCE = ["Atla Palani, Nest Tender", "Admiral Brass, Unsinkable", "Judith, the Scourge Diva", "Winota, Joiner of Forces",
             "Kiki-Jiki, Mirror Breaker", RANI]


@pytest.mark.parametrize("bracket", [3, 4, 5])
@pytest.mark.parametrize("cmd", REFERENCE)
def test_no_build_breaks_itself(builds, cmd, bracket):
    """General invariant: no deck plays a card that hurts it (its own text does nothing here, it locks its own mana
    base, it turns off its own recursion)."""
    r = builds(cmd, bracket)
    cards = [p.card for p in r.picks]
    for p in r.picks:
        assert not self_conflict(p.card, cards, r.identity), (cmd, bracket, p.card.name)
        assert p.card.is_land or not (set(p.reasons) & DUD_REASONS and p.forced_by != "combo"), (cmd, bracket, p.card.name)


# ---------------------------------------------------------------- 7. analyzing an existing deck
@pytest.fixture(scope="module")
def rani_deck():
    from commander_builder.collection import parse_deck
    deck, _ = parse_deck(RANI_B4)
    return deck


@pytest.mark.parametrize("bracket", [4, 5])
def test_rani_analysis_sees_the_plan(engine, rani_deck, bracket):
    a = engine.analyze(rani_deck, RANI, bracket)
    nonland = [p for p in a["picks"] if not p.card.is_land]
    on_plan = sum(p.synergy > 0 for p in nonland)
    assert on_plan >= 20, on_plan  # it was 16/65, and those 16 were mostly false "tokens/enchantments"
    by = {p.card.name: p for p in nonland}
    for n in ("Marchesa's Decree", "Mirkwood Bats", "Temur Battle Rage", "Mob Rule", "War's Toll", "Court of Ire"):
        assert by[n].synergy > 0, n
    ins = [c for _, c, *_ in a["swaps"]]
    # the plan's pieces stay: goad, pillowfort/monarch, clue payoffs, the pump Lucas asked for. One may only make room
    # for a card that does the same plan job better (catalog F10: Sage of Lat-Nam → Reckless Lackey in cEDH)
    plan = {"goad", "goad_true", "artifact_tokens", "pump_goaded", "monarch_safe", "steal_goaded"}
    for w, c, *_ in a["swaps"]:
        if w.card.name in {"Marchesa's Decree", "Bjorna, Nightfall Alchemist", "Vow of Lightning", "Mirkwood Bats",
                           "Sage of Lat-Nam", "Propaganda", "Disrupt Decorum", "Temur Battle Rage"}:
            assert set(w.reasons) & plan & set(c.reasons), (w.card.name, c.card.name)
    deck_cards = [p.card for p in a["picks"]]
    nonbasics = sum(1 for p in a["picks"] if p.card.is_land and p.card.name not in ("Island", "Swamp", "Mountain"))
    for c in ins:
        assert c.card.name not in ("Impact Tremors", "Back to Basics", "Blood Moon")
        assert not self_conflict(c.card, deck_cards, frozenset("UBR"), nonbasics), c.card.name
        assert not set(c.reasons) & DUD_REASONS, c.card.name


def test_deck_themes_come_from_the_list_too(engine, rani_deck):
    """An existing deck has a plan of its own (Lucas: "que identifique cuál es la temática del mazo"): a commander
    that says nothing about goad or clues still gets them from a list built around them."""
    cards = [engine.db.get(n) for n in rani_deck if engine.db.get(n) and not engine.db.get(n).is_land and n != RANI]
    empty = {"themes": {}, "typal": set()}
    p, notes = add_deck_themes(empty, cards)
    assert "goad" in p["themes"] and notes
    # a pile of staples has no plan to find
    staples = [engine.db.get(n) for n in ("Sol Ring", "Counterspell", "Brainstorm", "Demonic Tutor", "Swords to Plowshares",
                                         "Rhystic Study", "Cyclonic Rift", "Arcane Signet", "Fellwar Stone", "Ponder")]
    assert add_deck_themes(empty, staples)[0]["themes"] == {}


def test_combo_lines_you_cannot_finish_protect_nothing(db, combos_loaded):
    """Dauthi Voidwalker + Lightning Greaves were 'protected' for a line that needs Infinite Reflection. That's right
    when you own it (Lucas does), not when it isn't in your collection."""
    from commander_builder.collection import Collection, parse_deck
    from commander_builder.engine import Engine
    deck, _ = parse_deck(RANI_B4)
    col = Collection(db)
    col.add(Counter({n: 1 for n in deck}))
    a = Engine(db, col, log=lambda m: None).analyze(deck, RANI, 4)
    for n, why in a["protected"].items():
        if why.startswith("parece parte de una línea"):
            assert "Infinite Reflection" not in why, (n, why)
